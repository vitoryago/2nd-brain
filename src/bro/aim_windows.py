"""Per-task Windows guard for explicit repeat orders on the Aim Trainer surface."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes as wt

from .planner import PlannerReply
from .screen import ScreenError
from .screen_windows import WindowsScreen


def _browser(hwnd, point=None):
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wt.HWND
    user.WindowFromPoint.argtypes = [wt.POINT]
    user.WindowFromPoint.restype = wt.HWND
    user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    user.GetAncestor.restype = wt.HWND
    if not hwnd:
        return None
    title = ctypes.create_unicode_buffer(512)
    kind = ctypes.create_unicode_buffer(128)
    user.GetWindowTextW(wt.HWND(hwnd), title, len(title))
    user.GetClassNameW(wt.HWND(hwnd), kind, len(kind))
    name = title.value.lower()
    if kind.value not in ('Chrome_WidgetWin_1', 'MozillaWindowClass'):
        return None
    if 'human benchmark' not in name or 'aim trainer' not in name:
        return None
    if point is not None:
        x, y = point
        child = user.WindowFromPoint(wt.POINT(round(x), round(y)))
        if not child or user.GetAncestor(child, 2) != hwnd:
            return None
    return hwnd, name


def foreground(point=None):
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wt.HWND
    return _browser(user.GetForegroundWindow(), point)


def focus_aim(root):
    """Hand off only from our own window to a unique visible Aim Trainer."""
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wt.HWND
    user.GetAncestor.restype = wt.HWND
    if foreground():
        return
    if user.GetForegroundWindow() != user.GetAncestor(wt.HWND(root.winfo_id()), 2):
        return
    matches = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, unused):
        handle = wt.HWND(hwnd)
        if user.IsWindowVisible(handle) and not user.IsIconic(handle) and _browser(hwnd):
            matches.append(hwnd)
        return True

    user.EnumWindows(visit, 0)
    if len(matches) == 1:
        user.SetForegroundWindow(wt.HWND(matches[0]))


class AimScreen(WindowsScreen):
    allow_local_repeat = True

    def __init__(self, settings):
        super().__init__(settings)
        self.bound = None
        self.until = 0.0

    def _guard(self, point=None):
        if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            raise ScreenError("Missão interrompida com Esc.")
        if time.monotonic() >= self.until:
            raise ScreenError("Tempo de 30 segundos encerrado.")
        if not self.bound or foreground(point) != self.bound:
            raise ScreenError("Abra o Human Benchmark – Aim Trainer em primeiro plano no monitor principal.")

    def capture(self):
        if not self.bound:
            self.bound = foreground()
            self.until = time.monotonic() + 30
        self._guard()
        frame = super().capture()
        self._guard()
        return frame

    def _run_action(self, kind, action):
        if (kind != "click" or action.get("clicks",1) != 1
                or action.get("button","left") != "left" or action.get("modifiers")):
            raise ScreenError("Somente um clique esquerdo por imagem.")
        self._guard((action["x"], action["y"]))
        super()._run_action(kind, action)


class AimStop:
    """No remote guesses or screenshots after losing a visual target."""
    def plan(self, *args, **kwargs):
        return PlannerReply('{"question":"Nenhum alvo único visível. Confira o resultado na página."}',
                            model="local", request_ms=0.0)

    def close(self):
        pass
