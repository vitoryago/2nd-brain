from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from bro.config import Settings  # noqa: E402
from bro.planner import PlannerError, PlannerReply  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_real_credentials(monkeypatch):
    for key in ("OPENROUTER_API_KEY", "OPENDESIGN_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def settings() -> Settings:
    return Settings(settle_ms=0, launch_settle_ms=0, voice=False, max_steps=6, max_actions=4)


class RecordingPlanner:
    """Planner double that records the context passed by the agent."""

    def __init__(self, replies: list[Any]) -> None:
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def plan(self, task: str, frame: Any, history: list[str], step: int, max_steps: int,
             confirmed_notes: list[str] | None = None, last_error: str = "",
             elements: list[dict[str, Any]] | None = None, app_name: str = "", window: str = "") -> PlannerReply:
        self.calls.append({
            "task": task, "history": list(history), "step": step, "max_steps": max_steps,
            "confirmed_notes": list(confirmed_notes or []), "last_error": last_error, "frame": frame,
            "elements": [dict(item) for item in (elements or [])] or None, "app_name": app_name, "window": window,
        })
        if not self.replies:
            raise PlannerError("roteiro acabou")
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        import json

        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return PlannerReply(text=text, model="teste", request_ms=1.0, usage={})
