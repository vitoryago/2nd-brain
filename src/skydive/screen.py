"""Eyes and hands for macOS: screen capture, native input and the offline fake desktop."""

from __future__ import annotations

import base64
import json
import os
import re
import select
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import PROJECT_ROOT, Settings
from .fastpath import APP_ALIASES
from .models import Frame


class ScreenError(RuntimeError):
    pass


def _fold_app_name(value: str) -> str:
    import unicodedata

    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if ch.isalnum()).lower()


_APP_ALIAS_BY_FOLD = {_fold_app_name(name): real for name, real in APP_ALIASES.items()}


def frontmost_app_name() -> str:
    """Display name of the app on top right now, via lsappinfo (no extra permissions needed)."""

    try:
        front = subprocess.run(["/usr/bin/lsappinfo", "front"], capture_output=True, text=True, timeout=2).stdout.strip()
        if not front:
            return ""
        info = subprocess.run(["/usr/bin/lsappinfo", "info", "-only", "name", front], capture_output=True, text=True, timeout=2).stdout
        match = re.search(r'"(?:LSDisplayName|name)"\s*=\s*"([^"]+)"', info)
        return match.group(1) if match else ""
    except Exception:
        return ""


def resolve_app_bundle(name: str, folders: list[str] | None = None) -> str | None:
    """Find an installed .app for a human name like "WhatsApp" (even if the bundle is "WhatsApp 2.app")."""

    wanted = _fold_app_name(name)
    if not wanted or "/" in name or name.startswith("."):
        return None
    if folders is None:
        folders = [
            "/Applications", "/Applications/Utilities", "/System/Applications",
            "/System/Applications/Utilities", os.path.expanduser("~/Applications"),
        ]
    exact: list[str] = []
    partial: list[str] = []
    for folder in folders:
        try:
            entries = sorted(os.listdir(os.path.expanduser(folder)))
        except OSError:
            continue
        for entry in entries:
            if not entry.endswith(".app"):
                continue
            path = os.path.join(os.path.expanduser(folder), entry)
            folded = _fold_app_name(entry[:-4])
            if folded == wanted:
                exact.append(path)
            elif wanted and (folded.startswith(wanted) or wanted.startswith(folded)):
                partial.append(path)
    if exact:
        return exact[0]
    if len(partial) == 1:
        return partial[0]
    return None


class PlanExecutionError(RuntimeError):
    pass


def native_paths() -> tuple[Path, Path]:
    source = PROJECT_ROOT / "native" / "SkydiveNative.swift"
    binary = Path(os.environ.get("SKYDIVE_NATIVE", str(PROJECT_ROOT / "bin" / "skydive-native")))
    return source, binary


def build_native(force: bool = False) -> Path:
    """Compile the tiny Swift helper with the toolchain that ships with Command Line Tools."""

    source, binary = native_paths()
    if not force and binary.exists() and (not source.exists() or binary.stat().st_mtime >= source.stat().st_mtime):
        return binary
    if not source.exists():
        found = shutil.which("skydive-native")
        if found:
            return Path(found)
        raise ScreenError("O ajudante nativo não foi encontrado. Rode: make build-native")
    compiler = shutil.which("swiftc")
    if not compiler:
        raise ScreenError("O compilador do Swift não foi encontrado. Instale as ferramentas de linha de comando do Mac (xcode-select --install).")
    binary.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [compiler, "-O", str(source), "-o", str(binary)],
        capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0 or not binary.exists():
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise ScreenError(f"Não consegui preparar o ajudante nativo: {detail}")
    return binary


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """Read width and height from a JPEG header without an image library."""

    index = 2
    length = len(data)
    while index + 9 < length:
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        index += 2
        while index < length and data[index] == 0xFF:
            index += 1
        if index >= length:
            break
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if index + 1 >= length:
            break
        segment_length = struct.unpack(">H", data[index:index + 2])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if index + 7 <= length:
                height, width = struct.unpack(">HH", data[index + 3:index + 7])
                return int(width), int(height)
            break
        index += segment_length
    return 0, 0


