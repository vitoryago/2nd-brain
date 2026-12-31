"""Plan validation and the human confirmation gate.

The model proposes. This module checks shapes and stops high-impact actions
until a person confirms. It is deliberately small and readable: a safety layer
you cannot inspect is hard to trust.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .fastpath import KEYS, MODIFIERS, fold
from .models import Plan

MAX_SAY_CHARS = 600
MAX_TYPE_CHARS = 4000
MAX_URL_CHARS = 800
MAX_ACTIONS_HARD_CAP = 8


class PlanError(ValueError):
    """The model's answer was not a valid Skydive plan."""


# Tasks that touch money, publication, deletion, credentials or installation
# need an explicit yes before any live action. The list errs on the side of asking.
RISKY_TASK_RE = re.compile(
    r"\b("
    r"enviar|envie|mande|mandar|postar|poste|publicar|publique|comentar|comente|"
    r"comprar|compre|pagar|pague|pagamento|transferir|transfira|pix|boleto|checkout|"
    r"finalizar compra|assinar|assine|contratar|contrate|"
    r"apagar|apague|excluir|exclua|deletar|delete|remover|remova|"
    r"formatar|formate|desinstalar|desinstale|instalar|instale|"
    r"senha|senhas|password|passwords|cartao|cartao de credito|dados do cartao|"
    r"curtir|curta|seguir|siga|deixar de seguir|"
    r"send|post|publish|reply|comment|buy|purchase|pay|transfer|checkout|"
    r"delete|remove|erase|format|uninstall|install|password|credit card|subscribe"
    r")\b",
    re.IGNORECASE,
)


# Button or link labels that turn an element press into something hard to undo. This is checked
# even when the task text sounds harmless ("clique no botão laranja"), because the model may not
# have noticed what the button does. Errs on the side of asking.
RISKY_ELEMENT_RE = re.compile(
    r"\b("
    r"comprar|compre|pagar|pague|pagamento|checkout|finalizar|fechar pedido|fazer pedido|encomendar|"
    r"enviar|envie|mandar|mande|postar|poste|publicar|publique|comentar|comente|"
    r"transferir|transfira|pix|sacar|depositar|assinar|assine|contratar|contrate|"
    r"apagar|apague|excluir|exclua|deletar|delete|remover|remova|formatar|desinstalar|instalar|instale|"
    r"curtir|curta|seguir|siga|"
    r"buy|purchase|pay|checkout|place order|order now|send|post|publish|reply|comment|"
    r"transfer|withdraw|deposit|delete|remove|erase|uninstall|install|subscribe|unsubscribe"
    r")\b",
    re.IGNORECASE,
)

AX_FIELD_ROLES = {"TextField", "TextArea", "SearchField", "SecureTextField", "ComboBox"}


def _clean_text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    return value[:limit]


