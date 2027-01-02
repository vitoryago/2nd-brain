"""Local HTTP API and web console for Bro.

Listens on 127.0.0.1 by default. One desktop task runs at a time; other solutions can
use the same JSON API to give their own apps eyes and hands.
"""

from __future__ import annotations

import json
import os
import platform
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .agent import TERMINAL_STATUSES, Agent
from .config import Settings
from .planner import FakePlanner, build_planner
from .screen import FakeScreen
from .screen_factory import build_screen

TASK_PATH = re.compile(r"^/api/tasks/([a-f0-9]{6,32})(?:/(stop|confirm|frame))?$")
MAX_BODY = 64 * 1024


class ApiError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class TaskState:
    id: str
    task: str
    mode: str
    created_at: float
    fake: bool
    max_steps: int
    confirmed: bool
    context: str = ""
    status: str = "queued"
    events: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    say: str = ""
    error: str = ""
    pending_reason: str = ""
    timings: dict[str, Any] = field(default_factory=dict)
    source: str = ""
    model: str = ""
    steps: int = 0
    confidence: float | None = None
    verification: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    frame: bytes | None = None
    frame_version: int = 0
    stop_event: threading.Event = field(default_factory=threading.Event)
    confirm_event: threading.Event = field(default_factory=threading.Event)
    confirm_decision: bool | None = None
    lock: threading.RLock = field(default_factory=threading.RLock)
    thread: threading.Thread | None = None


