"""Pick the right screen backend for the current operating system."""

from __future__ import annotations

import sys
from typing import Any

from .config import Settings
from .screen import FakeScreen, ScreenError
from .screen_portable import PortableScreen


def build_screen(settings: Settings, fake: bool = False) -> Any:
    """Return a real screen for macOS, Linux (X11) or Windows, or the offline fake."""

    if fake:
        return FakeScreen(settings)
    if sys.platform == "darwin":
        from .screen import MacScreen

        return MacScreen(settings)
    if sys.platform.startswith("linux"):
        from .screen_linux import LinuxScreen

        return LinuxScreen(settings)
    if sys.platform == "win32":
        from .screen_windows import WindowsScreen

        return WindowsScreen(settings)
    raise ScreenError(f"O Bro ainda não controla telas neste sistema ({sys.platform}).")
