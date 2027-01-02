"""Windows screen capture and input using built-in Windows PowerShell and .NET.

No third-party Python package is required. A screenshot is taken with System.Drawing
and input goes through user32.dll (mouse and keyboard events), both available on every
modern Windows install.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .config import Settings
from .screen import PlanExecutionError, ScreenError, _fold_app_name
from .screen_portable import PortableScreen, key_tokens

_WIN_HEADER = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class BroWin {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, int dwData, UIntPtr dwExtraInfo);
  [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT lpPoint);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public struct POINT { public int X; public int Y; }
}
"@
[void][BroWin]::SetProcessDPIAware()
"""

_WIN_ALIASES = {
    "calculadora": ["calc"], "calculadora do mac": ["calc"], "calculator": ["calc"],
    "bloco de notas": ["notepad"], "notepad": ["notepad"],
    "paint": ["mspaint"], "explorador de arquivos": ["explorer"], "finder": ["explorer"],
    "explorer": ["explorer"], "arquivos": ["explorer"], "files": ["explorer"],
    "chrome": ["chrome"], "google chrome": ["chrome"], "edge": ["msedge"], "firefox": ["firefox"],
    "terminal": ["wt", "powershell"], "prompt de comando": ["cmd"],
    "configuracoes": ["ms-settings:"], "settings": ["ms-settings:"],
    "chatgpt": ["ChatGPT"], "whatsapp": ["WhatsApp"], "spotify": ["Spotify"],
    "code": ["code"], "visual studio code": ["code"], "vs code": ["code"],
    "safari": ["msedge"], "textedit": ["notepad"],
}

_WIN_ALIASES.update({
    "microsoft edge": ["msedge"], "mozilla firefox": ["firefox"],
    "navegador": ["chrome", "msedge", "firefox"], "browser": ["chrome", "msedge", "firefox"],
    "navegador web": ["chrome", "msedge", "firefox"],
})
_WIN_ALIASES = {_fold_app_name(name): values for name, values in _WIN_ALIASES.items()}


def _browser_path(name: str) -> str | None:
    if os.name != "nt" or name not in {"chrome", "msedge", "firefox"}:
        return None
    import winreg

    exe = name + ".exe"
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "")
            path = Path(os.path.expandvars(str(value).strip().strip('"')))
            if path.is_absolute() and path.name.lower() == exe and path.is_file():
                return str(path)
        except OSError:
            continue
    folder = {"chrome": "Google/Chrome/Application", "msedge": "Microsoft/Edge/Application",
              "firefox": "Mozilla Firefox"}[name]
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        root = os.getenv(var)
        if root and (path := Path(root) / folder / exe).is_file():
            return str(path)
    return None


