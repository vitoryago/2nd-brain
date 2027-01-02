"""Instant commands that never call a model.

Most everyday requests ("scroll down", "new tab", "type: hello") should not wait
for a vision model. This module recognizes a small, predictable grammar in
Portuguese and English and returns the same Plan shape the planner uses.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from .models import Plan

MODIFIERS: dict[str, str] = {
    "cmd": "cmd", "command": "cmd", "comando": "cmd", "⌘": "cmd",
    "shift": "shift", "⇧": "shift",
    "alt": "alt", "option": "alt", "opt": "alt", "⌥": "alt",
    "ctrl": "ctrl", "control": "ctrl", "controle": "ctrl", "⌃": "ctrl",
    "fn": "fn",
}

KEYS: dict[str, str] = {
    "return": "return", "enter": "return",
    "esc": "escape", "escape": "escape",
    "tab": "tab", "space": "space", "espaco": "space",
    "delete": "delete", "backspace": "delete", "apagar": "delete",
    "forwarddelete": "forwarddelete", "del": "forwarddelete",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "pageup": "pageup", "pagedown": "pagedown", "home": "home", "end": "end",
    "plus": "=", "mais": "=", "minus": "-", "menos": "-",
    ",": ",", ".": ".", "/": "/", ";": ";", "'": "'", "[": "[", "]": "]",
    "\\": "\\", "-": "-", "=": "=", "`": "`",
}
for _letter in "abcdefghijklmnopqrstuvwxyz":
    KEYS[_letter] = _letter
for _digit in "0123456789":
    KEYS[_digit] = _digit
for _n in range(1, 13):
    KEYS[f"f{_n}"] = f"f{_n}"

# Friendly phrases that map straight to a key chord. Keys are folded text.
NAMED_COMMANDS: dict[str, list[str]] = {
    "enter": ["return"], "return": ["return"],
    "esc": ["escape"], "escape": ["escape"], "tab": ["tab"], "space": ["space"],
    "apagar": ["delete"], "backspace": ["delete"], "delete": ["delete"],
    "nova aba": ["cmd", "t"], "new tab": ["cmd", "t"],
    "fechar aba": ["cmd", "w"], "close tab": ["cmd", "w"],
    "reabrir aba": ["cmd", "shift", "t"], "reopen tab": ["cmd", "shift", "t"],
    "proxima aba": ["ctrl", "tab"], "next tab": ["ctrl", "tab"],
    "aba anterior": ["ctrl", "shift", "tab"], "previous tab": ["ctrl", "shift", "tab"],
    "recarregar": ["cmd", "r"], "recarregar pagina": ["cmd", "r"],
    "atualizar pagina": ["cmd", "r"], "reload": ["cmd", "r"], "refresh": ["cmd", "r"],
    "nova janela": ["cmd", "n"], "new window": ["cmd", "n"],
    "janela privada": ["cmd", "shift", "n"], "private window": ["cmd", "shift", "n"],
    "tela cheia": ["ctrl", "cmd", "f"], "fullscreen": ["ctrl", "cmd", "f"],
    "copiar": ["cmd", "c"], "copy": ["cmd", "c"],
    "colar": ["cmd", "v"], "paste": ["cmd", "v"],
    "cortar": ["cmd", "x"], "cut": ["cmd", "x"],
    "desfazer": ["cmd", "z"], "undo": ["cmd", "z"],
    "refazer": ["cmd", "shift", "z"], "redo": ["cmd", "shift", "z"],
    "selecionar tudo": ["cmd", "a"], "select all": ["cmd", "a"],
    "localizar": ["cmd", "f"], "buscar na pagina": ["cmd", "f"], "find": ["cmd", "f"],
    "salvar": ["cmd", "s"], "save": ["cmd", "s"],
    "salvar como": ["cmd", "shift", "s"], "save as": ["cmd", "shift", "s"],
    "imprimir": ["cmd", "p"], "print": ["cmd", "p"],
    "minimizar": ["cmd", "m"], "minimize": ["cmd", "m"],
    "ocultar app": ["cmd", "h"], "hide app": ["cmd", "h"],
    "sair do app": ["cmd", "q"], "quit app": ["cmd", "q"],
    "aumentar zoom": ["cmd", "="], "zoom in": ["cmd", "="],
    "diminuir zoom": ["cmd", "-"], "zoom out": ["cmd", "-"],
    "zoom normal": ["cmd", "0"], "reset zoom": ["cmd", "0"],
    "voltar": ["cmd", "["], "back": ["cmd", "["],
    "avancar": ["cmd", "]"], "forward": ["cmd", "]"],
    "topo": ["cmd", "up"], "ir para o topo": ["cmd", "up"], "scroll to top": ["cmd", "up"],
    "inicio da pagina": ["cmd", "up"], "topo da pagina": ["cmd", "up"],
    "fim": ["cmd", "down"], "ir para o fim": ["cmd", "down"], "scroll to bottom": ["cmd", "down"],
    "fim da pagina": ["cmd", "down"], "go to bottom": ["cmd", "down"],
    "proxima pagina": ["pagedown"], "page down": ["pagedown"],
    "pagina anterior": ["pageup"], "page up": ["pageup"],
    "seta para cima": ["up"], "seta para baixo": ["down"],
    "seta para esquerda": ["left"], "seta para direita": ["right"],
    "arrow up": ["up"], "arrow down": ["down"],
    "arrow left": ["left"], "arrow right": ["right"],
}

# Folded app name -> real macOS application name. "open -a" also accepts other names.
APP_ALIASES: dict[str, str] = {
    "safari": "Safari",
    "chrome": "Google Chrome", "google chrome": "Google Chrome",
    "firefox": "Firefox",
    "notas": "Notes", "notes": "Notes",
    "textedit": "TextEdit", "editor de texto": "TextEdit",
    "calculadora": "Calculator", "calculator": "Calculator",
    "terminal": "Terminal", "finder": "Finder",
    "mail": "Mail", "email": "Mail", "correio": "Mail",
    "mensagens": "Messages", "messages": "Messages",
    "whatsapp": "WhatsApp", "telegram": "Telegram", "slack": "Slack",
    "spotify": "Spotify", "musica": "Music", "music": "Music",
    "calendario": "Calendar", "calendar": "Calendar",
    "lembretes": "Reminders", "reminders": "Reminders",
    "pre-visualizacao": "Preview", "preview": "Preview", "previsualizacao": "Preview",
    "visual studio code": "Visual Studio Code", "vscode": "Visual Studio Code", "vs code": "Visual Studio Code",
    "cursor": "Cursor", "chatgpt": "ChatGPT", "chat gpt": "ChatGPT", "codex": "Codex",
    "ajustes do sistema": "System Settings", "configuracoes": "System Settings",
    "system settings": "System Settings",
    "monitor de atividade": "Activity Monitor", "activity monitor": "Activity Monitor",
    "app store": "App Store", "zoom": "zoom.us",
}

STOP_WORDS = {
    "uma", "um", "essa", "esse", "esta", "este", "aquela", "aquele", "isso", "isto",
    "nova", "novo", "minha", "meu", "tua", "teu", "sua", "seu",
    "arquivo", "pasta", "documento", "planilha", "email", "mensagem", "site", "pagina",
    "aba", "janela", "tela", "tudo", "nada", "aqui", "ali", "ele", "ela",
}

_TYPE_RE = re.compile(r"^(digite|digitar|escreva|escrever|type)\b\s*:?\s*(.*)$", re.IGNORECASE | re.DOTALL)
_PRESS_RE = re.compile(r"^(?:pressione|pressionar|aperte|apertar|tecle|teclar|press|hit|pressiona)\s+(.+)$")
_OPEN_RE = re.compile(r"^(?:abra|abre|abrir|open|inicie|iniciar|lance|lancar|comece|comecar)\s+(.+)$")
_OPEN_VERB_RE = re.compile(r"^(?:abra|abre|abrir|open|visite|visitar|acesse|acessar|go to|ir para)\s+(.+)$")
_DOMAIN_RE = re.compile(r"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?::\d+)?(?:/\S*)?$")

MULTIPLIERS = {
    "": 6, "um pouco": 2, "pouco": 2, "a little": 2, "um tico": 2, "devagar": 3,
    "uma pagina": 8, "a page": 8, "one page": 8, "pagina inteira": 8,
    "duas paginas": 14, "two pages": 14, "mais": 6,
}
DOWN_PHRASES = sorted([
    "scroll down", "scroll para baixo", "rolar para baixo", "rola para baixo",
    "role para baixo", "rolar pra baixo", "rola pra baixo", "role pra baixo",
    "descer a pagina", "desca a pagina", "desce a pagina", "desca", "desce",
    "descer", "baixar", "deslizar para baixo", "deslize para baixo", "desliza para baixo",
    "role a pagina para baixo", "rola a pagina para baixo", "rolar a pagina para baixo",
    "role a pagina pra baixo", "rola a pagina pra baixo", "rolar a pagina pra baixo",
    "role a tela para baixo", "rola a tela para baixo", "rolar a tela para baixo",
    "desce a tela", "desca a tela", "descer a tela",
], key=len, reverse=True)
UP_PHRASES = sorted([
    "scroll up", "scroll para cima", "rolar para cima", "rola para cima",
    "role para cima", "rolar pra cima", "rola pra cima", "role pra cima",
    "subir a pagina", "suba a pagina", "sobe a pagina", "suba", "sobe", "subir",
    "deslizar para cima", "deslize para cima", "desliza para cima",
    "role a pagina para cima", "rola a pagina para cima", "rolar a pagina para cima",
    "role a pagina pra cima", "rola a pagina pra cima", "rolar a pagina pra cima",
    "role a tela para cima", "rola a tela para cima", "rolar a tela para cima",
    "sobe a tela", "suba a tela", "subir a tela",
], key=len, reverse=True)


def fold(text: str) -> str:
    """Lowercase and remove accents so Portuguese and English match the same way."""

    decomposed = unicodedata.normalize("NFKD", text.strip())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def _clean_phrase(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().strip(".!? ")).strip()


def _parse_shortcut(phrase: str) -> list[str] | None:
    phrase = fold(phrase).strip().strip("\"'")
    phrase = phrase.removeprefix("a tecla ").removeprefix("tecla ").removeprefix("the key ")
    phrase = phrase.replace("⌘", "cmd+").replace("⇧", "shift+").replace("⌥", "alt+").replace("⌃", "ctrl+")
    tokens = [t for t in re.split(r"\s*\+\s*|\s+", phrase) if t]
    if not tokens:
        return None
    mods: list[str] = []
    key: str | None = None
    for token in tokens:
        if token in MODIFIERS:
            if key is not None:
                return None
            mapped = MODIFIERS[token]
            if mapped not in mods:
                mods.append(mapped)
        else:
            if key is not None or token not in KEYS:
                return None
            key = KEYS[token]
    if key is None:
        return None
    return mods + [key]


def _scroll_action(direction: str, tail: str) -> Plan | None:
    tail = _clean_phrase(tail)
    if tail not in MULTIPLIERS:
        # "3", "3 vezes", "3 notches", "2 paginas"
        match = re.fullmatch(r"(\d{1,2})(?:\s*(?:vezes|notches?|linhas?|lines?|paginas?|pages?))?", tail)
        if not match:
            return None
        amount = int(match.group(1))
        if amount < 1 or amount > 10:
            return None
        notches = 6 * amount
        if "pagin" in tail or "page" in tail:
            notches = 8 * amount
    else:
        notches = MULTIPLIERS[tail]
    return Plan(
        actions=[{"type": "scroll", "dx": 0, "dy": notches if direction == "down" else -notches}],
        done=True,
        source="fast",
    )


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'“”‘’":
        return value[1:-1]
    return value


def match_fast(task: str) -> Plan | None:
    """Return a Plan when the whole request is a known instant command."""

    original = task.strip()
    if not original or len(original) > 600:
        return None
    folded_full = _clean_phrase(fold(original))

    # 1. Literal typing: "digite: bom dia" / "type hello" / "digite \"olá\""
    match = _TYPE_RE.match(original.strip())
    if match:
        value = _strip_quotes(match.group(2))
        if not value:
            return None
        # If it chains another action ("digite oi e aperte enter"), let the model plan it.
        folded_value = fold(match.group(2))
        if re.search(r"\s+e\s+(?:aperte|pressione|tecle|clique|enter|encoste|salve)\b|\s+and\s+(?:press|click|hit|type)\b", folded_value):
            return None
        return Plan(actions=[{"type": "type", "text": value}], done=True, source="fast")

    # 2. Explicit key presses: "pressione cmd+l", "press cmd+shift+t"
    match = _PRESS_RE.match(folded_full)
    if match:
        keys = _parse_shortcut(match.group(1))
        if keys:
            return Plan(actions=[{"type": "press", "keys": keys}], done=True, source="fast")

    # 3. Named everyday commands.
    if folded_full in NAMED_COMMANDS:
        return Plan(actions=[{"type": "press", "keys": NAMED_COMMANDS[folded_full]}], done=True, source="fast")

    # 4. Scrolling with optional amount.
    for phrase in DOWN_PHRASES:
        if folded_full == phrase:
            return _scroll_action("down", "")
        if folded_full.startswith(phrase + " "):
            plan = _scroll_action("down", folded_full[len(phrase):])
            if plan:
                return plan
    for phrase in UP_PHRASES:
        if folded_full == phrase:
            return _scroll_action("up", "")
        if folded_full.startswith(phrase + " "):
            plan = _scroll_action("up", folded_full[len(phrase):])
            if plan:
                return plan

    # 5. Open a web address. Only http(s) is allowed; never file:// or javascript:.
    match = _OPEN_VERB_RE.match(folded_full)
    if match:
        target = match.group(1)
        target = re.sub(r"^(?:o\s+|a\s+|the\s+)?(?:site\s+|pagina\s+|url\s+)", "", target).strip()
        target = _clean_phrase(target)
        if target and " " not in target and (_DOMAIN_RE.fullmatch(target) or target.startswith(("http://", "https://"))):
            if target.startswith("http://"):
                return None
            url = target if target.startswith("https://") else "https://" + target
            if "://" not in url or url.lower().startswith(("http://", "https://")):
                return Plan(actions=[{"type": "open", "target": url}], done=True, source="fast")

    # 6. Open an application. Natural voice phrasing counts: "abre pra mim o chatGPT, o aplicativo",
    #    "abre o chatgpt no meu computador", "abrir o aplicativo Slack".
    polite = r"^(abra|abre|abrir|open|inicie|iniciar|lance|lancar|comece|comecar)\s+(?:para mim|pra mim|para eu)\s+"
    place = r",?\s+(?:aqui\s+)?(?:no|do)\s+meu\s+(?:computador|mac|pc|notebook)\s*$"
    # Trailing courtesy words are common in speech: "abre o chat gpt pra mim, por favor".
    courtesy = r",?\s+(?:(?:pra|para)\s+mim|por\s+favor|pfv|por\s+gentileza|a[ií]|hein|ok)\s*$"
    marker = r",?\s+(?:o\s+|a\s+|the\s+)?(?:aplicativo|app|programa)(?:\s+de\s+verdade)?\s*$"
    openable = re.sub(place, "", re.sub(polite, r"\1 ", folded_full, flags=re.IGNORECASE)).strip(" ,")
    previous = None
    while previous != openable:
        previous = openable
        openable = re.sub(courtesy, "", openable, flags=re.IGNORECASE).strip(" ,")
    trailing_app = bool(re.search(marker, openable, flags=re.IGNORECASE))
    if trailing_app:
        openable = re.sub(marker, "", openable, flags=re.IGNORECASE).strip(" ,")
    leading_app = openable.startswith((
        "abra o app ", "abre o app ", "abra o aplicativo ", "abre o aplicativo ",
        "abrir o app ", "abrir o aplicativo ", "abrir aplicativo ", "open app ", "open the app ",
    ))
    match = _OPEN_RE.match(openable)
    if match:
        target = match.group(1)
        target = re.sub(r"^(?:o\s+|a\s+|the\s+)?", "", target).strip()
        target = re.sub(r"^(?:aplicativo|app|programa)\s+", "", target).strip()
        target = _clean_phrase(target)
        if target in APP_ALIASES:
            return Plan(actions=[{"type": "open", "target": APP_ALIASES[target]}], done=True, source="fast")
        # "abra o app Slack" / "abre o Slack, o aplicativo": explicit markers allow unlisted names.
        words = target.split()
        if (trailing_app or leading_app) and target and 1 <= len(words) <= 4 and all(re.fullmatch(r"[a-z0-9 .+-]+", w or "") for w in words):
            if not any(word in STOP_WORDS for word in words):
                prepared = re.sub(place, "", re.sub(polite, r"\1 ", original, flags=re.IGNORECASE)).strip(" ,")
                prepared = re.sub(marker, "", prepared, flags=re.IGNORECASE).strip(" ,")
                original_match = re.match(
                    r"^(?:abra|abre|abrir|open|inicie|iniciar|lance|lancar|comece|comecar)\s+(?:o\s+|a\s+|the\s+)?(?:(?:app|aplicativo|programa)\s+)?(.+)$",
                    prepared, re.IGNORECASE,
                )
                name = _clean_phrase(original_match.group(1)) if original_match else target
                return Plan(actions=[{"type": "open", "target": name}], done=True, source="fast")

    return None


def _point(value: Any) -> str:
    try:
        return str(int(round(float(value))))
    except (TypeError, ValueError):
        return "?"


AX_ROLE_NAMES = {
    "Button": "o botão", "Link": "o link", "CheckBox": "a caixa de marcar", "RadioButton": "a opção",
    "PopUpButton": "o menu", "MenuButton": "o menu", "DisclosureTriangle": "a seta",
    "TextField": "o campo", "TextArea": "a área de texto", "SearchField": "o campo de busca",
    "SecureTextField": "o campo de senha", "ComboBox": "a lista", "Slider": "o controle deslizante",
    "Switch": "o interruptor", "ColorWell": "a cor", "Incrementor": "o seletor",
}


def describe_action(action: dict[str, Any]) -> str:
    """Human-friendly Portuguese description used in the timeline and CLI."""

    kind = action.get("type", "")
    if kind in {"ax_press", "ax_focus"}:
        label = str(action.get("label") or action.get("name") or "").strip()
        role = AX_ROLE_NAMES.get(str(action.get("role", "")), "o elemento")
        target = f"{role} “{label}”" if label else f"{role} {action.get('id', '?')}"
        verb = "Pressionar" if kind == "ax_press" else "Focar"
        return f"{verb} {target}"
    if kind == "click":
        button = {"left": "esquerdo", "right": "direito", "middle": "do meio"}.get(action.get("button", "left"), "esquerdo")
        times = int(action.get("clicks", 1) or 1)
        where = f"em ({_point(action.get('sx'))}, {_point(action.get('sy'))})" if "sx" in action else f"({_point(action.get('x'))}, {_point(action.get('y'))})"
        return f"Clicar com o botão {button} {times}x {where}"
    if kind == "move":
        where = f"para ({_point(action.get('sx'))}, {_point(action.get('sy'))})" if "sx" in action else f"para ({_point(action.get('x'))}, {_point(action.get('y'))})"
        return f"Mover o cursor {where}"
    if kind == "drag":
        if "sx" in action and "sx2" in action:
            return f"Arrastar de ({_point(action.get('sx'))}, {_point(action.get('sy'))}) até ({_point(action.get('sx2'))}, {_point(action.get('sy2'))})"
        return f"Arrastar de ({_point(action.get('x'))}, {_point(action.get('y'))}) até ({_point(action.get('x2'))}, {_point(action.get('y2'))})"
    if kind == "scroll":
        dy = int(action.get("dy", 0) or 0)
        dx = int(action.get("dx", 0) or 0)
        direction = "para baixo" if dy > 0 else "para cima" if dy < 0 else "para a direita" if dx > 0 else "para a esquerda"
        amount = abs(dy) if dy else abs(dx)
        return f"Rolar {direction} ({amount} {('notch' if amount == 1 else 'notches')})"
    if kind == "type":
        value = str(action.get("text", ""))
        short = value if len(value) <= 60 else value[:57] + "..."
        return f"Digitar: “{short}”"
    if kind == "press":
        keys = action.get("keys", [])
        if isinstance(keys, str):
            keys = [keys]
        return "Teclas: " + " + ".join(str(k) for k in keys)
    if kind == "open":
        target = str(action.get("target", ""))
        if target.startswith(("http://", "https://")):
            return f"Abrir o site {target}"
        return f"Abrir o app {target}"
    if kind == "wait":
        return f"Aguardar {int(action.get('ms', 0))} ms"
    return f"Ação: {kind}"


def plan_labels(plan: Plan) -> list[str]:
    return [describe_action(action) for action in plan.actions]


def is_explicit_repeat(task: str) -> bool:
    """Conservative grammar for a repeat-only gesture."""
    t = " ".join(fold(task).split())
    if not re.match(r"^(?:clique|acerte)\b", t):
        return False
    if not re.search(r"\balvos?\b", t) or not re.search(r"\b(?:repetidamente|continuamente|maximo|quantos|varios)\b", t):
        return False
    allowed = set("clique acerte em nos no os o alvos alvo inicial para comecar iniciar depois e entao visiveis visivel na tela enquanto eles aparecerem aparecer surgir surgirem repetidamente continuamente maximo quantos varios de que conseguir puder segundos segundo durante por apenas quando localizar se completar deixe resultado".split())
    return all(word in allowed or word.isdecimal() for word in re.findall(r"\w+",t))
