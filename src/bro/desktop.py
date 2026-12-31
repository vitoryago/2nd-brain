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

    def submit(self, task: str, mode: str) -> dict[str, Any]:
        return self._request("POST", "/api/tasks", {"task": task, "mode": mode})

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
BG = "#050A12"
CARD = "#0E1B2D"
CARD_SOFT = "#12233A"
LINE = "#1D3450"
TEXT = "#EDF6FF"
MUTED = "#90A7C4"
CYAN = "#5EE7FF"
BLUE = "#2B9DFF"
AMBER = "#FFB454"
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
    canvas.create_polygon(_rounded_polygon(0, 0, size, size, 11 * s), smooth=True, fill="#5EE7FF", outline="")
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
                self.bind("<Button-1>", self._on_click)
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
        self.root.geometry("470x740")
        self.root.minsize(380, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.font = ui_font()
        self._build()
        self._refresh_status()
        if self.smoke:
            self.root.after(700, self._smoke_done)
        else:
            self.root.after(200, self.root.focus_force)
        self.root.after(140, self._poll)

    # -------------------------------------------------------------- layout
    def _label(self, parent: Any, text: str, size: int = 12, color: str = TEXT, weight: str = "normal", **kw: Any) -> Any:
        return self.tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=color, font=(self.font, size, weight), **kw)

    def _button(self, parent: Any, text: str, command: Any, bg: str, fg: str = "#04101E", size: int = 12, **kw: Any) -> Any:
        return self.FlatButton(parent, text, command, bg, fg, (self.font, size, "bold"), **kw)

    def _build(self) -> None:
        tk = self.tk
        outer = tk.Frame(self.root, bg=BG, padx=20, pady=16)
        outer.pack(fill="both", expand=True)

        # Header: logo + name + status
        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        self.logo = tk.Canvas(header, width=40, height=40, bg=BG, highlightthickness=0)
        self.logo.pack(side="left")
        draw_logo(self.logo, 40)
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", padx=(10, 0))
        self._label(title_box, "Bro", 21, TEXT, "bold").pack(anchor="w")
        self.status_label = self._label(title_box, "Pronto", 10, MUTED)
        self.status_label.pack(anchor="w")
        self.new_button = self._button(header, "Nova conversa", self.new_conversation, CARD_SOFT, MUTED, 10, padx=12, pady=6)
        self.new_button.pack(side="right", pady=(4, 0))

        # Mode segment + provider pill
        bar = tk.Frame(outer, bg=BG)
        bar.pack(fill="x", pady=(16, 10))
        self.mode_frame = tk.Frame(bar, bg=CARD_SOFT, padx=3, pady=3)
        self.mode_frame.pack(side="left")
        self.act_button = self._button(self.mode_frame, "Agir", lambda: self._set_mode("live"), AMBER, "#1B1300", 11, padx=16, pady=5)
        self.act_button.pack(side="left", padx=(0, 2))
        self.sim_button = self._button(self.mode_frame, "Simular", lambda: self._set_mode("dry_run"), CARD_SOFT, MUTED, 11, padx=16, pady=5)
        self.sim_button.pack(side="left")
        self.provider_label = self._label(bar, "", 10, MUTED, anchor="e")
        self.provider_label.pack(side="right")

        # Conversation
        chat_wrap = tk.Frame(outer, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        chat_wrap.pack(fill="both", expand=True)
        self.chat = tk.Text(
            chat_wrap, bg=CARD, fg=TEXT, insertbackground=TEXT, wrap="word", relief="flat", bd=0,
            font=(self.font, 12), padx=14, pady=12, height=14, spacing1=4, spacing3=6,
            highlightthickness=0, state="disabled", cursor="arrow",
        )
        self.chat.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(chat_wrap, orient="vertical", command=self.chat.yview)
        scroll.pack(side="right", fill="y")
        self.chat.configure(yscrollcommand=scroll.set)
        self.chat.tag_configure("user_name", foreground=CYAN, font=(self.font, 10, "bold"))
        self.chat.tag_configure("user", foreground=TEXT, font=(self.font, 12))
        self.chat.tag_configure("bro_name", foreground=AMBER, font=(self.font, 10, "bold"))
        self.chat.tag_configure("bro", foreground=TEXT, font=(self.font, 12))
        self.chat.tag_configure("meta", foreground=MUTED, font=(self.font, 10))
        self.chat.tag_configure("error", foreground=CORAL, font=(self.font, 11))
        self._welcome()

        # Progress / confirmation card
        self.action_card = tk.Frame(outer, bg=CARD, highlightbackground=LINE, highlightthickness=1, padx=14, pady=11)
        self.action_card.pack(fill="x", pady=(10, 0))
        self.card_title = self._label(self.action_card, "Pronto", 11, TEXT, "bold", bg=CARD)
        self.card_title.pack(anchor="w")
        self.card_detail = self._label(self.action_card, "Digite o que você quer fazer no computador.", 10, MUTED, bg=CARD, wraplength=410, justify="left")
        self.card_detail.pack(anchor="w", pady=(3, 0))
        self.confirm_row = tk.Frame(self.action_card, bg=CARD)
        self.confirm_yes = self._button(self.confirm_row, "Pode fazer", self.confirm_yes_action, AMBER, "#1B1300", 11, padx=14, pady=6)
        self.confirm_yes.pack(side="left")
        self.confirm_no = self._button(self.confirm_row, "Cancelar", self.confirm_no_action, CARD_SOFT, TEXT, 11, padx=14, pady=6)
        self.confirm_no.pack(side="left", padx=(8, 0))

        # Composer
        composer = tk.Frame(outer, bg=BG)
        composer.pack(fill="x", pady=(10, 0))
        composer.columnconfigure(0, weight=1)
        self.entry_wrap = tk.Frame(composer, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        self.entry_wrap.grid(row=0, column=0, sticky="nsew")
        self.entry = tk.Text(
            self.entry_wrap, height=2, bg=CARD, fg=TEXT, insertbackground=CYAN, relief="flat", bd=0,
            font=(self.font, 12), padx=12, pady=9, wrap="word", highlightthickness=0,
        )
        self.entry.pack(fill="x")
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<Shift-Return>", lambda _e: None)
        self.entry.bind("<KeyRelease>", self._on_entry_key)
        self.entry.insert("1.0", "")
        self.send_button = self._button(composer, "Agir", self.send, CYAN, "#04101E", 12, padx=16, pady=14)
        self.send_button.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        self.stop_button = self._button(composer, "Parar", self.stop, CARD_SOFT, CORAL, 11, state="disabled", padx=12, pady=14)
        self.stop_button.grid(row=0, column=2, sticky="ns", padx=(6, 0))

        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(8, 0))
        self.footer_label = self._label(footer, "", 9, MUTED, anchor="w")
        self.footer_label.pack(side="left", fill="x", expand=True)
        self._label(footer, "Enter envia", 9, MUTED).pack(side="right")
        self._paint_mode()

    def _welcome(self) -> None:
        self._append("Bro", "Diga o que você quer fazer no computador. Eu olho a tela, clico e digito por você.", "bro_name", "bro")
        self._append("", "Ações de risco, como pagar ou apagar algo, sempre pedem o seu ok antes.", "meta")

    def _paint_mode(self) -> None:
        if self.mode == "live":
            self.act_button.configure(bg=AMBER, fg="#1B1300")
            self.sim_button.configure(bg=CARD_SOFT, fg=MUTED)
            self.send_button.configure(text="Agir")
            self.card_title.configure(text="Pronto")
            self.card_detail.configure(text="Digite o que você quer fazer no computador.")
            self.card_title.configure(fg=TEXT)
        else:
            self.act_button.configure(bg=CARD_SOFT, fg=MUTED)
            self.sim_button.configure(bg=CYAN, fg="#04101E")
            self.send_button.configure(text="Simular")
            self.card_title.configure(text="Modo simular")
            self.card_detail.configure(text="Mostra o plano sem clicar nem digitar de verdade.")
            self.card_title.configure(fg=TEXT)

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
        self.chat.see("end")

    def _refresh_status(self) -> None:
        status = self._status or {}
        platform_name = {"darwin": "macOS", "linux": "Linux", "win32": "Windows"}.get(sys.platform, sys.platform)
        backend = status.get("backend") or {}
        if status.get("ok"):
            self.footer_label.configure(
                text=f"{platform_name} · {status.get('provider', 'openrouter')} · {status.get('model', '')}",
                fg=MUTED,
            )
            self.provider_label.configure(text=str(status.get("provider") or "").replace("openrouter", "OpenRouter").replace("openai", "OpenAI").replace("anthropic", "Anthropic").capitalize())
        else:
            error = status.get("error") or backend.get("error") or "motor indisponível"
            self.footer_label.configure(text=f"{platform_name} · {error}", fg=CORAL)
            self.provider_label.configure(text="")

    # -------------------------------------------------------------- events
    def _on_entry_key(self, event: Any) -> None:
        # Grow the composer slightly for multi-line messages.
        try:
            lines = int(self.entry.index("end-1c").split(".")[0])
            self.entry.configure(height=max(2, min(lines, 6)))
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
        self.entry.configure(height=2)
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
        if self.mode == "live":
            # Get out of the way so the person's app receives the clicks and keys.
            self.root.after(80, self._hide_for_task)
        try:
            snapshot = self.engine.submit(text, self.mode)
            self.task_id = snapshot.get("id")
        except Exception as exc:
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
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _set_status_text(self, text: str, color: str = MUTED) -> None:
        self.status_label.configure(text=text, fg=color)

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
            for event in events[self._last_event_count:]:
                kind = str(event.get("type") or "")
                detail = str(event.get("detail") or event.get("message") or "")
                if kind == "action":
                    self.card_detail.configure(text=detail)
                elif kind == "plan":
                    self.card_detail.configure(text=detail)
                elif kind == "verification":
                    self.card_detail.configure(text=detail)
            self._last_event_count = len(events)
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
        confidence = snap.get("confidence")
        if status == "done":
            self._set_status_text("Pronto", GREEN)
            self.card_title.configure(text="Concluído", fg=GREEN)
            answer = say or "Pronto, já está feito."
            if confidence is not None and isinstance(confidence, (int, float)) and "confiança" not in answer:
                answer = f"{answer} ({round(float(confidence) * 100)}% de confiança)"
            self._append("Bro", answer, "bro_name", "bro")
            self.card_detail.configure(text=say or "Tarefa concluída.")
        elif status == "needs_user":
            self._set_status_text("Preciso de você", AMBER)
            self.card_title.configure(text="Preciso de uma informação", fg=AMBER)
            self.card_detail.configure(text=say or "Pode responder na conversa?")
            if say:
                self._append("Bro", say, "bro_name", "bro")
        else:
            title = friendly_status(status, str(snap.get("mode") or self.mode))
            self._set_status_text(title, CORAL if status == "error" else AMBER)
            self.card_title.configure(text=title, fg=CORAL if status == "error" else AMBER)
            message = error or snap.get("pending_reason") or say or "A tarefa não foi concluída."
            self.card_detail.configure(text=message)
            self._append("Bro", message, "bro_name", "error" if status == "error" else "meta")
        self.restore()

    def _finish_error(self, message: str) -> None:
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
            self.root.after(80, self._hide_for_task)
        elif not approve:
            self._set_status_text("Cancelando…", MUTED)

    def stop(self) -> None:
        if not self.task_id or not self.busy:
            return
        try:
            self.engine.stop(self.task_id)
        except Exception as exc:
            self._finish_error(str(exc))

    def new_conversation(self) -> None:
        if self.busy:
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bro-desktop", description="Janela do Bro para Linux e Windows (texto).")
    parser.add_argument("--fake", action="store_true", help="modo demonstração offline, sem tela real nem chave")
    parser.add_argument("--smoke", action="store_true", help="abre a janela, confere que ela carrega e fecha")
    parser.add_argument("--provider", help="openrouter, openai ou anthropic")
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
        try:
            print(f"Não consegui iniciar o motor do Bro: {exc}", file=sys.stderr)
        except Exception:
            pass
        return 1
    try:
        app = BroDesktop(engine, settings, mode=args.mode, smoke=bool(args.smoke))
        app.run()
    except Exception as exc:
        try:
            print(f"Não consegui abrir a janela do Bro: {exc}", file=sys.stderr)
        except Exception:
            pass
        try:
            engine.close()
        except Exception:
            pass
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
