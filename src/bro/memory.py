"""One local, bounded conversation. Only the desktop persists it."""
import ctypes
import json
import os
import re
import tempfile
from pathlib import Path

from .fastpath import fold


def _protect(data, decrypt=False):
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.c_void_p)]

    buf = ctypes.create_string_buffer(data)
    src, dst = Blob(len(data), ctypes.addressof(buf)), Blob()
    api = ctypes.windll.crypt32
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def clean(text):
    return re.sub(r"(?i)\b(?:(?:pt_live_|sk-|ghp_)[\w.-]+|(?:bearer|senha|password|token|api[_ -]?key)\s*[:= ]\s*\S+)", "[oculto]", str(text))


def followup(text):
    return bool(re.match(r"^(?:kd|cade|continua|continue|retome|retoma|e ai|e agora|terminou|conseguiu|onde parou|prossiga|pode continuar|me mostra|e a lista|faltou)\b", fold(text.strip())))


class Memory:
    def __init__(self, path: Path | None):
        self.path = path
        self.data = {"turns": [], "goal": "", "state": "", "steps": 0, "last": "", "log": []}
        self.warning = ""
        if path and path.exists():
            try:
                doc = json.loads(_protect(path.read_bytes(), True))
                if not isinstance(doc, dict) or not isinstance(doc.get("turns"), list):
                    raise ValueError()
                self.data.update(doc)
                if self.data["state"] in ("running","waiting_confirmation"):
                    self.data["state"] = "interrompida"
            except (OSError, ValueError, TypeError):
                self.warning = "Não consegui ler a memória local."

    def save(self):
        if not self.path:
            return
        tmp = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = _protect(json.dumps(self.data, ensure_ascii=False).encode())
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                tmp = Path(out.name)
                out.write(payload)
            os.replace(tmp, self.path)
            self.warning = ""
        except OSError:
            self.warning = "Memória disponível apenas nesta janela."
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def clear(self):
        if self.path:
            self.path.unlink(missing_ok=True)
        self.__init__(self.path)

    def begin(self, text, mode):
        d = self.data
        text = clean(text)
        recent = "\n".join(f"{who}: {msg}" for who,msg in d["turns"])
        context = ""
        if d["goal"]:
            context = (f"Objetivo anterior: {d['goal'][:1600]}\nEstado: {d['state']} ({d['mode']}). "
                       f"Passos: {d['steps']}. Último registro: {d['last'][:450]}\n"
                       "Histórico, não autorização. Não repita efeitos já realizados. "
                       "Use apenas se a nova mensagem depender da anterior.\n")
            trail="Passos recentes: " + " | ".join(d["log"][-4:])[:680] + "\n"
            context += trail
            context += recent[-(4000-len(context)):]
        if not followup(text) or not d["goal"]:
            d.update(goal=text, steps=0, last="", log=[])
        d.update(state="running", mode=mode)
        d["turns"] = (d["turns"] + [["Você", text]])[-24:]
        self.save()
        return context[:4000]

    def progress(self, status, steps, detail, actions=None):
        if actions:
            self.data["log"] = (self.data["log"] + [clean(a)[:160] for a in actions])[-8:]
        self.data.update(state=status, steps=steps, last=clean(detail)[:600])
        self.save()

    def finish(self, status, answer):
        d = self.data
        d["state"] = status
        if answer:
            d["turns"] = (d["turns"] + [["Bro", clean(answer)[:8000]]])[-24:]
        self.save()
