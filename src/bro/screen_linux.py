"""Linux (X11) screen capture and input using xdotool and ImageMagick.

No third-party Python packages are needed. Wayland sessions work only where XWayland
exposes the screen and input; native Wayland capture is not supported yet.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .config import Settings
from .screen import PlanExecutionError, ScreenError, _fold_app_name
from .screen_portable import PortableScreen, is_modifier, key_tokens

_LINUX_ALIASES = {
    "calculadora": ["gnome-calculator", "kcalc", "galculator", "mate-calc"],
    "calculadora do mac": ["gnome-calculator", "kcalc"],
    "calculator": ["gnome-calculator", "kcalc"],
    "chrome": ["google-chrome", "chromium", "chromium-browser"],
    "google chrome": ["google-chrome", "chromium", "chromium-browser"],
    "firefox": ["firefox"],
    "finder": ["nautilus", "dolphin", "thunar", "nemo"],
    "arquivos": ["nautilus", "dolphin", "thunar", "nemo"],
    "explorer": ["nautilus", "dolphin", "thunar", "nemo"],
    "files": ["nautilus", "dolphin", "thunar", "nemo"],
    "terminal": ["gnome-terminal", "konsole", "xterm"],
    "spotify": ["spotify"],
    "code": ["code"],
    "visual studio code": ["code"],
    "vs code": ["code"],
    "configuracoes": ["gnome-control-center", "systemsettings"],
    "settings": ["gnome-control-center", "systemsettings"],
    "editor de texto": ["gedit", "kate", "mousepad"],
    "text editor": ["gedit", "kate", "mousepad"],
    "notepad": ["gedit", "kate", "mousepad"],
    "whatsapp": ["whatsapp"],
}

_KEY_NAMES = {
    "return": "Return", "enter": "Return", "tab": "Tab", "escape": "Escape", "esc": "Escape",
    "delete": "BackSpace", "backspace": "BackSpace", "forwarddelete": "Delete", "del": "Delete",
    "space": "space", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "home": "Home", "end": "End", "pageup": "Prior", "pagedown": "Next",
    "[": "bracketleft", "]": "bracketright", "-": "minus", "=": "equal", "/": "slash",
    "\\": "backslash", ";": "semicolon", "'": "apostrophe", ",": "comma", ".": "period",
}


def _x_key_name(token: str) -> str:
    if token in _KEY_NAMES:
        return _KEY_NAMES[token]
    if re.fullmatch(r"f([1-9]|1[0-2])", token):
        return token.upper()
    return token


def _modifier(token: str) -> str | None:
    if token in {"cmd", "command", "cmd.", "⌘", "ctrl", "control", "⌃"}:
        return "ctrl"
    if token in {"shift", "⇧"}:
        return "shift"
    if token in {"alt", "option", "opt", "⌥"}:
        return "alt"
    if token in {"win", "meta"}:
        return "super"
    return None


class LinuxScreen(PortableScreen):
    backend_name = "linux"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self._desktop_dirs = [
            Path.home() / ".local/share/applications",
            Path("/usr/share/applications"),
            Path("/usr/local/share/applications"),
            Path("/var/lib/snapd/desktop/applications"),
            Path("/var/lib/flatpak/exports/share/applications"),
        ]
        self._tools = self._check_tools()

    # ------------------------------------------------------------ tools
    def _check_tools(self) -> dict[str, str]:
        if os.name != "posix" or not (os.environ.get("DISPLAY") or "").strip():
            raise ScreenError(
                "O Bro precisa de uma sessão gráfica X11 (DISPLAY) no Linux. "
                "Em Wayland, entre numa sessão X11 ou use o painel pelo navegador."
            )
        xdotool = shutil.which("xdotool")
        if not xdotool:
            raise ScreenError("Falta o xdotool. Instale com: sudo apt install xdotool (ou o equivalente da sua distribuição).")
        convert = shutil.which("convert") or shutil.which("magick")
        shot = shutil.which("import")
        if not convert or (not shot and not shutil.which("gnome-screenshot")):
            raise ScreenError("Falta o ImageMagick para ver a tela. Instale com: sudo apt install imagemagick (ou o equivalente).")
        clipboard = shutil.which("xclip") or shutil.which("xsel")
        if not clipboard:
            raise ScreenError("Falta o xclip para digitar texto acentuado. Instale com: sudo apt install xclip (ou o equivalente).")
        return {"xdotool": xdotool, "convert": convert, "import": shot or "", "clipboard": clipboard}

    def _run(self, args: list[str], timeout: float = 10.0, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(args, input=input_text, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError as exc:
            raise ScreenError(f"Comando não encontrado: {args[0]} ({exc})") from None
        except subprocess.TimeoutExpired:
            raise ScreenError(f"O comando {Path(args[0]).name} demorou demais.") from None

    def _probe(self) -> dict[str, Any]:
        proc = self._run([self._tools["xdotool"], "getdisplaygeometry"], timeout=4.0)
        match = re.search(r"(\d+)\s+(\d+)", proc.stdout)
        if proc.returncode != 0 or not match:
            raise ScreenError("Não consegui ler o tamanho da tela. Verifique se o servidor gráfico X11 está rodando e acessível.")
        width, height = int(match.group(1)), int(match.group(2))
        try:
            cx, cy = self._cursor()
        except ScreenError:
            cx, cy = 0.0, 0.0
        return {
            "ok": True, "screen_width": width, "screen_height": height, "display_count": 1,
            "screen_capture": True, "accessibility": False, "post_events": True, "listen_events": False,
            "cursor": {"x": cx, "y": cy}, "display": os.environ.get("DISPLAY", ""),
        }

    def _cursor(self) -> tuple[float, float]:
        proc = self._run([self._tools["xdotool"], "getmouselocation", "--shell"], timeout=4.0)
        x = re.search(r"X=(\d+)", proc.stdout)
        y = re.search(r"Y=(\d+)", proc.stdout)
        if proc.returncode != 0 or not x or not y:
            raise ScreenError("Não consegui ler a posição do mouse.")
        return float(x.group(1)), float(y.group(1))

    # ------------------------------------------------------------ capture
    def _capture_jpeg(self) -> tuple[bytes, int, int]:
        token = f"{int(time.time() * 1000)}-{os.getpid()}"
        raw = str(self._temp_dir / f"shot-{token}.png")
        out = str(self._temp_dir / f"shot-{token}.jpg")
        try:
            if self._tools.get("import"):
                shot = self._run([self._tools["import"], "-silent", "-window", "root", raw], timeout=8.0)
            else:
                shot = self._run(["gnome-screenshot", "-f", raw], timeout=8.0)
            if shot.returncode != 0 or not Path(raw).exists():
                detail = (shot.stderr or shot.stdout or "").strip().splitlines()
                raise ScreenError(
                    "Não consegui ver a tela: " + (detail[0] if detail else "captura falhou")
                )
            tool = self._tools["convert"]
            args = [tool, raw] if Path(tool).name != "magick" else [tool, raw]
            args += ["-resize", f"{self.settings.viewport_width}x>", "-quality", str(self.settings.jpeg_quality), out]
            conv = self._run(args, timeout=10.0)
            if conv.returncode != 0 or not Path(out).exists():
                detail = (conv.stderr or conv.stdout or "").strip().splitlines()
                raise ScreenError("Não consegui preparar a foto da tela: " + (detail[0] if detail else "conversão falhou"))
            data = Path(out).read_bytes()
            return data, 0, 0
        finally:
            for path in (raw, out):
                try:
                    os.unlink(path)
                except OSError:
                    pass

    # ------------------------------------------------------------ actions
    def _move(self, x: float, y: float) -> None:
        proc = self._run([self._tools["xdotool"], "mousemove", str(round(x)), str(round(y))], timeout=5.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui mover o mouse.")

    def _click(self, x: float, y: float, button: str, clicks: int, modifiers: list[str]) -> None:
        number = {"left": "1", "middle": "2", "right": "3"}.get(button, "1")
        mods = [m for m in (_modifier(token) for token in key_tokens(modifiers)) if m]
        cmd = [self._tools["xdotool"]]
        for mod in mods:
            cmd += ["keydown", mod]
        cmd += ["mousemove", str(round(x)), str(round(y)), "click", "--repeat", str(clicks), "--delay", "60", number]
        for mod in reversed(mods):
            cmd += ["keyup", mod]
        proc = self._run(cmd, timeout=8.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui clicar.")

    def _drag(self, x: float, y: float, x2: float, y2: float) -> None:
        cmd = [
            self._tools["xdotool"], "mousemove", str(round(x)), str(round(y)),
            "mousedown", "1", "sleep", "0.05", "mousemove", str(round(x2)), str(round(y2)),
            "sleep", "0.05", "mouseup", "1",
        ]
        proc = self._run(cmd, timeout=8.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui arrastar.")

    def _scroll(self, dx: float, dy: float, x: Any = None, y: Any = None) -> None:
        dx_i = max(-30, min(30, int(round(dx))))
        dy_i = max(-30, min(30, int(round(dy))))
        if not dx_i and not dy_i:
            return
        cmd = [self._tools["xdotool"]]
        if x is not None and y is not None:
            cmd += ["mousemove", str(round(float(x))), str(round(float(y)))]
        if dy_i:
            cmd += ["click", "--repeat", str(abs(dy_i)), "--delay", "25", "5" if dy_i > 0 else "4"]
        if dx_i:
            cmd += ["click", "--repeat", str(abs(dx_i)), "--delay", "25", "7" if dx_i > 0 else "6"]
        proc = self._run(cmd, timeout=8.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui rolar a tela.")

    def _type(self, text: str) -> None:
        if not text:
            return
        clipboard = self._tools["clipboard"]
        if Path(clipboard).name.startswith("xsel"):
            put = self._run([clipboard, "--clipboard", "--input"], input_text=text, timeout=5.0)
        else:
            put = self._run([clipboard, "-selection", "clipboard"], input_text=text, timeout=5.0)
        if put.returncode != 0:
            raise ScreenError("Não consegui colocar o texto na área de transferência.")
        time.sleep(0.08)
        proc = self._run([self._tools["xdotool"], "key", "--clearmodifiers", "ctrl+v"], timeout=5.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui colar o texto.")

    def _press(self, keys: list[str]) -> None:
        tokens = key_tokens(keys)
        if not tokens:
            raise ScreenError("Atalho de teclado vazio.")
        parts: list[str] = []
        key_name = ""
        for token in tokens:
            mod = _modifier(token)
            if mod:
                parts.append(mod)
            else:
                key_name = _x_key_name(token)
        if not key_name:
            if not parts:
                raise ScreenError("Atalho de teclado vazio.")
            key_name = parts.pop()
        parts.append(key_name)
        proc = self._run([self._tools["xdotool"], "key", "--clearmodifiers", "+".join(parts)], timeout=5.0)
        if proc.returncode != 0:
            raise ScreenError("Não consegui enviar o atalho de teclado.")

    # ------------------------------------------------------------ apps
    def _frontmost(self) -> str:
        proc = self._run([self._tools["xdotool"], "getactivewindow"], timeout=3.0)
        window = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
        if proc.returncode != 0 or not window:
            return ""
        xprop = shutil.which("xprop")
        if xprop:
            info = self._run([xprop, "-id", window, "WM_CLASS"], timeout=3.0)
            quoted = re.findall(r'"([^"]+)"', info.stdout)
            if quoted:
                return quoted[-1]
        name = self._run([self._tools["xdotool"], "getwindowname", window], timeout=3.0)
        return name.stdout.strip()

    def _find_desktop(self, names: list[str]) -> tuple[str, str] | None:
        folded_names = {_fold_app_name(n) for n in names if n}
        for folder in self._desktop_dirs:
            try:
                entries = sorted(folder.iterdir())
            except OSError:
                continue
            for path in entries:
                if path.suffix != ".desktop":
                    continue
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if "[Desktop Entry]" not in content:
                    continue
                labels = re.findall(r"^Name(?:\[[^\]]+\])?=(.+)$", content, flags=re.MULTILINE)
                folded = {_fold_app_name(label.strip()) for label in labels}
                folded.add(_fold_app_name(path.stem))
                if folded & folded_names:
                    exec_match = re.search(r"^Exec=(.+)$", content, flags=re.MULTILINE)
                    return path.stem, (exec_match.group(1).strip() if exec_match else "")
        return None

    def _open_target(self, target: str) -> dict[str, Any]:
        is_url = target.lower().startswith(("http://", "https://"))
        if is_url:
            opener = shutil.which("xdg-open")
            if not opener:
                raise PlanExecutionError("Falta o xdg-open para abrir sites.")
            try:
                subprocess.Popen([opener, target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as exc:
                raise PlanExecutionError(f"Não consegui abrir o site “{target}”: {exc}") from None
            return {"target": target, "opened": target, "frontmost": self.frontmost(), "matched": True, "bundle": ""}
        folded = _fold_app_name(target)
        candidates = list(_LINUX_ALIASES.get(folded, [])) + [target]
        resolved = ""
        launched = False
        for candidate in candidates:
            found = shutil.which(candidate)
            if not found:
                continue
            try:
                subprocess.Popen([found], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                continue
            resolved = candidate
            launched = True
            break
        if not launched:
            desktop = self._find_desktop([target] + _LINUX_ALIASES.get(folded, []))
            if desktop:
                desktop_id, _exec = desktop
                resolved = desktop_id
                for launcher in ("gtk-launch", "gio"):
                    binary = shutil.which(launcher)
                    if not binary:
                        continue
                    args = [binary, "launch", desktop_id] if launcher == "gtk-launch" else [binary, "launch", str(next((p / f"{desktop_id}.desktop" for p in self._desktop_dirs if (p / f"{desktop_id}.desktop").exists()), ""))]
                    try:
                        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        launched = True
                        break
                    except OSError:
                        continue
        if not launched:
            raise PlanExecutionError(f"Não consegui abrir o aplicativo “{target}”: não encontrei um comando ou atalho .desktop com esse nome.")
        if resolved == target and folded not in {_fold_app_name(c) for c in candidates[:-1]}:
            # Keep the person's word for the verifier; the OS tool was found under the same name.
            pass
        wanted = {_fold_app_name(resolved), folded}
        front = self._wait_front(wanted)
        if not front:
            raise PlanExecutionError(f"Abri “{target}”, mas ele não veio para a frente. Não consegui confirmar que está visível.")
        return {"target": target, "opened": resolved, "frontmost": front, "matched": True, "bundle": ""}
