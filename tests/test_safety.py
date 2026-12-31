from __future__ import annotations

import pytest

from skydive.models import Plan
from skydive.safety import (
    PlanError,
    confirmation_reason,
    element_risk_reason,
    normalize_action,
    parse_json_object,
    plan_from_data,
    shortcut_risk_reason,
    task_risk_reason,
)

AX_LIST = [
    {"id": 1, "role": "Button", "name": "Clique aqui", "value": "", "enabled": True, "pressable": True},
    {"id": 2, "role": "TextField", "name": "Digite algo aqui...", "value": "", "enabled": True, "pressable": False, "field": True},
    {"id": 3, "role": "Button", "name": "Finalizar compra", "value": "", "enabled": True, "pressable": True},
    {"id": 4, "role": "Button", "name": "Desligado", "value": "", "enabled": False, "pressable": True},
    {"id": 5, "role": "StaticText", "name": "Cliques: 0", "value": "", "enabled": True, "pressable": False},
]


def test_plan_from_data_normalizes_every_action():
    plan = plan_from_data({
        "say": "  Vou fazer isso.  ",
        "done": False,
        "need_confirmation": "",
        "question": "",
        "actions": [
            {"type": "click", "x": 500.4, "y": "120", "button": "right", "clicks": 2, "modifiers": ["cmd"], "why": "menu"},
            {"type": "move", "x": 1, "y": 2},
            {"type": "drag", "x": 10, "y": 20, "x2": 30, "y2": 40},
            {"type": "scroll", "dx": 0, "dy": 6, "x": 500, "y": 500},
        ],
    })
    assert plan.say == "Vou fazer isso."
    assert plan.actions[0] == {"type": "click", "x": 500, "y": 120, "button": "right", "clicks": 2, "modifiers": ["cmd"], "why": "menu"}
    assert plan.actions[1] == {"type": "move", "x": 1, "y": 2}
    assert plan.actions[2]["x2"] == 30
    assert plan.actions[3] == {"type": "scroll", "dx": 0, "dy": 6, "x": 500, "y": 500}


def test_plan_from_data_type_press_wait_open():
    plan = plan_from_data({"actions": [
        {"type": "type", "text": "Olá, mundo!"},
        {"type": "press", "keys": "cmd+shift+t"},
        {"type": "press", "keys": ["option", "left"]},
        {"type": "wait", "ms": 300},
        {"type": "open", "target": "Safari"},
    ]}, max_actions=6)
    assert [a["type"] for a in plan.actions] == ["type", "press", "press", "wait", "open"]
    assert plan.actions[1]["keys"] == ["cmd", "shift", "t"]
    assert plan.actions[2]["keys"] == ["alt", "left"]


def test_truncates_extra_actions_and_keeps_going():
    raw = {"done": True, "actions": [{"type": "wait", "ms": i} for i in range(5)]}
    plan = plan_from_data(raw, max_actions=3)
    assert len(plan.actions) == 3
    assert plan.done is False


@pytest.mark.parametrize("raw", [
    "texto",
    [],
    {"actions": "click"},
    {"actions": [{"type": "click", "x": 1001, "y": 0}]},
    {"actions": [{"type": "click", "x": -5, "y": 0}]},
    {"actions": [{"type": "click", "x": "abc", "y": 0}]},
    {"actions": [{"type": "click", "x": 10, "y": 10, "button": "lado"}]},
    {"actions": [{"type": "click", "x": 10, "y": 10, "clicks": 4}]},
    {"actions": [{"type": "explode"}]},
    {"actions": [{"type": "press", "keys": []}]},
    {"actions": [{"type": "press", "keys": ["cmd"]}]},
    {"actions": [{"type": "press", "keys": ["cmd", "notakey"]}]},
    {"actions": [{"type": "type", "text": ""}]},
    {"actions": [{"type": "type", "text": 123}]},
    {"actions": [{"type": "scroll", "dy": 61}]},
    {"actions": [{"type": "wait", "ms": 9999}]},
    {"actions": [{"type": "open", "target": "file:///etc/passwd"}]},
    {"actions": [{"type": "open", "target": "javascript:alert(1)"}]},
    {"actions": [{"type": "open", "target": "-a Evil"}]},
    {"actions": [{"type": "open", "target": ""}]},
    {"actions": [{"type": "click", "x": 1, "y": 1, "modifiers": ["hyper"]}]},
])
def test_invalid_plans_are_rejected(raw):
    with pytest.raises(PlanError):
        plan_from_data(raw)