_VK = {
    "return": 0x0D, "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B,
    "delete": 0x08, "backspace": 0x08, "forwarddelete": 0x2E, "del": 0x2E,
    "space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "[": 0xDB, "]": 0xDD, "-": 0xBD, "=": 0xBB, "/": 0xBF, "\\": 0xDC,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "`": 0xC0,
}
for _i in range(1, 13):
    _VK[f"f{_i}"] = 0x6F + _i


def _vk(token: str) -> int:
    if token in _VK:
        return _VK[token]
    if len(token) == 1 and token.isalnum():
        return ord(token.upper())
    raise ScreenError(f"Tecla não reconhecida: {token}")


def _mods(tokens: list[str]) -> list[int]:
    out: list[int] = []
    for token in tokens:
        if token in {"cmd", "command", "cmd.", "⌘", "ctrl", "control", "⌃"}:
            out.append(0x11)
        elif token in {"shift", "⇧"}:
            out.append(0x10)
        elif token in {"alt", "option", "opt", "⌥"}:
            out.append(0x12)
        elif token in {"win", "meta"}:
            out.append(0x5B)
    return out


def _ps_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


class WindowsScreen(PortableScreen):
    backend_name = "windows"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.shell = (
            os.environ.get("BRO_POWERSHELL", "").strip()
            or shutil.which("powershell")
            or shutil.which("pwsh")
            or "powershell"
        )
        self._counter = 0
        self.motion = os.name=="nt" and os.getenv("BRO_MOTION")=="1"

    # ------------------------------------------------------------ PowerShell bridge
    def _run_ps(self, script: str, timeout: float = 15.0) -> Any:
        self._counter += 1
        path = self._temp_dir / f"bro-{self._counter}.ps1"
        path.write_text(_WIN_HEADER + "\n" + script, encoding="utf-8-sig")
        try:
            proc = subprocess.run(
                [self.shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError as exc:
            raise ScreenError(f"Não encontrei o PowerShell: {exc}") from None
        except subprocess.TimeoutExpired:
            raise ScreenError("O PowerShell demorou demais para responder.") from None
        finally:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            raise ScreenError(detail[0] if detail else "O PowerShell não conseguiu executar a ação.")
        lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
        if not lines:
            return {}
        try:
            return json.loads(lines[-1])
        except json.JSONDecodeError:
            return {"text": lines[-1]}

    native_link_navigation = True

    def local_controls(self):
        if not self.motion:
            return []
        from .motion import visible_links
        self.screen_width,self.screen_height=self._screen_size()
        try:
            return visible_links(self)
        except Exception:
            return []

    def accessibility(self):
        if self.motion:
            try:
                from .motion import keypad_snapshot
                return keypad_snapshot(self)
            except Exception:
                self.keypad = {}
        return super().accessibility()

    def _probe(self) -> dict[str, Any]:
        if os.name == "nt" and os.getenv("BRO_WINDOWS_MEMORY") == "1":
            import ctypes
            from ctypes.wintypes import POINT
            user = ctypes.windll.user32
            width, height = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
            pt = POINT()
            if width > 0 and height > 0 and user.GetCursorPos(ctypes.byref(pt)):
                return {
                    "ok": True, "screen_width": width, "screen_height": height,
                    "display_count": user.GetSystemMetrics(80) or 1, "screen_capture": True,
                    "accessibility": False, "post_events": True, "listen_events": False,
                    "cursor": {"x": float(pt.x), "y": float(pt.y)},
                }
        answer = self._run_ps(r"""
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$p = New-Object BroWin+POINT
[void][BroWin]::GetCursorPos([ref]$p)
@{ screen_width = $b.Width; screen_height = $b.Height; x = $p.X; y = $p.Y } | ConvertTo-Json -Compress
""", timeout=8.0)
        if not isinstance(answer, dict) or not answer.get("screen_width"):
            raise ScreenError("Não consegui ler o tamanho da tela no Windows.")
        return {
            "ok": True, "screen_width": int(answer["screen_width"]), "screen_height": int(answer["screen_height"]),
            "display_count": 1, "screen_capture": True, "accessibility": False, "post_events": True,
            "listen_events": False, "cursor": {"x": float(answer.get("x") or 0), "y": float(answer.get("y") or 0)},
        }

    def _cursor(self) -> tuple[float, float]:
        if os.name == "nt" and os.getenv("BRO_WINDOWS_MEMORY") == "1":
            import ctypes
            from ctypes.wintypes import POINT
            pt = POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return float(pt.x), float(pt.y)
        answer = self._run_ps(r"""
$p = New-Object BroWin+POINT
[void][BroWin]::GetCursorPos([ref]$p)
@{ x = $p.X; y = $p.Y } | ConvertTo-Json -Compress
""", timeout=6.0)
        if not isinstance(answer, dict):
            raise ScreenError("Não consegui ler a posição do mouse.")
        return float(answer.get("x") or 0), float(answer.get("y") or 0)

    # ------------------------------------------------------------ capture
    def _capture_jpeg(self) -> tuple[bytes, int, int]:
        if os.name == "nt" and os.getenv("BRO_WINDOWS_MEMORY") == "1":
            import io
            try:
                from PIL import Image, ImageGrab
                image = ImageGrab.grab(all_screens=False)
                image.thumbnail((self.settings.viewport_width, image.height), Image.Resampling.BILINEAR)
                buf = io.BytesIO()
                image.convert("RGB").save(buf, format="JPEG", quality=self.settings.jpeg_quality)
                return buf.getvalue(), image.width, image.height
            except (ImportError, OSError):
                pass  # Use the existing PowerShell path on unsupported hosts.
        self._counter += 1
        out = self._temp_dir / f"shot-{os.getpid()}-{self._counter}.jpg"
        script = f"""
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$g.Dispose()
$maxW = {int(self.settings.viewport_width)}
$ratio = [Math]::Min(1.0, $maxW / [double]$bmp.Width)
$w = [Math]::Max(1, [int]($bmp.Width * $ratio))
$h = [Math]::Max(1, [int]($bmp.Height * $ratio))
$small = New-Object System.Drawing.Bitmap $w, $h
$g2 = [System.Drawing.Graphics]::FromImage($small)
$g2.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g2.DrawImage($bmp, 0, 0, $w, $h)
$g2.Dispose()
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object {{ $_.MimeType -eq 'image/jpeg' }}
$enc = New-Object System.Drawing.Imaging.EncoderParameters 1
$enc.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality, [long]{int(self.settings.jpeg_quality)})
$small.Save({_ps_string(str(out))}, $codec, $enc)
$bmp.Dispose(); $small.Dispose()
@{{ width = $w; height = $h }} | ConvertTo-Json -Compress
"""
        try:
            answer = self._run_ps(script, timeout=12.0)
            if not out.exists() or out.stat().st_size == 0:
                raise ScreenError("Não consegui ver a tela no Windows.")
            data = out.read_bytes()
            w = int(answer.get("width") or 0) if isinstance(answer, dict) else 0
            h = int(answer.get("height") or 0) if isinstance(answer, dict) else 0
            return data, w, h
        finally:
            try:
                out.unlink(missing_ok=True)
            except OSError:
                pass

    # ------------------------------------------------------------ actions
    def _move(self, x: float, y: float) -> None:
        if self.motion:
            from .motion import glide
            return glide(self,x,y)
        self._run_ps(f"[void][BroWin]::SetCursorPos({int(round(x))}, {int(round(y))})", timeout=8.0)

    def _click(self, x: float, y: float, button: str, clicks: int, modifiers: list[str]) -> None:
        if os.name == "nt" and os.getenv("BRO_WINDOWS_MEMORY") == "1":
            import ctypes
            user = ctypes.windll.user32
            if self.motion:
                from .motion import glide
                glide(self,x,y)
            elif not user.SetCursorPos(round(x), round(y)):
                raise PlanExecutionError("Não consegui posicionar o ponteiro.")
            down, up = {"left": (2,4), "right": (8,16), "middle": (32,64)}[button]
            mod_vks = _mods(key_tokens(modifiers)) if modifiers else []
            pressed: list[int] = []
            try:
                for vk in mod_vks:
                    if user.GetAsyncKeyState(vk) & 0x8000:
                        continue
                    user.keybd_event(vk, 0, 0, 0)
                    pressed.append(vk)
                for _ in range(max(1, int(clicks))):
                    user.mouse_event(down, 0, 0, 0, 0)
                    try:
                        time.sleep(.035)
                    finally:
                        user.mouse_event(up, 0, 0, 0, 0)
                    if _ + 1 < max(1, int(clicks)):
                        time.sleep(.070)
            finally:
                for vk in reversed(pressed):
                    user.keybd_event(vk, 0, 2, 0)
            return
        downs = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
        down, up = downs.get(button, downs["left"])
        mod_keys = _mods(key_tokens(modifiers))
        lines = [f"[void][BroWin]::SetCursorPos({int(round(x))}, {int(round(y))})", "Start-Sleep -Milliseconds 30"]
        for vk in mod_keys:
            lines.append(f"[BroWin]::keybd_event({vk}, 0, 0, [UIntPtr]::Zero)")
        for index in range(clicks):
            lines.append(f"[BroWin]::mouse_event({down}, 0, 0, 0, [UIntPtr]::Zero)")
            lines.append("Start-Sleep -Milliseconds 35")
            lines.append(f"[BroWin]::mouse_event({up}, 0, 0, 0, [UIntPtr]::Zero)")
            if index + 1 < clicks:
                lines.append("Start-Sleep -Milliseconds 70")
        for vk in reversed(mod_keys):
            lines.append(f"[BroWin]::keybd_event({vk}, 0, 2, [UIntPtr]::Zero)")
        self._run_ps("\n".join(lines), timeout=10.0)

    def _drag(self, x: float, y: float, x2: float, y2: float) -> None:
        steps = 14
        lines = [
            f"[void][BroWin]::SetCursorPos({int(round(x))}, {int(round(y))})",
            "Start-Sleep -Milliseconds 40",
            "[BroWin]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)",
            "Start-Sleep -Milliseconds 50",
        ]
        for i in range(1, steps + 1):
            px = int(round(x + (x2 - x) * i / steps))
            py = int(round(y + (y2 - y) * i / steps))
            lines.append(f"[void][BroWin]::SetCursorPos({px}, {py})")
            lines.append("Start-Sleep -Milliseconds 15")
        lines += ["[BroWin]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)"]
        self._run_ps("\n".join(lines), timeout=10.0)

    def _scroll(self, dx: float, dy: float, x: Any = None, y: Any = None) -> None:
        dx_i = max(-30, min(30, int(round(dx))))
        dy_i = max(-30, min(30, int(round(dy))))
        lines: list[str] = []
        if x is not None and y is not None:
            lines += [f"[void][BroWin]::SetCursorPos({int(round(float(x)))}, {int(round(float(y)))})", "Start-Sleep -Milliseconds 30"]
        if dy_i:
            lines.append(f"[BroWin]::mouse_event(0x0800, 0, 0, {-dy_i * 120}, [UIntPtr]::Zero)")
        if dx_i:
            lines.append(f"[BroWin]::mouse_event(0x01000, 0, 0, {dx_i * 120}, [UIntPtr]::Zero)")
        if lines:
            self._run_ps("\n".join(lines), timeout=10.0)

    def _type(self, text: str) -> None:
        if not text:
            return
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        script = f"""
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded}'))
Set-Clipboard -Value $text
Start-Sleep -Milliseconds 90
[BroWin]::keybd_event(0x11, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 20
[BroWin]::keybd_event(0x56, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 25
[BroWin]::keybd_event(0x56, 0, 2, [UIntPtr]::Zero)
[BroWin]::keybd_event(0x11, 0, 2, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 80
"""
        self._run_ps(script, timeout=10.0)

    def _press(self, keys: list[str]) -> None:
        tokens = key_tokens(keys)
        if not tokens:
            raise ScreenError("Atalho de teclado vazio.")
        mod_tokens = [t for t in tokens if t in {"cmd", "command", "cmd.", "⌘", "ctrl", "control", "⌃", "shift", "⇧", "alt", "option", "opt", "⌥", "win", "meta"}]
        key_tokens_only = [t for t in tokens if t not in mod_tokens]
        if not key_tokens_only:
            raise ScreenError("Atalho de teclado sem tecla final.")
        key_vk = _vk(key_tokens_only[-1])
        mod_vks = _mods(mod_tokens)
        lines: list[str] = []
        for vk in mod_vks:
            lines.append(f"[BroWin]::keybd_event({vk}, 0, 0, [UIntPtr]::Zero)")
            lines.append("Start-Sleep -Milliseconds 15")
        lines.append(f"[BroWin]::keybd_event({key_vk}, 0, 0, [UIntPtr]::Zero)")
        lines.append("Start-Sleep -Milliseconds 25")
        lines.append(f"[BroWin]::keybd_event({key_vk}, 0, 2, [UIntPtr]::Zero)")
        for vk in reversed(mod_vks):
            lines.append(f"[BroWin]::keybd_event({vk}, 0, 2, [UIntPtr]::Zero)")
        self._run_ps("\n".join(lines), timeout=10.0)

    # ------------------------------------------------------------ apps
    def _frontmost(self) -> str:
        answer = self._run_ps(r"""
$h = [BroWin]::GetForegroundWindow()
[uint32]$procId = 0
[void][BroWin]::GetWindowThreadProcessId($h, [ref]$procId)
$p = Get-Process -Id $procId -ErrorAction SilentlyContinue
if ($p) { @{ name = $p.ProcessName; title = $p.MainWindowTitle } | ConvertTo-Json -Compress } else { @{ name = ''; title = '' } | ConvertTo-Json -Compress }
""", timeout=8.0)
        if isinstance(answer, dict):
            return str(answer.get("name") or "") or str(answer.get("title") or "")
        return ""

    def _open_target(self, target: str) -> dict[str, Any]:
        is_url = target.lower().startswith(("http://", "https://"))
        folded = _fold_app_name(target)
        aliases = _WIN_ALIASES.get(folded, [])
        resolved = [path for alias in aliases if (path := _browser_path(alias))]
        candidates = [target] if is_url else resolved or aliases or [target]
        chosen = candidates[0] if candidates else target
        launched = False
        errors: list[str] = []
        for candidate in candidates:
            try:
                self._run_ps(f"Start-Process -FilePath {_ps_string(candidate)}", timeout=10.0)
                chosen = candidate
                launched = True
                break
            except ScreenError as exc:
                errors.append(str(exc))
        if not launched:
            detail = errors[0] if errors else "o Windows não encontrou esse app"
            raise PlanExecutionError(f"Não consegui abrir o aplicativo “{target}”: {detail}")
        if is_url or chosen.endswith(":") or chosen == "explorer":
            return {"target": target, "opened": chosen, "frontmost": self.frontmost(), "matched": True, "bundle": ""}
        wanted = {_fold_app_name(Path(chosen).stem)} if resolved else {_fold_app_name(chosen), folded, _fold_app_name(Path(chosen).stem)}
        front = self._wait_front(wanted)
        if not front:
            raise PlanExecutionError(f"Abri “{target}”, mas ele não veio para a frente. Não consegui confirmar que está visível.")
        return {"target": target, "opened": chosen, "frontmost": front, "matched": True, "bundle": ""}