def _num(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise PlanError(f"{name} precisa ser número")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise PlanError(f"{name} precisa ser número") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise PlanError(f"{name} precisa ser número")
    return number


def _norm_coord(value: Any, name: str) -> int:
    number = _num(value, name)
    if number < -0.5 or number > 1000.5:
        raise PlanError(f"{name} precisa estar entre 0 e 1000")
    return int(round(max(0.0, min(1000.0, number))))


def _mods(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        raw = [part for part in re.split(r"[\s+,]+", value) if part]
    elif isinstance(value, list):
        raw = [str(part) for part in value]
    else:
        raise PlanError("modifiers precisa ser uma lista")
    result: list[str] = []
    for token in raw:
        mapped = MODIFIERS.get(token.strip().lower())
        if not mapped:
            raise PlanError(f"modificador desconhecido: {token}")
        if mapped not in result:
            result.append(mapped)
    return result


def _keys(value: Any) -> list[str]:
    if isinstance(value, str):
        raw = [part for part in re.split(r"\s*\+\s*", value) if part.strip()]
        if len(raw) == 1 and " " in raw[0]:
            raw = raw[0].split()
    elif isinstance(value, list):
        raw = [str(part) for part in value]
    else:
        raise PlanError("press precisa de keys")
    if not raw or len(raw) > 6:
        raise PlanError("press precisa de 1 a 6 teclas")
    mods: list[str] = []
    key: str | None = None
    for token in raw:
        token = token.strip().lower()
        token = token[4:] if token.startswith("key=") else token
        if token in MODIFIERS:
            mapped = MODIFIERS[token]
            if mapped not in mods:
                mods.append(mapped)
        elif token in KEYS:
            if key is not None:
                raise PlanError("press aceita só uma tecla final")
            key = KEYS[token]
        else:
            raise PlanError(f"tecla desconhecida: {token}")
    if key is None:
        raise PlanError("press precisa de uma tecla final")
    return mods + [key]


def _safe_target(value: Any) -> str:
    target = _clean_text(value, MAX_URL_CHARS + 1)
    if not target or len(target) > MAX_URL_CHARS:
        raise PlanError("open precisa de um alvo curto")
    if any(ch in target for ch in ("\n", "\r", "\x00")):
        raise PlanError("open tem caractere inválido")
    scheme = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", target)
    if scheme:
        lower = target.lower()
        if not (lower.startswith("http://") or lower.startswith("https://")):
            raise PlanError("open só aceita endereços http ou https")
    if target.startswith("-"):
        raise PlanError("open não aceita alvo começando com -")
    return target


def _ax_element(raw: dict[str, Any], elements: list[dict[str, Any]] | None) -> tuple[int, dict[str, Any]]:
    """Resolve an element id against the list read in this same step. Old ids are rejected."""

    if not elements:
        raise PlanError("não há lista de elementos neste passo; use coordenadas da foto")
    raw_id = raw.get("id")
    if isinstance(raw_id, bool):
        raise PlanError("id precisa ser um número inteiro")
    if isinstance(raw_id, str):
        raw_id = raw_id.strip().lstrip("#")
    try:
        number = _num(raw_id, "id")
    except PlanError:
        raise PlanError("id precisa ser um número inteiro") from None
    if number != int(number) or number < 1:
        raise PlanError("id precisa ser um número inteiro maior que zero")
    wanted = int(number)
    for index, item in enumerate(elements, start=1):
        if not isinstance(item, dict):
            continue
        try:
            ident = int(item.get("id", index))
        except (TypeError, ValueError):
            ident = index
        if ident == wanted:
            return wanted, item
    raise PlanError(f"id {wanted} não está na lista ACCESSIBLE ELEMENTS deste passo")


def normalize_action(raw: Any, elements: list[dict[str, Any]] | None = None, text_only: bool = False) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise PlanError("cada ação precisa ser um objeto")
    kind = str(raw.get("type", "")).strip().lower()
    why = _clean_text(raw.get("why", ""), 200)
    if kind in {"ax_press", "ax_focus"}:
        wanted, item = _ax_element(raw, elements)
        role = str(item.get("role", "")).strip()
        label = _clean_text(item.get("name", ""), 120)
        if item.get("enabled") is False:
            raise PlanError(f"o elemento {wanted} está desabilitado")
        if kind == "ax_press":
            pressable = item.get("pressable")
            if pressable is None:
                pressable = bool(role) and role not in AX_FIELD_ROLES and role != "StaticText"
            if not pressable:
                raise PlanError(f"o elemento {wanted} não aceita ax_press; use ax_focus para campos de texto")
        elif not (item.get("field") or role in AX_FIELD_ROLES):
            raise PlanError(f"o elemento {wanted} não é um campo de texto; use ax_press para botões")
        action: dict[str, Any] = {"type": kind, "id": wanted, "role": role, "label": label}
        if why:
            action["why"] = why
        return action
    if kind in {"click", "move", "drag"} and text_only:
        # There is no screenshot in this step, so normalized coordinates would be invented.
        raise PlanError("sem foto neste passo: use ax_press ou ax_focus com um id da lista ACCESSIBLE ELEMENTS")
    if kind == "click":
        button = str(raw.get("button") or "left").strip().lower()
        if button not in {"left", "right", "middle"}:
            raise PlanError("button precisa ser left, right ou middle")
        clicks = int(_num(raw.get("clicks", 1), "clicks"))
        if clicks < 1 or clicks > 3:
            raise PlanError("clicks precisa estar entre 1 e 3")
        action: dict[str, Any] = {
            "type": "click", "x": _norm_coord(raw.get("x"), "x"), "y": _norm_coord(raw.get("y"), "y"),
            "button": button, "clicks": clicks,
        }
        mods = _mods(raw.get("modifiers"))
        if mods:
            action["modifiers"] = mods
    elif kind == "move":
        action = {"type": "move", "x": _norm_coord(raw.get("x"), "x"), "y": _norm_coord(raw.get("y"), "y")}
    elif kind == "drag":
        action = {
            "type": "drag", "x": _norm_coord(raw.get("x"), "x"), "y": _norm_coord(raw.get("y"), "y"),
            "x2": _norm_coord(raw.get("x2"), "x2"), "y2": _norm_coord(raw.get("y2"), "y2"),
        }
        button = str(raw.get("button") or "left").strip().lower()
        if button not in {"left", "right", "middle"}:
            raise PlanError("button precisa ser left, right ou middle")
        action["button"] = button
    elif kind == "scroll":
        dx = int(round(_num(raw.get("dx", 0) or 0, "dx")))
        dy = int(round(_num(raw.get("dy", 0) or 0, "dy")))
        if abs(dx) > 60 or abs(dy) > 60:
            raise PlanError("scroll aceita no máximo 60 notches por eixo")
        action = {"type": "scroll", "dx": dx, "dy": dy}
        if raw.get("x") is not None and raw.get("y") is not None and not text_only:
            action["x"] = _norm_coord(raw.get("x"), "x")
            action["y"] = _norm_coord(raw.get("y"), "y")
    elif kind == "type":
        value = raw.get("text", "")
        if not isinstance(value, str) or not value:
            raise PlanError("type precisa de text")
        if len(value) > MAX_TYPE_CHARS:
            raise PlanError("texto de type longo demais")
        action = {"type": "type", "text": value}
    elif kind == "press":
        action = {"type": "press", "keys": _keys(raw.get("keys"))}
    elif kind == "wait":
        ms = int(round(_num(raw.get("ms", 250), "ms")))
        if ms < 0 or ms > 5000:
            raise PlanError("wait aceita de 0 a 5000 ms")
        action = {"type": "wait", "ms": ms}
    elif kind == "open":
        action = {"type": "open", "target": _safe_target(raw.get("target"))}
    else:
        raise PlanError(f"tipo de ação desconhecido: {kind or '?'}")
    if why:
        action["why"] = why
    return action


def plan_from_data(data: Any, max_actions: int = 4, elements: list[dict[str, Any]] | None = None) -> Plan:
    if not isinstance(data, dict):
        raise PlanError("a resposta precisa ser um objeto JSON")
    raw_actions = data.get("actions", [])
    if raw_actions is None:
        raw_actions = []
    if not isinstance(raw_actions, list):
        raise PlanError("actions precisa ser uma lista")
    if len(raw_actions) > MAX_ACTIONS_HARD_CAP:
        raise PlanError("ações demais de uma vez")
    cap = max(1, min(max_actions, MAX_ACTIONS_HARD_CAP))
    truncated = len(raw_actions) > cap
    text_only = bool(elements)
    actions = [normalize_action(raw, elements=elements, text_only=text_only) for raw in raw_actions[:cap]]
    done = bool(data.get("done", False))
    if truncated:
        done = False
    return Plan(
        actions=actions,
        say=_clean_text(data.get("say", ""), MAX_SAY_CHARS),
        done=done,
        need_confirmation=_clean_text(data.get("need_confirmation", ""), 400),
        question=_clean_text(data.get("question", ""), 400),
        source="model",
    )


def parse_json_object(text: str) -> dict[str, Any]:
    """Accept plain JSON or JSON wrapped in a code fence, nothing more exotic."""

    if not isinstance(text, str) or not text.strip():
        raise PlanError("resposta vazia do modelo")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise PlanError("o modelo não devolveu JSON") from None
        try:
            data = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError:
            raise PlanError("o modelo não devolveu JSON válido") from None
    if not isinstance(data, dict):
        raise PlanError("a resposta do modelo não é um objeto JSON")
    return data


def task_risk_reason(task: str) -> str:
    """Return a reason when the whole task touches something hard to undo."""

    match = RISKY_TASK_RE.search(fold(task))
    if not match:
        return ""
    word = match.group(0)
    return (
        f"A tarefa parece envolver “{word}”, algo que pode publicar, gastar dinheiro, "
        "apagar algo ou mexer numa conta. Confirme para eu continuar."
    )


def shortcut_risk_reason(actions: list[dict[str, Any]]) -> str:
    for action in actions:
        if action.get("type") == "press":
            keys = [str(k).lower() for k in action.get("keys", [])]
            if keys == ["cmd", "q"]:
                return "Esse atalho fecha o app atual e pode descartar algo não salvo. Confirme para eu continuar."
            if sorted(keys) == sorted(["cmd", "alt", "escape"]):
                return "Esse atalho abre a lista de apps forçados a fechar. Confirme para eu continuar."
    return ""


def element_risk_reason(actions: list[dict[str, Any]]) -> str:
    """Check the real label of an element about to be pressed, not only the task wording."""

    for action in actions:
        if action.get("type") != "ax_press":
            continue
        label = str(action.get("label") or action.get("name") or "")
        match = RISKY_ELEMENT_RE.search(fold(label))
        if match:
            word = match.group(0)
            return (
                f"O elemento “{label}” parece envolver “{word}”, algo que pode publicar, gastar dinheiro, "
                "apagar algo ou mexer numa conta. Confirme para eu continuar."
            )
    return ""


def confirmation_reason(task: str, plan: Plan) -> str:
    """Empty string means the plan may run; otherwise a person must say yes first."""

    if plan.need_confirmation:
        return plan.need_confirmation
    if not plan.actions:
        return ""
    return task_risk_reason(task) or shortcut_risk_reason(plan.actions) or element_risk_reason(plan.actions)