def test_parse_json_object_variants():
    assert parse_json_object('{"ok": true}') == {"ok": True}
    assert parse_json_object('```json\n{"ok": true}\n```') == {"ok": True}
    assert parse_json_object('Aqui está: {"ok": true} fim.') == {"ok": True}
    with pytest.raises(PlanError):
        parse_json_object("desculpa, não consigo")
    with pytest.raises(PlanError):
        parse_json_object("[1, 2, 3]")
    with pytest.raises(PlanError):
        parse_json_object("")


@pytest.mark.parametrize("task,risky", [
    ("envie uma mensagem para o João", True),
    ("pague o boleto", True),
    ("faça um Pix de 50 reais", True),
    ("apague os arquivos antigos", True),
    ("publique isso no LinkedIn", True),
    ("instale o app novo", True),
    ("digite a senha do banco", True),
    ("buy the cheapest ticket", True),
    ("delete old files", True),
    ("role para baixo", False),
    ("abra o Safari", False),
    ("digite: bom dia", False),
    ("copie o endereço da página", False),
    ("nova aba", False),
])
def test_task_risk_reason(task, risky):
    assert bool(task_risk_reason(task)) is risky


def test_confirmation_gate_rules():
    click = Plan(actions=[{"type": "click", "x": 1, "y": 1, "button": "left", "clicks": 1}])
    assert confirmation_reason("role para baixo", click) == ""
    assert "envie" in confirmation_reason("envie isso", click)
    # A plain answer with no action needs no approval, even if the task mentions a risky word.
    assert confirmation_reason("envie isso", Plan(actions=[], say="Não posso ajudar com isso.")) == ""
    # The model can ask for approval by itself, with or without actions.
    assert confirmation_reason("tarefa normal", Plan(actions=[], need_confirmation="Confirma?")) == "Confirma?"
    quit_plan = Plan(actions=[{"type": "press", "keys": ["cmd", "q"]}])
    assert "fecha" in confirmation_reason("feche isso", quit_plan)
    assert shortcut_risk_reason([{"type": "press", "keys": ["cmd", "q"]}])
    assert shortcut_risk_reason([{"type": "press", "keys": ["cmd", "t"]}]) == ""


def test_element_actions_are_normalized_with_id_role_and_label():
    plan = plan_from_data({"actions": [
        {"type": "ax_press", "id": 1, "why": "botão laranja"},
        {"type": "AX_FOCUS", "id": "2", "why": "campo"},
        {"type": "type", "text": "skydive"},
        {"type": "press", "keys": ["cmd", "a"]},
        {"type": "scroll", "dx": 0, "dy": 6, "x": 500, "y": 500},
    ]}, max_actions=5, elements=AX_LIST)
    assert plan.actions[0] == {"type": "ax_press", "id": 1, "role": "Button", "label": "Clique aqui", "why": "botão laranja"}
    assert plan.actions[1] == {"type": "ax_focus", "id": 2, "role": "TextField", "label": "Digite algo aqui...", "why": "campo"}
    assert plan.actions[2] == {"type": "type", "text": "skydive"}
    assert plan.actions[3] == {"type": "press", "keys": ["cmd", "a"]}
    # In an element step coordinates are dropped, so a scroll goes to whatever has focus.
    assert plan.actions[4] == {"type": "scroll", "dx": 0, "dy": 6}