class TaskManager:
    def __init__(self, settings: Settings, fake: bool = False) -> None:
        self.settings = settings
        self.fake = fake
        self.tasks: dict[str, TaskState] = {}
        self.order: list[str] = []
        self._lock = threading.RLock()
        self._active_id: str | None = None
        self._backend = self._probe_backend()

    def _probe_backend(self) -> dict[str, Any]:
        screen: Any = None
        try:
            screen = build_screen(self.settings, fake=self.fake)
            return screen.doctor()
        except Exception as exc:  # doctor must not crash the API
            backend = "fake" if self.fake else platform.system().lower()
            return {"ok": False, "backend": backend, "error": str(exc)}
        finally:
            if screen is not None:
                try:
                    screen.close()
                except Exception:
                    pass

    # -------------------------------------------------------------- reads
    def status(self) -> dict[str, Any]:
        backend = self._backend
        with self._lock:
            active = self._active_id if self._active_id and self.tasks[self._active_id].status not in TERMINAL_STATUSES else None
        return {
            "ok": bool(backend.get("ok")),
            "name": "Bro Open Source",
            "version": __version__,
            "platform": platform.system().lower(),
            "fake": self.fake,
            "provider": "demo" if self.fake else self.settings.provider,
            "model": "demo" if self.fake else self.settings.model,
            "fallback_model": "" if self.fake else self.settings.fallback_model,
            "reasoning": "" if self.fake else self.settings.reasoning,
            "routing": "" if self.fake else self.settings.routing,
            "backend": backend,
            "active_task_id": active,
            "limits": {
                "task_chars": 2000,
                "max_steps": self.settings.max_steps,
                "max_actions_per_step": self.settings.max_actions,
                "body_bytes": MAX_BODY,
            },
        }

    @staticmethod
    def _snapshot(task: TaskState) -> dict[str, Any]:
        with task.lock:
            elapsed = (time.time() - task.created_at) * 1000.0
            if task.result and isinstance(task.result.get("timings"), dict):
                elapsed = float(task.result["timings"].get("total_ms", elapsed))
            return {
                "id": task.id,
                "task": task.task,
                "mode": task.mode,
                "fake": task.fake,
                "status": task.status,
                "created_at": datetime.fromtimestamp(task.created_at, tz=timezone.utc).isoformat(),
                "elapsed_ms": round(elapsed, 1),
                "events": list(task.events),
                "actions": list(task.actions),
                "say": task.say,
                "error": task.error,
                "pending_reason": task.pending_reason,
                "timings": dict(task.timings),
                "source": task.source,
                "model": task.model,
                "steps": task.steps,
                "confidence": task.confidence,
                "verification": dict(task.verification),
                "result": task.result,
                "frame_version": task.frame_version,
                "frame_url": f"/api/tasks/{task.id}/frame" if task.frame else None,
            }

    def get(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self.tasks.get(task_id)
        if not task:
            raise ApiError(404, "Tarefa não encontrada.")
        return self._snapshot(task)

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            ids = list(reversed(self.order[-15:]))
            tasks = [self.tasks[i] for i in ids if i in self.tasks]
        return [self._snapshot(t) for t in tasks]

    def frame(self, task_id: str) -> bytes:
        with self._lock:
            task = self.tasks.get(task_id)
        if not task or task.frame is None:
            raise ApiError(404, "Ainda não há imagem desta tarefa.")
        return task.frame

    # -------------------------------------------------------------- writes
    def submit(self, task_text: Any, mode: Any = "dry_run", max_steps: Any = None, confirmed: Any = False,
               context: Any = "") -> dict[str, Any]:
        if not isinstance(task_text, str):
            raise ApiError(400, "O campo 'task' precisa ser texto.")
        task_text = task_text.strip()
        if not task_text:
            raise ApiError(400, "Escreva o que você quer fazer.")
        if len(task_text) > 2000:
            raise ApiError(400, "A tarefa é longa demais. Resuma em até 2000 caracteres.")
        if mode not in {"dry_run", "live"}:
            raise ApiError(400, "O campo 'mode' precisa ser 'dry_run' ou 'live'.")
        if max_steps is None:
            steps = self.settings.max_steps
        elif isinstance(max_steps, bool) or not isinstance(max_steps, int) or not (1 <= max_steps <= 40):
            raise ApiError(400, "O campo 'max_steps' precisa ser um número inteiro de 1 a 40.")
        else:
            steps = max_steps
        if not isinstance(confirmed, bool):
            raise ApiError(400, "O campo 'confirmed' precisa ser true ou false.")
        if context is None:
            context = ""
        if not isinstance(context, str):
            raise ApiError(400, "O campo 'context' precisa ser texto.")
        context = context.strip()
        if len(context) > 4000:
            raise ApiError(400, "O contexto da conversa é longo demais. Envie no máximo 4000 caracteres.")
        with self._lock:
            if self._active_id:
                active = self.tasks.get(self._active_id)
                if active and active.status not in TERMINAL_STATUSES:
                    raise ApiError(409, "Já existe uma tarefa em andamento. Espere terminar ou pare a atual.")
            task_id = uuid.uuid4().hex[:12]
            task = TaskState(
                id=task_id, task=task_text, mode=mode, created_at=time.time(),
                fake=self.fake, max_steps=steps, confirmed=confirmed, context=context,
            )
            self.tasks[task_id] = task
            self.order.append(task_id)
            self._active_id = task_id
            # Keep memory bounded; the console only needs the recent history.
            while len(self.order) > 30:
                old = self.order.pop(0)
                self.tasks.pop(old, None)
            thread = threading.Thread(target=self._run, args=(task,), name=f"bro-task-{task_id}", daemon=True)
            task.thread = thread
            thread.start()
            return self._snapshot(task)

    def _run(self, task: TaskState) -> None:
        with task.lock:
            task.status = "running"
        try:
            from .fastpath import is_explicit_repeat
            if (not self.fake and os.name == "nt" and os.getenv("BRO_WINDOWS_AIM") == "1"
                    and task.mode == "live" and not task.context and is_explicit_repeat(task.task)):
                from .aim_windows import AimScreen, AimStop
                screen, planner = AimScreen(self.settings), AimStop()
                # One start click plus the 30 target attempts. Never click the score icon.
                task.max_steps = min(task.max_steps, 31)
            else:
                screen = build_screen(self.settings, fake=self.fake)
                planner = FakePlanner() if self.fake else build_planner(self.settings)
            settings = self.settings

            def on_event(event: dict[str, Any]) -> None:
                with task.lock:
                    task.events.append(event)
                    if event.get("type") == "confirmation":
                        task.pending_reason = str(event.get("detail", ""))
                        task.status = "waiting_confirmation"

            def on_frame(jpeg: bytes) -> None:
                with task.lock:
                    task.frame = jpeg
                    task.frame_version += 1

            def confirm_callback(reason: str) -> bool:
                # Wait for a person to press Allow or Cancel (or Stop). No timeout: the UI keeps the card visible.
                while not task.stop_event.is_set():
                    if task.confirm_event.wait(0.15):
                        break
                if task.stop_event.is_set():
                    return False
                return bool(task.confirm_decision)

            agent = Agent(
                screen, planner, settings, on_event=on_event, on_frame=on_frame,
                stop_event=task.stop_event, confirm_callback=confirm_callback,
            )
            try:
                result = agent.run(task.task, mode=task.mode, confirmed=task.confirmed, max_steps=task.max_steps,
                                   context=task.context)
            finally:
                agent.close()
            with task.lock:
                task.result = result.to_dict()
                task.status = result.status
                task.say = result.say
                task.error = result.error
                task.pending_reason = result.pending_reason
                task.timings = result.timings
                task.source = result.source
                task.model = result.model
                task.steps = result.steps
                task.confidence = result.confidence
                task.verification = dict(result.verification)
                task.actions = list(result.actions)
                # `say`, the final events and `result` are already in the event stream.
        except Exception as exc:  # keep the server alive, show a plain error to the client
            message = str(exc) or "erro inesperado"
            with task.lock:
                task.status = "error"
                task.error = message
                event = {"type": "error", "message": "Não deu para continuar", "detail": message, "elapsed_ms": 0.0}
                task.events.append(event)
                task.result = {"status": "error", "error": message, "events": list(task.events)}
        finally:
            with self._lock:
                if self._active_id == task.id:
                    self._active_id = None

    def stop(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self.tasks.get(task_id)
        if not task:
            raise ApiError(404, "Tarefa não encontrada.")
        task.stop_event.set()
        task.confirm_event.set()
        if task.status in TERMINAL_STATUSES and task.thread and not task.thread.is_alive():
            return self._snapshot(task)
        return self._snapshot(task)

    def confirm(self, task_id: str, approve: Any) -> dict[str, Any]:
        if not isinstance(approve, bool):
            raise ApiError(400, "O campo 'approve' precisa ser true ou false.")
        with self._lock:
            task = self.tasks.get(task_id)
        if not task:
            raise ApiError(404, "Tarefa não encontrada.")
        if task.status != "waiting_confirmation":
            raise ApiError(409, "Essa tarefa não está esperando confirmação.")
        task.confirm_decision = approve
        task.confirm_event.set()
        return self._snapshot(task)


class BroHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], manager: TaskManager, quiet: bool = True) -> None:
        self.manager = manager
        self.quiet = quiet
        self.ui_html = (Path(__file__).with_name("ui.html")).read_bytes()
        super().__init__(address, BroHandler)


