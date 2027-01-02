"""Deterministic task graph for explicit sequential click orders (PT/EN)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_VALID_MOD = {"ctrl", "shift", "alt"}
_SEQ_WORDS = {"e", "and"}
_LINK_HINTS = {"link", "links", "aba", "abas", "tab", "tabs", "segundo", "background", "fundo"}


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    out = []
    for ch in text:
        if ch.isalnum():
            out.append(ch)
        elif out and out[-1] != " ":
            out.append(" ")
    return " ".join("".join(out).split())


def _quoted(text: str) -> list[str] | None:
    pairs = {'"': '"', '\u201c': '\u201d', "'": "'", '\u2018': '\u2019'}
    closers = {v for v in pairs.values()}
    names: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch not in pairs:
            i += 1
            continue
        if ch == "'" and i > 0 and text[i - 1].isalnum():
            # apostrophe inside a word
            i += 1
            continue
        closer = pairs[ch]
        j = i + 1
        while j < n and text[j] != closer:
            if text[j] in pairs or text[j] in closers:
                return None
            j += 1
        if j >= n:
            return None
        name = text[i + 1:j].strip()
        if name:
            names.append(name)
        i = j + 1
    return names


def _deepest(body: str) -> str:
    stripped = body.strip()
    while stripped.startswith("(") and stripped.endswith(")"):
        depth = 0
        ok = True
        for i, ch in enumerate(stripped):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i != len(stripped) - 1:
                    ok = False
                    break
        if not ok:
            break
        stripped = stripped[1:-1].strip()
    return stripped


def _split_clauses(text: str) -> list[str] | None:
    parts: list[str] = []
    start = 0
    quote: str | None = None
    pairs = {'"': '"', '\u201c': '\u201d', "'": "'", '\u2018': '\u2019'}
    closers = {v for v in pairs.values()}
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
            elif ch in pairs:
                return None
            continue
        if ch in pairs:
            if ch == "'" and i > 0 and text[i - 1].isalnum():
                continue
            quote = pairs[ch]
        elif ch in ".;":
            parts.append(text[start:i].strip())
            start = i + 1
    if quote is not None:
        return None
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    parts = [p for p in parts if p]
    if not parts or len(parts) > 2:
        return None
    return parts


def _parse_chain(clause: str, normalized: str) -> list[dict[str, Any]] | None:
    if not re.search(r"\b(abra|abrir|open|click|clique|clica|selecione)\b", normalized):
        return None
    if not re.search(r"\b(link|links|aba|abas|tab|tabs)\b", normalized):
        return None
    lowered = clause.lower()
    if len(set(re.findall(r'\b(ctrl|shift|alt)\s*\+', lowered))) > 1:
        return None
    normalized = lowered
    modifiers = []
    if re.search(r"\bctrl\s*\+\s*(clique|click)\b", normalized) or "ctrl+clique" in normalized or "ctrl+click" in normalized:
        modifiers = ["ctrl"]
    elif re.search(r"\bshift\s*\+\s*(clique|click)\b", normalized) or "shift+clique" in normalized or "shift+click" in normalized:
        modifiers = ["shift"]
    elif re.search(r"\balt\s*\+\s*(clique|click)\b", normalized) or "alt+clique" in normalized or "alt+click" in normalized:
        modifiers = ["alt"]
    names = _quoted(clause)
    if names is None or not names:
        return []
    nodes = []
    for name in names:
        nodes.append({"name": name, "modifiers": list(modifiers), "depends": []})
    return nodes


def _order(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    count = len(nodes)
    for idx, node in enumerate(nodes):
        item = dict(node)
        item["modifiers"] = [m for m in item.get("modifiers", []) if m in _VALID_MOD]
        depends = item.get("depends") or []
        cleaned = []
        for dep in depends:
            if isinstance(dep, int) and not isinstance(dep, bool) and 0 <= dep < idx:
                cleaned.append(dep)
        item["depends"] = cleaned
        item["name"] = str(item.get("name") or "").strip()
        if not item["name"]:
            return []
        if not cleaned and idx > 0:
            item["depends"] = [idx - 1]
        result.append(item)
    if count == 0:
        return []
    return result


def compile_graph(task: str, cap: int) -> list[dict]:
    """Compile an explicit sequential click order into a deterministic graph.

    Returns nodes in topological order with ``name``, ``modifiers`` and 0-based
    ``depends``. Returns [] when the request is ambiguous, conditional, unsupported
    or exceeds the action cap.
    """
    try:
        if not isinstance(task, str) or int(cap) <= 0:
            return []
        text = _deepest(task.strip())
        if not text or ("?" in text and not _quoted(text)):
            return []
        normalized = _norm(text)
        if any(w in normalized for w in (" se ", " caso ", " option ", " may ", " talvez ", " or ", " ou ")) or normalized.startswith("se der "):
            return []
        clauses = _split_clauses(text)
        if clauses is None:
            return []
        nodes: list[dict[str, Any]] = []
        has_explicit_order = bool(re.search(r"\b(nessa ordem|nesta ordem|em sequencia|em sequência|in that order|in this order|in sequence|sequentially)\b", normalized))
        for clause in clauses:
            chain = _parse_chain(clause, _norm(clause))
            if chain is None or chain == []:
                return []
            nodes.extend(chain)
        if not nodes:
            return []
        if len(nodes) > 1 and not has_explicit_order:
            return []
        ordered = _order(nodes)
        if not ordered:
            return []
        if any("_normalize" == "" for _ in []):
            return []
        names = [_norm(n.get("name")) for n in ordered]
        if any(not key for key in names) or len(names) != len(set(names)):
            return []
        if len(ordered) > int(cap):
            return []
        return ordered
    except Exception:
        return []