@pytest.mark.parametrize("action, message", [
    ({"type": "ax_press", "id": 99}, "id 99"),
    ({"type": "ax_press", "id": 0}, "maior que zero"),
    ({"type": "ax_press", "id": 1.5}, "maior que zero"),
    ({"type": "ax_press", "id": True}, "número inteiro"),
    ({"type": "ax_press", "id": "abc"}, "número inteiro"),
    ({"type": "ax_press"}, "número inteiro"),
    ({"type": "ax_press", "id": 2}, "não aceita ax_press"),
    ({"type": "ax_press", "id": 4}, "desabilitado"),
    ({"type": "ax_press", "id": 5}, "não aceita ax_press"),
    ({"type": "ax_focus", "id": 1}, "não é um campo de texto"),
    ({"type": "ax_focus", "id": 5}, "não é um campo de texto"),
    ({"type": "click", "x": 1, "y": 2}, "sem foto neste passo"),
    ({"type": "move", "x": 1, "y": 2}, "sem foto neste passo"),
    ({"type": "drag", "x": 1, "y": 2, "x2": 3, "y2": 4}, "sem foto neste passo"),
])
def test_element_actions_reject_unknown_ids_wrong_roles_and_coordinates(action, message):
    with pytest.raises(PlanError) as info:
        normalize_action(action, elements=AX_LIST, text_only=True)
    assert message in str(info.value)


def test_element_actions_need_an_element_list():
    with pytest.raises(PlanError) as info:
        plan_from_data({"actions": [{"type": "ax_press", "id": 1}]})
    assert "não há lista de elementos" in str(info.value)
    # Screenshot steps keep accepting coordinate clicks as before.
    plan = plan_from_data({"actions": [{"type": "click", "x": 500, "y": 250}]})
    assert plan.actions == [{"type": "click", "x": 500, "y": 250, "button": "left", "clicks": 1}]


def test_element_without_pressable_flag_is_judged_by_role():
    elements = [{"id": 7, "role": "Link", "name": "Ajuda"}, {"id": 8, "role": "Button", "name": "Sem ação", "pressable": False}]
    assert normalize_action({"type": "ax_press", "id": 7}, elements=elements, text_only=True)["label"] == "Ajuda"
    with pytest.raises(PlanError):
        normalize_action({"type": "ax_press", "id": 8}, elements=elements, text_only=True)


@pytest.mark.parametrize("label, risky", [
    ("Clique aqui", False), ("Fechar", False), ("Continuar", False), ("Salvar", False),
    ("Finalizar compra", True), ("Pagar agora", True), ("Buy now", True), ("Place order", True),
    ("Enviar mensagem", True), ("Publicar", True), ("Excluir conta", True), ("Apagar tudo", True),
    ("Transferir R$ 10", True), ("Install plugin", True), ("Subscribe", True), ("Seguir", True),
    ("Campo de texto", False), ("", False),
])
def test_element_label_risk_uses_the_real_button_name(label, risky):
    reason = element_risk_reason([{"type": "ax_press", "id": 1, "role": "Button", "label": label}])
    assert bool(reason) is risky
    if risky:
        assert "Confirme" in reason


def test_confirmation_gate_checks_pressed_labels_but_not_field_focus():
    press = Plan(actions=[{"type": "ax_press", "id": 3, "role": "Button", "label": "Finalizar compra"}])
    focus = Plan(actions=[{"type": "ax_focus", "id": 2, "role": "TextField", "label": "Digite algo aqui..."}])
    assert confirmation_reason("clique no botão laranja", press).find("Finalizar compra") >= 0
    assert confirmation_reason("clique no botão laranja", focus) == ""
    # The task wording still counts on its own, even for an innocent button.
    harmless = Plan(actions=[{"type": "ax_press", "id": 1, "role": "Button", "label": "Clique aqui"}])
    assert confirmation_reason("compre o ingresso", harmless) != ""
    # A model's own request keeps priority.
    asked = Plan(actions=[{"type": "ax_press", "id": 3, "role": "Button", "label": "Finalizar compra"}], need_confirmation="Posso finalizar?")
    assert confirmation_reason("clique no botão laranja", asked) == "Posso finalizar?"