def to_native_actions(
    actions: list[dict[str, Any]], screen_width: float, screen_height: float
) -> list[dict[str, Any]]:
    """Convert normalized 0..1000 coordinates into main-display points."""

    converted: list[dict[str, Any]] = []
    for action in actions:
        item = dict(action)
        coords = []
        if item.get("type") in {"move", "click"}:
            coords = [("x", "y")]
        elif item.get("type") == "drag":
            coords = [("x", "y"), ("x2", "y2")]
        elif item.get("type") == "scroll" and "x" in item and "y" in item:
            coords = [("x", "y")]
        for x_key, y_key in coords:
            item[x_key] = round(float(item[x_key]) / 1000.0 * screen_width, 2)
            item[y_key] = round(float(item[y_key]) / 1000.0 * screen_height, 2)
        converted.append(item)
    return converted


class NativeBridge:
    """Talks to the Swift helper, keeping one process alive between calls when possible."""

    def __init__(self, persistent: bool = True) -> None:
        self.binary = build_native()
        self.persistent = persistent
        self._proc: subprocess.Popen[bytes] | None = None
        self._buffer = b""
        self._lock = threading.Lock()

    def _spawn(self) -> subprocess.Popen[bytes]:
        if self._proc is None or self._proc.poll() is not None:
            try:
                self._proc = subprocess.Popen(
                    [str(self.binary), "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, bufsize=0,
                )
            except OSError as exc:
                raise ScreenError(f"Não consegui chamar o ajudante nativo: {exc}") from None
            self._buffer = b""
            self._wait_ready()
        return self._proc

    def _wait_ready(self) -> None:
        # The helper prints a small ready line as soon as it starts reading commands.
        try:
            raw = self._read_line(timeout=8.0)
        except (ScreenError, OSError, EOFError) as exc:
            self._drop()
            raise ScreenError(f"O ajudante nativo não iniciou: {exc}") from None
        if "ready" not in raw:
            self._drop()
            raise ScreenError("O ajudante nativo respondeu de forma inesperada ao iniciar.")

    def _read_line(self, timeout: float) -> str:
        assert self._proc is not None and self._proc.stdout is not None
        deadline = time.monotonic() + timeout
        fd = self._proc.stdout.fileno()
        while b"\n" not in self._buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ScreenError("O ajudante nativo demorou demais para responder.")
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                raise ScreenError("O ajudante nativo demorou demais para responder.")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise EOFError("o ajudante nativo encerrou")
            self._buffer += chunk
        line, self._buffer = self._buffer.split(b"\n", 1)
        return line.decode("utf-8", errors="replace").strip()

    def _drop(self) -> None:
        proc, self._proc = self._proc, None
        self._buffer = b""
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.terminate()
            proc.wait(timeout=1.0)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _call(self, command: str, payload: dict[str, Any] | None = None, timeout: float = 20.0) -> dict[str, Any]:
        if not self.persistent:
            return self._call_once(command, payload, timeout)
        with self._lock:
            return self._call_persistent(command, payload, timeout)

    def _call_once(self, command: str, payload: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        try:
            proc = subprocess.run(
                [str(self.binary), command], input=data, capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise ScreenError(f"O ajudante nativo demorou demais em '{command}'.") from None
        except OSError as exc:
            raise ScreenError(f"Não consegui chamar o ajudante nativo: {exc}") from None
        stdout = proc.stdout.decode("utf-8", errors="replace").strip()
        try:
            answer = json.loads(stdout.splitlines()[-1]) if stdout else {}
        except json.JSONDecodeError:
            answer = {}
        if not answer:
            detail = proc.stderr.decode("utf-8", errors="replace").strip()[-500:]
            raise ScreenError(f"O ajudante nativo respondeu de forma inesperada: {detail or 'sem resposta'}")
        return answer

    def _call_persistent(self, command: str, payload: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
        # Read-only commands can be retried once if the helper died while idle. "run" and the
        # accessibility presses are never retried automatically, so an action can never happen twice.
        attempts = 2 if command in {"doctor", "cursor", "snapshot", "ax"} else 1
        last_error: Exception | None = None
        for _ in range(attempts):
            try:
                proc = self._spawn()
                assert proc.stdin is not None
                message = json.dumps({"command": command, "payload": payload or {}}, ensure_ascii=False) + "\n"
                proc.stdin.write(message.encode("utf-8"))
                proc.stdin.flush()
                raw = self._read_line(timeout)
                answer = json.loads(raw) if raw else {}
                if not isinstance(answer, dict) or not answer:
                    raise ScreenError("O ajudante nativo respondeu de forma inesperada.")
                return answer
            except (BrokenPipeError, OSError, EOFError, json.JSONDecodeError) as exc:
                last_error = exc
                self._drop()
            except ScreenError as exc:
                if "demorou demais" in str(exc):
                    self._drop()
                raise
        raise ScreenError(f"O ajudante nativo não respondeu: {last_error or 'sem resposta'}")

    def close(self) -> None:
        with self._lock:
            self._drop()

    def doctor(self) -> dict[str, Any]:
        return self._call("doctor")

    def cursor(self) -> tuple[float, float]:
        answer = self._call("cursor")
        return float(answer.get("x", 0.0)), float(answer.get("y", 0.0))

    def run(self, actions: list[dict[str, Any]]) -> dict[str, Any]:
        answer = self._call("run", {"actions": actions}, timeout=25.0)
        if not answer.get("ok", False):
            failures = [r.get("error", "") for r in answer.get("results", []) if not r.get("ok", True)]
            raise PlanExecutionError(failures[0] if failures else answer.get("error", "falha ao executar ação"))
        return answer


class MacScreen:
    """Real macOS screen and input. The temporary screenshot never leaves the task."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.native = NativeBridge()
        self._temp = tempfile.TemporaryDirectory(prefix="skydive-")
        self._temp_dir = Path(self._temp.name)
        self._screen_cache: tuple[float, float] | None = None

    def doctor(self) -> dict[str, Any]:
        info = self.native.doctor()
        info["backend"] = "macos"
        self._screen_cache = (
            float(info.get("screen_width") or 1512), float(info.get("screen_height") or 982)
        )
        return info

    def _screen_size(self) -> tuple[float, float]:
        if self._screen_cache is None:
            self.doctor()
        return self._screen_cache or (1512.0, 982.0)

    def cursor(self) -> tuple[float, float]:
        return self.native.cursor()

    def capture(self) -> Frame:
        started = time.perf_counter()
        token = uuid.uuid4().hex[:10]
        # Fast path: one in-process ScreenCaptureKit frame, already resized and JPEG encoded.
        direct_path = self._temp_dir / f"shot-{token}.jpg"
        try:
            answer = self.native._call(
                "snapshot",
                {
                    "path": str(direct_path),
                    "max_width": self.settings.viewport_width,
                    "quality": self.settings.jpeg_quality / 100.0,
                },
                timeout=6.0,
            )
            if answer.get("ok") and direct_path.exists() and direct_path.stat().st_size > 0:
                data = direct_path.read_bytes()
                width, height = int(answer.get("width") or 0), int(answer.get("height") or 0)
                if not width or not height:
                    width, height = _jpeg_size(data)
                sw, sh = self._screen_size()
                return Frame(
                    jpeg=data, width=width, height=height, screen_width=sw, screen_height=sh,
                    capture_ms=(time.perf_counter() - started) * 1000.0,
                )
        except ScreenError:
            pass
        finally:
            try:
                direct_path.unlink(missing_ok=True)
            except OSError:
                pass

        # Fallback for systems where ScreenCaptureKit is unavailable.
        raw_path = self._temp_dir / f"raw-{token}.jpg"
        small_path = self._temp_dir / f"small-{token}.jpg"
        try:
            proc = subprocess.run(
                ["/usr/sbin/screencapture", "-x", "-m", "-t", "jpg", str(raw_path)],
                capture_output=True, text=True, timeout=8,
            )
            if proc.returncode != 0 or not raw_path.exists() or raw_path.stat().st_size == 0:
                raise ScreenError(
                    "Não consegui ver a tela. Dê permissão de Gravação de Tela para o app onde o Skydive roda "
                    "(Terminal, iTerm ou OpenBot) em Ajustes do Sistema > Privacidade e Segurança."
                )
            proc = subprocess.run(
                [
                    "/usr/bin/sips", "-Z", str(self.settings.viewport_width),
                    "-s", "format", "jpeg", "-s", "formatOptions", str(self.settings.jpeg_quality),
                    str(raw_path), "--out", str(small_path),
                ],
                capture_output=True, text=True, timeout=8,
            )
            chosen = small_path if proc.returncode == 0 and small_path.exists() and small_path.stat().st_size > 0 else raw_path
            data = chosen.read_bytes()
            width, height = _jpeg_size(data)
            sw, sh = self._screen_size()
            return Frame(
                jpeg=data, width=width, height=height, screen_width=sw, screen_height=sh,
                capture_ms=(time.perf_counter() - started) * 1000.0,
            )
        finally:
            for path in (raw_path, small_path):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    def run_native(self, actions: list[dict[str, Any]]) -> dict[str, Any]:
        return self.native.run(actions)

    def accessibility(self) -> dict[str, Any]:
        """Read the front window's buttons, fields and texts as text, before any screenshot."""

        started = time.perf_counter()
        try:
            answer = self.native._call("ax", {}, timeout=5.0)
        except ScreenError as exc:
            return {"ok": False, "elements": [], "error": str(exc), "ms": (time.perf_counter() - started) * 1000.0}
        if not isinstance(answer.get("elements"), list):
            answer["elements"] = []
        if not isinstance(answer.get("ms"), (int, float)):
            answer["ms"] = (time.perf_counter() - started) * 1000.0
        return answer

    def ax_act(self, kind: str, element_id: int) -> dict[str, Any]:
        """Press or focus an element by the id of the latest accessibility scan."""

        if kind not in {"press", "focus"}:
            raise PlanExecutionError("ação de acessibilidade desconhecida")
        started = time.perf_counter()
        answer = self.native._call(f"ax_{kind}", {"id": int(element_id)}, timeout=6.0)
        elapsed = answer.get("ms")
        if not isinstance(elapsed, (int, float)):
            elapsed = (time.perf_counter() - started) * 1000.0
        if not answer.get("ok", False):
            raise PlanExecutionError(str(answer.get("error") or "não consegui usar esse elemento da tela"))
        result = dict(answer)
        result["ms"] = float(elapsed)
        return result

    def close(self) -> None:
        self.native.close()
        try:
            self._temp.cleanup()
        except Exception:
            pass

    def frontmost(self) -> str:
        """Name of the app currently in front, read from macOS without extra permissions."""

        return frontmost_app_name()

    def open_target(self, target: str) -> dict[str, Any]:
        is_url = target.lower().startswith(("http://", "https://"))
        before = "" if is_url else frontmost_app_name()
        command = ["/usr/bin/open", target] if is_url else ["/usr/bin/open", "-a", target]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            raise PlanExecutionError("O app ou site demorou demais para abrir.") from None
        bundle = None
        resolved = target
        if proc.returncode != 0 and not is_url:
            # The planner sometimes uses the person's word ("Calculadora") instead of the bundle name
            # ("Calculator"). Try the known macOS name first, then a real installed bundle.
            alias = _APP_ALIAS_BY_FOLD.get(_fold_app_name(target))
            if alias and alias != target:
                try:
                    proc = subprocess.run(["/usr/bin/open", "-a", alias], capture_output=True, text=True, timeout=10)
                except subprocess.TimeoutExpired:
                    raise PlanExecutionError("O app demorou demais para abrir.") from None
                if proc.returncode == 0:
                    resolved = alias
            if proc.returncode != 0:
                # "open -a WhatsApp" fails when the bundle is named "WhatsApp 2.app". Try the real bundle.
                bundle = resolve_app_bundle(alias or target) or resolve_app_bundle(target)
                if bundle:
                    try:
                        proc = subprocess.run(["/usr/bin/open", "-a", bundle], capture_output=True, text=True, timeout=10)
                    except subprocess.TimeoutExpired:
                        raise PlanExecutionError("O app demorou demais para abrir.") from None
                    if proc.returncode == 0:
                        resolved = Path(bundle).stem
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            message = detail[0] if detail else "o macOS não conseguiu abrir"
            kind = "site" if is_url else "aplicativo"
            raise PlanExecutionError(f"Não consegui abrir o {kind} “{target}”: {message}")
        if is_url:
            return {"target": target, "opened": target, "frontmost": frontmost_app_name(), "matched": True, "bundle": ""}
        # Do not let the planner observe the old front window while the opened app is still coming
        # forward. Wait until macOS activates it (usually 0.3-1.2 s), then give its window a beat.
        # If it never reaches the front, report a real failure instead of pretending it opened.
        wanted = {_fold_app_name(resolved), _fold_app_name(target), _fold_app_name(Path(bundle).stem if bundle else resolved)}
        wanted.discard("")
        deadline = time.monotonic() + 2.6
        while time.monotonic() < deadline:
            front = frontmost_app_name()
            folded = _fold_app_name(front)
            matches = any(folded == item or item in folded or folded in item for item in wanted)
            if front and matches:
                time.sleep(0.35)
                return {"target": target, "opened": resolved, "frontmost": front, "matched": True, "bundle": bundle or ""}
            time.sleep(0.12)
        raise PlanExecutionError(f"Abri “{target}”, mas ele não veio para a frente. Não consegui confirmar que está visível.")


class FakeScreen:
    """Offline desktop used by tests, demos and the no-key console."""

    _TINY_JPEG = base64.b64decode(
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////"
        "wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
    )

    def __init__(
        self, settings: Settings, screen_width: float = 1512.0, screen_height: float = 982.0,
        elements: list[dict[str, Any]] | None = None,
    ) -> None:
        self.settings = settings
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.opened: list[str] = []
        self.executed: list[dict[str, Any]] = []
        self.ax_actions: list[dict[str, Any]] = []
        self.elements = [dict(item) for item in (elements or [])]
        self.cursor_position = (100.0, 100.0)
        self.captures = 0
        self.frontmost_app = "App de teste"
        self.open_fails = False

    def doctor(self) -> dict[str, Any]:
        return {
            "ok": True, "post_events": True, "listen_events": True, "screen_capture": True,
            "accessibility": True, "screen_width": self.screen_width, "screen_height": self.screen_height,
            "display_count": 1, "cursor_x": self.cursor_position[0], "cursor_y": self.cursor_position[1],
            "backend": "fake",
        }

    def cursor(self) -> tuple[float, float]:
        return self.cursor_position

    def capture(self) -> Frame:
        self.captures += 1
        return Frame(
            jpeg=self._TINY_JPEG, width=1, height=1, screen_width=self.screen_width,
            screen_height=self.screen_height, capture_ms=1.0,
        )

    def run_native(self, actions: list[dict[str, Any]]) -> dict[str, Any]:
        results = []
        for action in actions:
            self.executed.append(dict(action))
            if action.get("type") in {"move", "click"}:
                self.cursor_position = (float(action.get("x", 0)), float(action.get("y", 0)))
            elif action.get("type") == "drag":
                self.cursor_position = (float(action.get("x2", 0)), float(action.get("y2", 0)))
            results.append({"type": action.get("type", "?"), "ok": True, "error": "", "ms": 1.0})
        return {"ok": True, "results": results, "ms": float(len(actions))}

    def accessibility(self) -> dict[str, Any]:
        interactive = sum(1 for item in self.elements if item.get("pressable") or item.get("field"))
        return {
            "ok": True, "elements": [dict(item) for item in self.elements], "interactive": interactive,
            "app": "App de teste", "window": "Janela de teste", "truncated": False, "ms": 1.0,
        }

    def ax_act(self, kind: str, element_id: int) -> dict[str, Any]:
        if kind not in {"press", "focus"}:
            raise PlanExecutionError("ação de acessibilidade desconhecida")
        for index, item in enumerate(self.elements, start=1):
            if int(item.get("id", index)) == int(element_id):
                self.ax_actions.append({"type": f"ax_{kind}", "id": int(element_id), "name": str(item.get("name", ""))})
                return {"ok": True, "id": int(element_id), "role": str(item.get("role", "")), "name": str(item.get("name", "")), "ms": 1.0}
        raise PlanExecutionError("elemento não encontrado na lista atual")

    def frontmost(self) -> str:
        return self.frontmost_app

    def open_target(self, target: str) -> dict[str, Any]:
        if self.open_fails:
            raise PlanExecutionError(f"Não consegui abrir o aplicativo “{target}”.")
        self.opened.append(target)
        self.frontmost_app = target
        return {"target": target, "frontmost": target, "matched": True, "bundle": ""}
