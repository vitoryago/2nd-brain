"""Data types shared by the Skydive engine, CLI and local server."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Plan:
    """One decision: what to say, which actions to run, and whether the task is over."""

    actions: list[dict[str, Any]] = field(default_factory=list)
    say: str = ""
    done: bool = False
    need_confirmation: str = ""
    question: str = ""
    source: str = "model"
    raw: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "actions": self.actions,
            "say": self.say,
            "done": self.done,
            "need_confirmation": self.need_confirmation,
            "question": self.question,
            "source": self.source,
        }


@dataclass
class Frame:
    """A screen frame kept in memory while a task runs."""

    jpeg: bytes
    width: int
    height: int
    screen_width: float
    screen_height: float
    capture_ms: float = 0.0

    @property
    def b64(self) -> str:
        import base64

        return base64.b64encode(self.jpeg).decode("ascii")


@dataclass
class AgentResult:
    status: str
    task: str
    mode: str
    say: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    steps: int = 0
    source: str = ""
    model: str = ""
    error: str = ""
    pending_reason: str = ""
    timings: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    verification: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "task": self.task,
            "mode": self.mode,
            "say": self.say,
            "events": self.events,
            "actions": self.actions,
            "steps": self.steps,
            "source": self.source,
            "model": self.model,
            "error": self.error,
            "pending_reason": self.pending_reason,
            "timings": self.timings,
            "confidence": self.confidence,
            "verification": self.verification,
        }
