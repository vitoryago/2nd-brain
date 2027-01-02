"""Local perception helpers: resolve named controls and produce click actions."""

from __future__ import annotations

import math
import unicodedata


def _normalize_name(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    cleaned = []
    for ch in text:
        if ch.isalnum():
            cleaned.append(ch)
        elif cleaned and cleaned[-1] != " ":
            cleaned.append(" ")
    return " ".join("".join(cleaned).split())


def _control_center(control: dict[str, Any], width: int, height: int) -> tuple[int, int] | None:
    if width <= 0 or height <= 0:
        return None
    try:
        x = float(control.get("x"))
        y = float(control.get("y"))
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    if not (0 <= x <= width and 0 <= y <= height):
        return None
    return int(round(x * 1000.0 / width)), int(round(y * 1000.0 / height))


def _iter_nodes(nodes: Any) -> list[dict[str, Any]]:
    if isinstance(nodes, dict):
        return [nodes]
    if isinstance(nodes, (list, tuple)):
        return [dict(node) for node in nodes if isinstance(node, dict)]
    return []


def _target_names(node: dict[str, Any]) -> list[str]:
    names = []
    for key in ("name", "label", "target"):
        value = node.get(key)
        if value:
            normalized = _normalize_name(value)
            if normalized and normalized not in names:
                names.append(normalized)
    return names


def _modifiers(node: dict[str, Any]) -> list[str] | None:
    raw = node.get("modifiers") or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return None
    allowed = {"ctrl", "shift", "alt"}
    result: list[str] = []
    for item in raw:
        value = str(item or "").strip().lower()
        if value not in allowed:
            return None
        if result:
            return None
        result.append(value)
    return result


def resolve(nodes: Any, controls: list[dict[str, Any]], width: int, height: int) -> list[dict[str, Any]]:
    """Resolve unambiguous visible/enabled target names into click actions.

    Preserves the order of graph nodes. Each node becomes at most one click;
    if any target is missing, ambiguous, or has invalid geometry, returns []
    so the caller can fall back safely.
    """
    try:
        if not controls or width <= 0 or height <= 0:
            return []
        if isinstance(nodes, (str, int, float)):
            node_items = [{"name": nodes}]
        else:
            node_items = _iter_nodes(nodes)
        if not node_items:
            return []
        seen_targets: set[str] = set()
        for node in node_items:
            names = _target_names(node)
            if not names:
                return []
            key = "\x1f".join(names)
            if key in seen_targets:
                return []
            seen_targets.add(key)
        normalized_controls = []
        for control in controls:
            if not isinstance(control, dict):
                continue
            if not control.get("visible") or not control.get("enabled"):
                continue
            name = _normalize_name(control.get("name"))
            if not name:
                continue
            normalized_controls.append((name, control))
        actions: list[dict[str, Any]] = []
        for node in node_items:
            names = _target_names(node)
            if not names:
                return []
            matches: list[tuple[int, int]] = []
            normalized_matches = 0
            for control_name, control in normalized_controls:
                if control_name in names:
                    normalized_matches += 1
                    point = _control_center(control, int(width), int(height))
                    if point is not None:
                        matches.append(point)
            if normalized_matches != 1 or len(matches) != 1:
                return []
            bx, by = matches[0]
            modifiers = _modifiers(node)
            if modifiers is None:
                return []
            actions.append({"type": "click", "x": bx, "y": by, "modifiers": modifiers})
        return actions
    except Exception:
        return []
        return []
