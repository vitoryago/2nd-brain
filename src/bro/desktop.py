"""Bro desktop: a small cross-platform window (Tkinter) for Linux and Windows.

It embeds the same local engine used by the Mac app and the web console. On Linux and
Windows the planner sees screenshots; typing and clicking go through the system's own
tools. Voice input stays in the macOS app for now.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import __version__
from .agent import status_title
from .config import PROVIDER_SPECS, Settings


# ------------------------------------------------------------------ config / keys
def config_dir() -> Path:
    custom = os.environ.get("BRO_CONFIG_DIR", "").strip()
    if custom:
        return Path(custom).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "Bro"
    return Path.home() / ".config" / "bro"


_KEY_FILES = {
    "OPENROUTER_API_KEY": "openrouter_key",
    "OPENAI_API_KEY": "openai_key",
    "ANTHROPIC_API_KEY": "anthropic_key",
}


def load_keys(env: dict[str, str] | None = None, folder: Path | None = None) -> list[str]:
    """Fill missing provider keys from simple text files in the config folder."""

    target = os.environ if env is None else env
    directory = folder or config_dir()
    loaded: list[str] = []
    for env_name, filename in _KEY_FILES.items():
        if (target.get(env_name) or "").strip():
            continue
        path = directory / filename
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if value:
            target[env_name] = value
            loaded.append(env_name)
    return loaded


# ------------------------------------------------------------------ embedded engine
class EmbeddedEngine:
    """Runs TaskManager and the local HTTP API in a background thread of this process."""

    def __init__(self, settings: Settings, fake: bool = False) -> None:
        from .server import TaskManager, make_server

        if os.name=="nt" and not fake and os.getenv("BRO_MOTION")=="1":
            try:
                from uiautomation.uiautomation import _AutomationClient
                _AutomationClient.instance()
            except Exception:
                pass  # Optional adapter; screenshot planning remains available.
        self.manager = TaskManager(settings, fake=fake)
        self.server = make_server(self.manager, host="127.0.0.1", port=0, quiet=True)
        self.port = int(self.server.server_address[1])
        self.base = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self._thread.start()

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 8.0) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                payload = json.load(exc)
            except Exception:
                payload = {"error": f"HTTP {exc.code}"}
            raise RuntimeError(str(payload.get("error") or f"HTTP {exc.code}")) from None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"O motor local não respondeu: {exc.reason}") from None

    def status(self) -> dict[str, Any]:
        return self._request("GET", "/api/status")

    def submit(self, task: str, mode: str, context: str = "") -> dict[str, Any]:
        return self._request("POST", "/api/tasks", {"task": task, "mode": mode, "context": context})

    def task(self, task_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/tasks/{task_id}")

    def confirm(self, task_id: str, approve: bool) -> dict[str, Any]:
        return self._request("POST", f"/api/tasks/{task_id}/confirm", {"approve": approve})

    def stop(self, task_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/tasks/{task_id}/stop", {})

    def close(self) -> None:
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass


# ------------------------------------------------------------------ palette / helpers
BG = "#17161e"
CARD = "#24232e"
CARD_SOFT = "#302e3e"
LINE = "#524b6a"
TEXT = "#f6f4ff"
MUTED = "#b5b1c8"
CYAN = "#c0acff"
BLUE = "#2B9DFF"
AMBER = "#d1baff"
GREEN = "#62E3A4"
CORAL = "#FF6B7A"

TERMINAL = {"done", "cancelled", "stopped", "needs_user", "max_steps", "error", "paused_takeover", "needs_confirmation"}


def ui_font() -> str:
    if sys.platform == "darwin":
        return "Helvetica Neue"
    if sys.platform == "win32":
        return "Segoe UI"
    return "DejaVu Sans"


def _rounded_polygon(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def draw_logo(canvas: Any, size: int = 38) -> None:
    """The Bro mark: a cyan rounded square with a V under an arc and an amber dot."""

    s = size / 48.0
    canvas.create_polygon(_rounded_polygon(0, 0, size, size, 11 * s), smooth=True, fill="#c0acff", outline="")
    # Draw the mark over the fill: arc, V and the small amber dot.
    arc = [(10 * s, 22 * s), (14 * s, 14 * s), (24 * s, 12 * s), (34 * s, 14 * s), (38 * s, 22 * s)]
    flat = [v for point in arc for v in point]
    canvas.create_line(*flat, fill="#04101E", width=max(2, round(3.2 * s)), capstyle="round", joinstyle="round", smooth=True)
    v = [(17 * s, 22 * s), (24 * s, 37 * s), (31 * s, 22 * s)]
    flat_v = [val for point in v for val in point]
    canvas.create_line(*flat_v, fill="#04101E", width=max(2, round(3.2 * s)), capstyle="round", joinstyle="round")
    r = 2.4 * s
    cx, cy = 24 * s, 40 * s
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=AMBER, outline="")


def friendly_status(status: str, mode: str) -> str:
    mapping = {
        "queued": "Na fila…", "running": "Trabalhando…", "waiting_confirmation": "Esperando seu ok",
        "done": "Concluído", "cancelled": "Cancelado", "stopped": "Parado", "needs_user": "Preciso de você",
        "max_steps": "Limite de passos", "error": "Deu erro", "paused_takeover": "Pausado",
        "needs_confirmation": "Esperando seu ok",
    }
    return mapping.get(status, status.title())


class BroDesktop:
    """Tkinter window. Kept small and dependency-free so PyInstaller can package it anywhere."""

    def __init__(self, engine: EmbeddedEngine, settings: Settings, mode: str = "live", smoke: bool = False) -> None:
        import tkinter as tk

        class FlatButton(tk.Label):
            """A colored, borderless button that keeps its palette on macOS, Linux and Windows."""

            def __init__(self, master: Any, text: str, command: Any, bg: str, fg: str, font: tuple[Any, ...], **kw: Any) -> None:
                padx = kw.pop("padx", 14)
                pady = kw.pop("pady", 8)
                state = kw.pop("state", "normal")
                enabled = state != "disabled"
                super().__init__(master, text=text, bg=bg, fg=fg if enabled else MUTED, font=font, padx=padx,
                                 pady=pady, cursor="hand2" if enabled else "arrow")
                self._command = command
                self._enabled = enabled
                self._base_fg = fg
                self.configure(takefocus=True)
                self.bind("<Button-1>", self._on_click)
                self.bind("<space>", self._on_click)
                self.bind("<Return>", self._on_click)

            def _on_click(self, _event: Any = None) -> None:
                if self._enabled and self._command:
                    self._command()

            def configure(self, cnf: Any = None, **kwargs: Any) -> Any:
                state = kwargs.pop("state", None)
                if state is not None:
                    self._enabled = state != "disabled"
                    kwargs["cursor"] = "hand2" if self._enabled else "arrow"
                    if not self._enabled:
                        kwargs.setdefault("fg", MUTED)
                    else:
                        kwargs.setdefault("fg", self._base_fg)
                if "fg" in kwargs and state is None:
                    self._base_fg = kwargs["fg"]
                return super().configure(cnf, **kwargs)

            config = configure

        self.FlatButton = FlatButton
        self.tk = tk
        self.engine = engine
        self.settings = settings
        self.mode = mode if mode in {"live", "dry_run"} else "live"
        self.smoke = smoke
        self.task_id: str | None = None
        self.active_status = ""
        self.busy = False
        self.confirming = False
        self._last_event_count = 0
        self._status = {}
        try:
            self._status = engine.status()
        except Exception as exc:
            self._status = {"ok": False, "error": str(exc)}

        self.root = tk.Tk()
        self.root.title("Bro")
        self.root.configure(bg=BG)
        self.root.geometry("550x460")
        self.root.minsize(380, 280)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.font = ui_font()
        from .memory import Memory
        persist = sys.platform=="win32" and not smoke and not engine.manager.fake
        self.memory = Memory(config_dir()/"conversation.dpapi" if persist else None)
        self._build()
        for who, msg in self.memory.data["turns"]:
            tags = ("user_name","user") if who=="Você" else ("bro_name","bro")
            self._append(who,msg,*tags)
        if self.memory.data["state"]=="interrompida":
            self.card_detail.configure(text="Missão interrompida. Escreva “continue” para retomar.")
        if self.memory.warning:
            self.card_detail.configure(text=self.memory.warning,fg=CORAL)
        self._refresh_status()
        if self.smoke:
            self.root.after(700, self._smoke_done)
        else:
            self.root.after(200, self.root.focus_force)
            self.root.after(250, self.entry.focus_set)
        self.root.after(140, self._poll)

    # -------------------------------------------------------------- layout
    def _label(self, parent: Any, text: str, size: int = 12, color: str = TEXT, weight: str = "normal", **kw: Any) -> Any:
        return self.tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=color, font=(self.font, size, weight), **kw)

    def _button(self, parent: Any, text: str, command: Any, bg: str, fg: str = "#04101E", size: int = 12, **kw: Any) -> Any:
        return self.FlatButton(parent, text, command, bg, fg, (self.font, size, "bold"), **kw)

    def _build(self) -> None:
        from .spiral import Vortex, header
        tk, root = self.tk, self.root
        root.configure(bg=BG)
        root.resizable(False,False)
        root.attributes("-alpha",0.0)
        bar = header(root,tk,self.font,self.new_conversation,
                     lambda: self.spiral.collapse(root.iconify),self.close)
        bar.pack(fill="x",padx=7)
        self.status_label = self._label(bar,"●  Pronto",10,GREEN)
        self.status_label.pack(side="left")
        def start(e):
            self.offset=(e.x_root-root.winfo_x(),e.y_root-root.winfo_y())
        def drag(e):
            root.geometry("+%d+%d"%(max(0,e.x_root-self.offset[0]),max(0,e.y_root-self.offset[1])))
        for w in [bar]+[x for x in bar.winfo_children() if isinstance(x,tk.Label)]:
            w.bind("<Button-1>",start)
            w.bind("<B1-Motion>",drag)
        self.body=tk.Frame(root,bg=BG)
        self.body.pack(fill="both",expand=True,padx=22,pady=(0,18))
        mark=self._label(self.body,"")
        mark.pack()
        self.spiral=Vortex(root,mark)
        from PIL import Image, ImageDraw, ImageTk
        from .spiral import draw
        icon=Image.new("RGB",(128,128),BG)
        draw(ImageDraw.Draw(icon),64,64,58,0,.8)
        self._icon=ImageTk.PhotoImage(icon,master=root)
        root.iconphoto(True,self._icon)
        root.bind("<Motion>",self.spiral.pulse,add="+")
        root.bind("<KeyPress>",self.spiral.pulse,add="+")
        root.bind("<Map>",lambda e:self.spiral.pulse() if e.widget==root else None,add="+")
        self.card_title=self._label(self.body,"",17,TEXT,"bold")
        self.card_title.pack(pady=(0,4))
        self.card_detail=self._label(self.body,"",10,MUTED,wraplength=480,justify="center")
        self.card_detail.pack()
        approval=tk.Frame(self.body,bg=BG)
        approval.pack()
        self.confirm_row=tk.Frame(approval,bg=BG)
        for title,cmd,color in (("Confirmar ação",self.confirm_yes_action,CYAN),("Cancelar",self.confirm_no_action,CARD_SOFT)):
            self._button(self.confirm_row,title,cmd,color,BG if color==CYAN else TEXT,10).pack(side="left",padx=4)
        self.chat=tk.Text(self.body,height=5,width=1,bg=BG,fg=TEXT,bd=0,highlightthickness=0,
                          wrap="word",font=(self.font,10),state="disabled",spacing1=2)
        for tag,color in dict(user_name=CYAN,bro_name=GREEN,user=TEXT,bro=TEXT,meta=MUTED,error=CORAL).items():
            self.chat.tag_configure(tag,foreground=color)
        self.box=tk.Frame(self.body,bg=CARD,highlightthickness=1,highlightbackground=LINE)
        self.box.pack(fill="x",pady=(18,12))
        self.entry=tk.Text(self.box,height=3,width=1,wrap="word",font=(self.font,13),fg=TEXT,bg=CARD,
                           insertbackground=CYAN,selectbackground="#58518d",highlightthickness=0,bd=0,undo=True)
        self.entry.pack(fill="x",padx=15,pady=(14,10))
        self.hint=self._label(self.entry,"Escreva sua ordem…",13,MUTED,bg=CARD)
        self.hint.place(x=1,y=0)
        self.hint.bind("<Button-1>",lambda e:self.entry.focus_set())
        self.entry.bind("<Return>",self._on_return)
        self.entry.bind("<KeyRelease>",self._on_entry_key)
        self.entry.bind("<<Modified>>",self._modified)
        self.entry.bind("<FocusIn>",lambda e:self.box.configure(highlightbackground="#9482da"))
        self.entry.bind("<FocusOut>",lambda e:self.box.configure(highlightbackground=LINE))
        controls=tk.Frame(self.box,bg=CARD)
        controls.pack(fill="x",padx=10,pady=(0,10))
        self.mode_frame=tk.Frame(controls,bg=CARD_SOFT)
        self.mode_frame.pack(side="left")
        self.act_button=self._button(self.mode_frame,"Agir",lambda:self._set_mode("live"),CARD_SOFT,TEXT,10,padx=12,pady=7)
        self.sim_button=self._button(self.mode_frame,"Simular",lambda:self._set_mode("dry_run"),CARD_SOFT,TEXT,10,padx=12,pady=7)
        self.act_button.pack(side="left")
        self.sim_button.pack(side="left")
        self.send_button=self._button(controls,"Enviar  ↑",self.send,CYAN,BG,11,padx=16,pady=7)
        self.send_button.pack(side="right")
        self.stop_button=self._button(controls,"Parar",self.stop,CARD,CORAL,10,state="disabled",padx=10)
        self.stop_button.pack(side="right",padx=5)
        foot=tk.Frame(self.body,bg=BG)
        foot.pack(fill="x")
        self.provider_label=self._label(foot,"",9,CYAN,"bold")
        self.provider_label.pack(side="left")
        self.footer_label=self._label(foot,"",9,MUTED)
        self.footer_label.pack(side="left",padx=6)
        self._label(foot,"Enter  ↵",9,MUTED).pack(side="right")
        root.bind("<Escape>",lambda e:self.stop() if self.busy else self.spiral.collapse(root.iconify))
        self._paint_mode()
        root.update_idletasks()
        self._resize()
        root.update_idletasks()
        root.geometry("+%d+%d"%((root.winfo_screenwidth()-root.winfo_width())//2,max(0,(root.winfo_screenheight()-root.winfo_height())//2)))
        if sys.platform=="win32":
            import ctypes
            u=ctypes.windll.user32
            h=u.GetParent(root.winfo_id())
            u.SetWindowLongW(h,-16,u.GetWindowLongW(h,-16)&~0x00C00000)
            u.SetWindowPos(h,0,0,0,0,0,0x27)
            try:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(h,33,ctypes.byref(ctypes.c_int(2)),4)
            except OSError:
                pass
        root.attributes("-alpha",1.0)
        root.after(100,lambda:root.geometry("+%d+%d"%(max(0,(root.winfo_screenwidth()-root.winfo_width())//2),max(0,(root.winfo_screenheight()-root.winfo_height())//3))))
        root.after(220,self.entry.focus_set)

    def _resize(self):
        self.root.update_idletasks()
        height=min(self.root.winfo_screenheight()-70,self.root.winfo_reqheight())
        self.root.geometry(f"550x{height}")

    def _modified(self,event=None):
        if self.entry.edit_modified():
            self.entry.edit_modified(False)
            if self.entry.get("1.0","end-1c"):
                self.hint.place_forget()
            else:
                self.hint.place(x=1,y=0)

    def _welcome(self):
        self.chat.pack_forget()
        self.entry.delete("1.0","end")
        self.entry.configure(height=3)
        self._set_status_text("Pronto",GREEN)
        self.entry.focus_set()
        self.root.after_idle(self._resize)

    def _paint_mode(self):
        live=self.mode=="live"
        for button,active in [(self.act_button,live),(self.sim_button,not live)]:
            button.configure(bg="#493e68" if active else CARD_SOFT,fg=TEXT if active else MUTED)
        self.send_button.configure(text="Enviar  ↑" if live else "Simular  ↑")
        self.card_title.configure(text="O que vamos fazer?" if live else "Simular uma ordem",fg=TEXT)
        self.card_detail.configure(text="O Bro pode ver a tela, clicar e digitar." if live else "Veja o plano antes de executar qualquer ação.")
        self.spiral.pulse()

    def _set_mode(self, mode: str) -> None:
        if self.busy:
            return
        self.mode = mode
        self._paint_mode()

    def _append(self, who: str, text: str, *tags: str) -> None:
        self.chat.configure(state="normal")
        if not self.chat.get("1.0", "end").strip():
            pass
        elif self.chat.get("end-2c", "end-1c").strip():
            self.chat.insert("end", "\n\n")
        if who:
            self.chat.insert("end", who + "\n", (tags[0] if tags else "meta",))
            self.chat.insert("end", text, tuple(tags[1:]) if len(tags) > 1 else ())
        else:
            self.chat.insert("end", text, tuple(tags) if tags else ("meta",))
        self.chat.configure(state="disabled")
        self.chat.pack(before=self.box,fill="x",pady=(10,0))
        self.chat.see("end")
        self.root.after_idle(self._resize)

    def _refresh_status(self) -> None:
        status = self._status or {}
        platform_name = {"darwin": "macOS", "linux": "Linux", "win32": "Windows"}.get(sys.platform, sys.platform)
        backend = status.get("backend") or {}
        if status.get("ok"):
            self.footer_label.configure(
                text="DeepSeek 1214 Eco" if status.get("model")=="deepseek-v4.1-flash-eco-1214" else str(status.get("model","")),
                fg=MUTED,
            )
            self.provider_label.configure(text=str(status.get("provider") or "").replace("openrouter", "OpenRouter").replace("openai", "OpenAI").replace("anthropic", "Anthropic").replace("opendesign","OpenDesign"))
        else:
            error = status.get("error") or backend.get("error") or "motor indisponível"
            self.footer_label.configure(text=f"{platform_name} · {error}", fg=CORAL)
            self.provider_label.configure(text="")

    # -------------------------------------------------------------- events
    def _on_entry_key(self, event: Any) -> None:
        # Grow the composer slightly for multi-line messages.
        try:
            lines = int(self.entry.index("end-1c").split(".")[0])
            self.entry.configure(height=max(3, min(lines, 6)))
            self.root.after_idle(self._resize)
        except Exception:
            pass

    def _on_return(self, event: Any) -> str | None:
        if event.state & 0x0001:  # Shift held: allow a new line
            return None
        self.send()
        return "break"

    def send(self) -> None:
        if self.busy:
            return
        text = self.entry.get("1.0", "end").strip()
        if not text:
            self.card_title.configure(text="Escreva o que você quer fazer", fg=AMBER)
            self.card_detail.configure(text="Exemplo: abra a calculadora e digite 2 + 2.")
            return
        self.entry.delete("1.0", "end")
        self.entry.configure(height=3)
        self._append("Você", text, "user_name", "user")
        self.busy = True
        self.confirming = False
        self.confirm_row.pack_forget()
        self._last_event_count = 0
        self.send_button.configure(state="disabled")
        self.stop_button.configure(state="normal", fg=CORAL)
        self.card_title.configure(text="Trabalhando…", fg=AMBER)
        self.card_detail.configure(text="Bro está olhando a tela e planejando o próximo passo.")
        self._set_status_text("Trabalhando…", AMBER)
        self.task_id = None
        self._aim_order = False
        if self.mode == "live":
            from .fastpath import is_explicit_repeat
            aim = (sys.platform == "win32" and os.getenv("BRO_WINDOWS_AIM") == "1"
                   and not self.engine.manager.fake and is_explicit_repeat(text))
            self._aim_order = aim
            if aim:
                from .aim_windows import focus_aim
                focus_aim(self.root)
            self._hide_for_task()
            self.root.after(120, lambda: self._submit_order(text, aim, 15))
        else:
            self._submit_order(text, False, 0)

    def _submit_order(self, text, aim, retries):
        if not self.busy:
            return
        if aim:
            from .aim_windows import foreground
            if not foreground():
                if retries:
                    self.root.after(60, lambda: self._submit_order(text, True, retries-1))
                else:
                    self._finish_error("Deixe o Aim Trainer aberto na aba ativa do navegador, sem minimizar o navegador.")
                    self.entry.insert("1.0", text)
                return
        if self.mode == "live" and self.root.state() != "iconic":
            self._finish_error("A janela do Bro não foi minimizada. Tente novamente.")
            return
        try:
            context = self.memory.begin(text,self.mode)
            snapshot = self.engine.submit(text, self.mode, "" if aim else context)
            self.task_id = snapshot.get("id")
        except Exception as exc:
            self.memory.finish("error",str(exc))
            self.busy = False
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled", fg=MUTED)
            self._append("Bro", str(exc), "bro_name", "error")
            self.card_title.configure(text="Não deu para começar", fg=CORAL)
            self.card_detail.configure(text=str(exc))
            self.restore()

    def _hide_for_task(self) -> None:
        if self.busy and self.mode == "live" and not self.confirming:
            try:
                self.root.iconify()
            except Exception:
                pass

    def restore(self) -> None:
        try:
            self.spiral.pulse()
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _set_status_text(self, text: str, color: str = MUTED) -> None:
        self.status_label.configure(text="●  "+text, fg=color)
        self.root.after_idle(self._resize)

    def _poll(self) -> None:
        if self.task_id and self.busy:
            try:
                snap = self.engine.task(self.task_id)
            except Exception as exc:
                self._finish_error(str(exc))
                snap = None
            if snap is not None:
                self._handle_snapshot(snap)
        if not self.smoke and self.root.winfo_exists():
            self.root.after(140, self._poll)

    def _handle_snapshot(self, snap: dict[str, Any]) -> None:
        status = str(snap.get("status") or "")
        events = snap.get("events") or []
        if len(events) > self._last_event_count:
            self.spiral.pulse()
            fresh = events[self._last_event_count:]
            for event in fresh:
                kind = str(event.get("type") or "")
                detail = str(event.get("detail") or event.get("message") or "")
                if kind == "action":
                    self.card_detail.configure(text=detail)
                elif kind == "plan":
                    self.card_detail.configure(text=detail)
                elif kind == "verification":
                    self.card_detail.configure(text=detail)
            self._last_event_count = len(events)
            if self.memory.data.get("state") in ("running","waiting_confirmation"):
                records = [e for e in events if e.get("type") in ("action","plan","verification","confirmation")]
                if records:
                    self.memory.progress(status, sum(e.get("type")=="action" for e in records),
                                         records[-1].get("detail") or records[-1].get("message") or "",
                                         [e.get("detail","") for e in fresh if e.get("type")=="action"])
        self.active_status = status
        if status == "waiting_confirmation" and not self.confirming:
            self.confirming = True
            self.card_title.configure(text="Posso fazer isso?", fg=AMBER)
            self.card_detail.configure(text=str(snap.get("pending_reason") or "Essa ação precisa do seu ok."))
            self.confirm_row.pack(anchor="w", pady=(9, 0))
            self._set_status_text("Esperando seu ok", AMBER)
            self.restore()
        elif status in TERMINAL:
            self._finish_from(snap)
        elif status == "running":
            self._set_status_text("Trabalhando…", AMBER)

    def _finish_from(self, snap: dict[str, Any]) -> None:
        self.busy = False
        self.confirming = False
        self.confirm_row.pack_forget()
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled", fg=MUTED)
        status = str(snap.get("status") or "")
        say = str(snap.get("say") or "").strip()
        error = str(snap.get("error") or "").strip()
        self.memory.finish(status,error or say or str(snap.get("pending_reason") or status))
        if self.memory.warning:
            self._append("Bro",self.memory.warning,"bro_name","error")
        confidence = snap.get("confidence")
        if getattr(self, "_aim_order", False) and status == "max_steps":
            self._set_status_text("Parado", MUTED)
            self.card_title.configure(text="Limite de cliques atingido",fg=TEXT)
            self.card_detail.configure(text="Confira o placar no navegador.")
            self.root.geometry("+16+48")
        elif status == "done":
            self._set_status_text("Pronto", GREEN)
            self.card_title.configure(text="Concluído", fg=GREEN)
            answer = say or "Pronto, já está feito."
            if confidence is not None and isinstance(confidence, (int, float)) and "confiança" not in answer:
                answer = f"{answer} ({round(float(confidence) * 100)}% de confiança)"
            self._append("Bro", answer, "bro_name", "bro")
            self.card_detail.configure(text="Simulação sem ações reais." if self.mode=="dry_run" else "Ordem executada.")
        elif status == "needs_user":
            self._set_status_text("Preciso de você", AMBER)
            self.card_title.configure(text="Preciso de uma informação", fg=AMBER)
            self.card_detail.configure(text="Confira a mensagem abaixo.")
            if say:
                self._append("Bro", say, "bro_name", "bro")
        else:
            title = friendly_status(status, str(snap.get("mode") or self.mode))
            self._set_status_text(title, CORAL if status == "error" else AMBER)
            self.card_title.configure(text=title, fg=CORAL if status == "error" else AMBER)
            message = error or snap.get("pending_reason") or say or "A tarefa não foi concluída."
            self.card_detail.configure(text="Confira a mensagem abaixo.")
            self._append("Bro", message, "bro_name", "error" if status == "error" else "meta")
        self.restore()

    def _finish_error(self, message: str) -> None:
        if self.task_id:
            self.memory.finish("error",message)
        self.busy = False
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled", fg=MUTED)
        self._set_status_text("Deu erro", CORAL)
        self.card_title.configure(text="Deu erro", fg=CORAL)
        self.card_detail.configure(text=message)
        self._append("Bro", message, "bro_name", "error")
        self.restore()

    def confirm_yes_action(self) -> None:
        self._answer_confirmation(True)

    def confirm_no_action(self) -> None:
        self._answer_confirmation(False)

    def _answer_confirmation(self, approve: bool) -> None:
        if not self.task_id or not self.confirming:
            return
        try:
            self.engine.confirm(self.task_id, approve)
        except Exception as exc:
            self._finish_error(str(exc))
            return
        self.confirming = False
        self.confirm_row.pack_forget()
        self.card_title.configure(text="Pode fazer" if approve else "Cancelado", fg=AMBER if approve else MUTED)
        self.card_detail.configure(text="Executando a ação aprovada…" if approve else "Tudo bem, não vou fazer isso.")
        if approve and self.mode == "live":
            self.root.after(60, self._hide_for_task)
        elif not approve:
            self._set_status_text("Cancelando…", MUTED)

    def stop(self) -> None:
        if self.busy and not self.task_id:
            self._finish_error("Envio cancelado.")
            return
        if not self.task_id or not self.busy:
            return
        try:
            self.engine.stop(self.task_id)
        except Exception as exc:
            self._finish_error(str(exc))

    def new_conversation(self) -> None:
        if self.busy:
            return
        try:
            self.memory.clear()
        except OSError:
            self.card_detail.configure(text="Falha ao limpar memória local.",fg=CORAL)
            return
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self._welcome()
        self.card_title.configure(text="Pronto" if self.mode == "live" else "Modo simular", fg=TEXT)
        self._paint_mode()

    def _smoke_done(self) -> None:
        try:
            print("desktop smoke ok")
        except Exception:
            pass
        self.close()

    def close(self) -> None:
        if not self.busy and not self.smoke:
            self.spiral.collapse(self._destroy)
        else:
            self._destroy()

    def _destroy(self):
        try:
            if self.task_id and self.busy:
                self.engine.stop(self.task_id)
        except Exception:
            pass
        try:
            self.engine.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()


def _report_startup_error(prefix: str, exc: BaseException, smoke: bool) -> None:
    message = f"{prefix}: {exc}"
    try:
        print(message, file=sys.stderr)
    except Exception:
        pass
    log_path = os.environ.get("BRO_SMOKE_LOG", "").strip()
    if log_path and smoke:
        try:
            import traceback

            with open(log_path, "a", encoding="utf-8") as log:
                log.write(message + "\n")
                log.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bro-desktop", description="Janela do Bro para Linux e Windows (texto).")
    parser.add_argument("--fake", action="store_true", help="modo demonstração offline, sem tela real nem chave")
    parser.add_argument("--smoke", action="store_true", help="abre a janela, confere que ela carrega e fecha")
    parser.add_argument("--provider", help="openrouter, openai, opendesign ou anthropic")
    parser.add_argument("--mode", choices=["live", "dry_run"], default="live")
    args = parser.parse_args(argv)

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    load_keys()
    settings = Settings.from_env(provider=args.provider)
    fake = bool(args.fake or args.smoke)
    try:
        engine = EmbeddedEngine(settings, fake=fake)
    except Exception as exc:
        _report_startup_error("Não consegui iniciar o motor do Bro", exc, bool(args.smoke))
        return 1
    try:
        app = BroDesktop(engine, settings, mode=args.mode, smoke=bool(args.smoke))
        app.run()
    except Exception as exc:
        _report_startup_error("Não consegui abrir a janela do Bro", exc, bool(args.smoke))
        try:
            engine.close()
        except Exception:
            pass
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