class BroHandler(BaseHTTPRequestHandler):
    server: BroHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        if not getattr(self.server, "quiet", True):
            super().log_message(format, *args)

    # -------------------------------------------------------------- helpers
    def _headers(self, code: int, content_type: str, length: int) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()

    def _json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _bytes(self, code: int, content_type: str, body: bytes) -> None:
        self._headers(code, content_type, len(body))
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ApiError(400, "Tamanho de pedido inválido.") from None
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ApiError(413, "Pedido grande demais.")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "O corpo do pedido precisa ser JSON válido.") from None
        if not isinstance(data, dict):
            raise ApiError(400, "O corpo do pedido precisa ser um objeto JSON.")
        return data

    def _task_route(self) -> tuple[str, str | None] | None:
        path = urlsplit(self.path).path
        match = TASK_PATH.match(path)
        if not match:
            return None
        return match.group(1), match.group(2)

    # -------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        try:
            if path in {"/", "/index.html"}:
                self._bytes(200, "text/html; charset=utf-8", self.server.ui_html)
                return
            if path == "/api/status":
                self._json(200, self.server.manager.status())
                return
            if path == "/api/tasks":
                self._json(200, {"tasks": self.server.manager.list_tasks()})
                return
            route = self._task_route()
            if route and route[1] is None:
                self._json(200, self.server.manager.get(route[0]))
                return
            if route and route[1] == "frame":
                jpeg = self.server.manager.frame(route[0])
                self._bytes(200, "image/jpeg", jpeg)
                return
            self._json(404, {"error": "Endereço não encontrado."})
        except ApiError as exc:
            self._json(exc.code, {"error": exc.message})
        except (BrokenPipeError, ConnectionResetError):
            pass

    # -------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        try:
            if path == "/api/tasks":
                body = self._read_json()
                snapshot = self.server.manager.submit(
                    body.get("task"), body.get("mode", "dry_run"), body.get("max_steps"), body.get("confirmed", False),
                    body.get("context", ""),
                )
                self._json(202, snapshot)
                return
            route = self._task_route()
            if route and route[1] == "stop":
                self._json(200, self.server.manager.stop(route[0]))
                return
            if route and route[1] == "confirm":
                body = self._read_json()
                if "approve" not in body:
                    raise ApiError(400, "Envie 'approve': true ou false.")
                self._json(200, self.server.manager.confirm(route[0], body["approve"]))
                return
            self._json(404, {"error": "Endereço não encontrado."})
        except ApiError as exc:
            self._json(exc.code, {"error": exc.message})
        except (BrokenPipeError, ConnectionResetError):
            pass


def make_server(manager: TaskManager, host: str | None = None, port: int | None = None, quiet: bool = True) -> BroHTTPServer:
    bind_host = host or manager.settings.server_host
    bind_port = manager.settings.server_port if port is None else port
    return BroHTTPServer((bind_host, int(bind_port)), manager, quiet=quiet)
