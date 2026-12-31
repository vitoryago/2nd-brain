"""Shared pieces for the Linux and Windows screen backends.

Both systems have no Swift helper. They take a screenshot and use the system's own
input tools, so the planner works in screenshot mode (no accessibility list).
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Any

from .config import Settings
from .models import Frame
from .screen import PlanExecutionError, ScreenError, _fold_app_name, _jpeg_size


class PortableScreen:
    """Base class for real Linux and Windows desktops."""

    backend_name = "portable"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._temp = tempfile.TemporaryDirectory(prefix="bro-")
        self._temp_dir = Path(self._temp.name)
        self._info: dict[str, Any] | None = None

    # ------------------------------------------------------------ public API
    def doctor(self) -> dict[str, Any]:
        info = dict(self._probe())
        info.setdefault("ok", True)
        info["backend"] = self.backend_name
        self._info = info
        return info

    def _probe(self) -> dict[str, Any]:
        raise NotImplementedError

    def _screen_size(self) -> tuple[float, float]:
        if self._info is None:
            self.doctor()
        info = self._info or {}
        return float(info.get("screen_width") or 1920), float(info.get("screen_height") or 1080)

    def cursor(self) -> tuple[float, float]:
        return self._cursor()

    def _cursor(self) -> tuple[float, float]:
        raise NotImplementedError

    def capture(self) -> Frame:
        started = time.perf_counter()
        data, width, height = self._capture_jpeg()
        if not data:
            raise ScreenError("Não consegui ver a tela.")
        if not width or not height:
            width, height = _jpeg_size(data)
        sw, sh = self._screen_size()
        return Frame(
            jpeg=data, width=width, height=height, screen_width=sw, screen_height=sh,
            capture_ms=(time.perf_counter() - started) * 1000.0,
        )

    def _capture_jpeg(self) -> tuple[bytes, int, int]:
        raise NotImplementedError

    def run_native(self, actions: list[dict[str, Any]]) -> dict[str, Any]:
        started = time.perf_counter()
        results: list[dict[str, Any]] = []
        for action in actions:
            item = dict(action)
            kind = str(item.get("type", "")).lower()
            action_started = time.perf_counter()
            try:
                self._run_action(kind, item)
            except PlanExecutionError:
                raise
            except ScreenError as exc:
                raise PlanExecutionError(str(exc)) from None
            except Exception as exc:  # keep the public error short and useful
                raise PlanExecutionError(f"Falha ao executar {kind or 'ação'}: {exc}") from None
            results.append({
                "type": str(item.get("type", "?")), "ok": True, "error": "",
                "ms": (time.perf_counter() - action_started) * 1000.0,
            })
        return {"ok": True, "results": results, "ms": (time.perf_counter() - started) * 1000.0}

    def _run_action(self, kind: str, action: dict[str, Any]) -> None:
        if kind in {"wait", "sleep"}:
            time.sleep(max(0.0, min(float(action.get("ms", 250)), 10000.0)) / 1000.0)
            return
        if kind == "move":
            self._move(float(action["x"]), float(action["y"]))
        elif kind in {"click", "double_click"}:
            clicks = int(action.get("clicks", 2 if kind == "double_click" else 1))
            self._click(
                float(action["x"]), float(action["y"]),
                str(action.get("button", "left")).lower(), max(1, min(clicks, 3)),
                [str(k) for k in (action.get("modifiers") or [])],
            )
        elif kind == "drag":
            self._drag(float(action["x"]), float(action["y"]), float(action["x2"]), float(action["y2"]))
        elif kind == "scroll":
            self._scroll(
                float(action.get("dx", 0) or 0), float(action.get("dy", 0) or 0),
                action.get("x"), action.get("y"),
            )
        elif kind in {"type", "write", "text"}:
            self._type(str(action.get("text", "")))
        elif kind in {"press", "key", "hotkey"}:
            self._press([str(k) for k in (action.get("keys") or [])])
        else:
            raise PlanExecutionError(f"Ação não suportada nesta plataforma: {kind}")

    # OS hooks
    def _move(self, x: float, y: float) -> None:
        raise NotImplementedError

    def _click(self, x: float, y: float, button: str, clicks: int, modifiers: list[str]) -> None:
        raise NotImplementedError

    def _drag(self, x: float, y: float, x2: float, y2: float) -> None:
        raise NotImplementedError

    def _scroll(self, dx: float, dy: float, x: Any = None, y: Any = None) -> None:
        raise NotImplementedError

    def _type(self, text: str) -> None:
        raise NotImplementedError

    def _press(self, keys: list[str]) -> None:
        raise NotImplementedError

    def frontmost(self) -> str:
        return self._frontmost()

    def _frontmost(self) -> str:
        raise NotImplementedError

    def open_target(self, target: str) -> dict[str, Any]:
        return self._open_target(target)

    def _open_target(self, target: str) -> dict[str, Any]:
        raise NotImplementedError

    # ------------------------------------------------------------ accessibility
    def accessibility(self) -> dict[str, Any]:
        """No cross-platform accessibility tree yet; the agent falls back to screenshots."""

        started = time.perf_counter()
        return {
            "ok": True, "elements": [], "app": "", "window": "",
            "ms": (time.perf_counter() - started) * 1000.0,
        }

    def ax_act(self, kind: str, element_id: int) -> dict[str, Any]:
        raise PlanExecutionError("Nesta plataforma o Bro usa a foto da tela, não a lista de elementos.")

    def close(self) -> None:
        try:
            self._temp.cleanup()
        except Exception:
            pass

    # ------------------------------------------------------------ helpers
    def _wait_front(self, wanted: set[str], timeout: float = 2.6) -> str:
        wanted = {item for item in wanted if item}
        if not wanted:
            return ""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            front = self.frontmost()
            folded = _fold_app_name(front)
            if front and any(folded == item or item in folded or folded in item for item in wanted):
                time.sleep(0.35)
                return front
            time.sleep(0.12)
        return ""


def key_tokens(keys: list[str] | str) -> list[str]:
    """Accept ["cmd","shift","t"] or "cmd+shift+t" and return clean lower-case tokens."""

    if isinstance(keys, str):
        raw = keys.replace(" ", "+").split("+")
    else:
        raw = list(keys)
    return [str(k).strip().lower() for k in raw if str(k).strip()]


def is_modifier(token: str) -> bool:
    return token in {
        "cmd", "command", "cmd.", "⌘", "ctrl", "control", "⌃", "shift", "⇧",
        "alt", "option", "opt", "⌥", "altgr", "win", "meta",
    }
