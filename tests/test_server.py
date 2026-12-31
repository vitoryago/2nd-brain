from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from skydive.server import TaskManager, make_server


class Client:
    def __init__(self, base: str) -> None:
        self.base = base

    def get(self, path: str):
        try:
            with urllib.request.urlopen(self.base + path, timeout=3) as response:
                return response.status, response.headers.get("Content-Type", ""), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get("Content-Type", ""), exc.read()

    def get_json(self, path: str):
        status, _type, body = self.get(path)
        return status, json.loads(body.decode("utf-8"))

    def post(self, path: str, payload):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def wait(self, task_id: str, statuses: set[str], timeout: float = 4.0):
        deadline = time.time() + timeout
        snapshot = None
        while time.time() < deadline:
            code, snapshot = self.get_json(f"/api/tasks/{task_id}")
            assert code == 200
            if snapshot["status"] in statuses:
                return snapshot
            time.sleep(0.03)
        raise AssertionError(f"tarefa {task_id} não chegou em {statuses}; última={snapshot}")


@pytest.fixture
def app(settings):
    manager = TaskManager(settings, fake=True)
    server = make_server(manager, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    client = Client(f"http://127.0.0.1:{server.server_address[1]}")
    try:
        yield client, manager
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def active_waiting(task_id: str, client: Client, **extra):
    return client.wait(task_id, {"waiting_confirmation"}, **extra)


def test_console_and_status(app):
    client, _ = app
    code, content_type, body = client.get("/")
    assert code == 200 and content_type.startswith("text/html")
    html = body.decode("utf-8")
    for marker in ("SKYDIVE", "Simular", "Agir no computador", "DIÁRIO DE BORDO", "PRÉVIA DA TELA", "Pode fazer"):
        assert marker in html
    code, status = client.get_json("/api/status")
    assert code == 200 and status["ok"] is True and status["fake"] is True
    assert status["model"] == "demo" and status["limits"]["body_bytes"] == 65536
    assert status["active_task_id"] is None


def test_fast_shortcut_runs_without_model(app):
    client, _ = app
    code, task = client.post("/api/tasks", {"task": "role para baixo", "mode": "live"})
    assert code == 202 and task["task"] == "role para baixo" and task["mode"] == "live"
    done = client.wait(task["id"], {"done", "error"})
    assert done["status"] == "done" and done["source"] == "fast"
    assert done["timings"]["fast_path"] is True and done["timings"]["model_calls"] == 0
    assert done["actions"][0]["type"] == "scroll" and done["actions"][0]["status"] == "done"
    types = [event["type"] for event in done["events"]]
    assert types[0] == "start" and "plan" in types and "action" in types and types[-1] == "result"
    assert done["say"] == ""


def test_simulation_shows_plan_and_preview_without_touching_anything(app):
    client, _ = app
    code, task = client.post("/api/tasks", {"task": "faça um teste de demonstração", "mode": "dry_run"})
    assert code == 202
    done = client.wait(task["id"], {"done", "error"})
    assert done["status"] == "done" and done["source"] == "model"
    assert done["actions"][0]["status"] == "simulated"
    assert done["say"].startswith("Simulação do próximo passo:")
    assert done["timings"]["model_calls"] == 1
    assert done["frame_url"] == f"/api/tasks/{task['id']}/frame" and done["frame_version"] >= 1
    frame_code, frame_type, frame_bytes = client.get(done["frame_url"])
    assert frame_code == 200 and frame_type == "image/jpeg" and frame_bytes
    assert "privacy" not in done or "frame" not in done  # API never returns raw image bytes inline


def test_confirmation_approve_runs_and_finishes(app):
    client, _ = app
    code, task = client.post("/api/tasks", {"task": "envie uma mensagem para a Maria", "mode": "live"})
    assert code == 202
    waiting = active_waiting(task["id"], client)
    assert waiting["pending_reason"]
    assert waiting["actions"] == [] and waiting["frame_version"] >= 1
    assert waiting["events"][-1]["type"] == "confirmation"
    busy_code, busy = client.post("/api/tasks", {"task": "role para baixo", "mode": "dry_run"})
    assert busy_code == 409 and "andamento" in busy["error"]
    code, accepted = client.post(f"/api/tasks/{task['id']}/confirm", {"approve": True})
    assert code == 200
    done = client.wait(task["id"], {"done", "error", "cancelled"})
    assert done["status"] == "done" and done["actions"][0]["status"] == "done"
    assert done["say"].startswith("Passeio de demonstração")
    assert any(event["type"] == "confirmation" for event in done["events"])


def test_confirmation_deny_cancels_without_acting(app):
    client, _ = app
    _, task = client.post("/api/tasks", {"task": "apague meus arquivos", "mode": "live"})
    active_waiting(task["id"], client)
    code, _ = client.post(f"/api/tasks/{task['id']}/confirm", {"approve": False})
    assert code == 200
    cancelled = client.wait(task["id"], {"cancelled", "error", "done"})
    assert cancelled["status"] == "cancelled" and cancelled["actions"] == []
    assert "não executei" in cancelled["say"].lower()
    # Confirming again after the task ended is a clear conflict, not a silent second run.
    code, error = client.post(f"/api/tasks/{task['id']}/confirm", {"approve": True})
    assert code == 409 and "confirmação" in error["error"]


def test_stop_while_waiting_confirmation(app):
    client, _ = app
    _, task = client.post("/api/tasks", {"task": "publique isto", "mode": "live"})
    active_waiting(task["id"], client)
    code, _ = client.post(f"/api/tasks/{task['id']}/stop", {})
    assert code == 200
    stopped = client.wait(task["id"], {"stopped", "error", "done"})
    assert stopped["status"] == "stopped" and stopped["actions"] == []
    assert "Parei" in stopped["say"]


def test_validation_and_not_found_errors(app):
    client, _ = app
    for payload in ({}, {"task": ""}, {"task": "   "}, {"task": 12}):
        code, data = client.post("/api/tasks", payload)
        assert code == 400 and "error" in data
    code, data = client.post("/api/tasks", {"task": "x", "mode": "turbo"})
    assert code == 400
    for bad_steps in (0, 41, True, "3", 2.5):
        code, _ = client.post("/api/tasks", {"task": "x", "max_steps": bad_steps})
        assert code == 400
    code, _ = client.post("/api/tasks", {"task": "x", "confirmed": "sim"})
    assert code == 400
    code, data = client.post("/api/tasks", {"task": "x" * 2001})
    assert code == 400 and "longa" in data["error"]
    code, data = client.post("/api/tasks", b"{not json")
    assert code == 400
    # A task waiting for confirmation blocks a second one with a clear conflict.
    code, first = client.post("/api/tasks", {"task": "envie uma mensagem", "mode": "live"})
    assert code == 202
    active_waiting(first["id"], client)
    code, _ = client.post("/api/tasks", {"task": "nova aba", "mode": "dry_run"})
    assert code == 409
    # Cancelling releases the desktop for the next task.
    code, _ = client.post(f"/api/tasks/{first['id']}/confirm", {"approve": False})
    assert code == 200
    client.wait(first["id"], {"cancelled"})
    # Unknown routes and task ids.
    assert client.get_json("/api/nada")[0] == 404
    assert client.get_json("/api/tasks/abcdef123456")[0] == 404
    assert client.get(f"/api/tasks/abcdef123456/frame")[0] == 404
    assert client.post("/api/tasks/abcdef123456/stop", {})[0] == 404
    assert client.post("/api/tasks/abcdef123456/confirm", {"approve": True})[0] == 404
    assert client.post("/api/tasks/abcdef123456", {})[0] == 404
    # Confirming something already finished is a conflict.
    code, _ = client.post(f"/api/tasks/{first['id']}/confirm", {"approve": True})
    assert code == 409
    # A confirm request without 'approve' is a bad request.
    code, _ = client.post(f"/api/tasks/{first['id']}/confirm", {})
    assert code == 400
    # A fresh task starts fine after the previous one ended.
    code, second = client.post("/api/tasks", {"task": "nova aba", "mode": "dry_run"})
    assert code == 202
    client.wait(second["id"], {"done"})


def test_list_tasks_is_newest_first(app):
    client, _ = app
    _, first = client.post("/api/tasks", {"task": "role para baixo", "mode": "dry_run"})
    client.wait(first["id"], {"done"})
    _, second = client.post("/api/tasks", {"task": "nova aba", "mode": "dry_run"})
    client.wait(second["id"], {"done"})
    code, data = client.get_json("/api/tasks")
    assert code == 200 and [t["id"] for t in data["tasks"][:2]] == [second["id"], first["id"]]
    assert all("frame_bytes" not in t for t in data["tasks"])


def test_task_accepts_bounded_conversation_context(app):
    client, _ = app
    code, body = client.post("/api/tasks", {"task": "role para baixo 2", "mode": "dry_run", "context": "Pessoa: oi\nSkydive: olá"})
    assert code == 202
    snapshot = client.wait(body["id"], {"done"})
    assert snapshot["status"] == "done"

    code, body = client.post("/api/tasks", {"task": "role para baixo", "context": 123})
    assert code == 400 and "context" in body["error"]
    code, body = client.post("/api/tasks", {"task": "role para baixo", "context": "x" * 4001})
    assert code == 400 and "contexto" in body["error"]
