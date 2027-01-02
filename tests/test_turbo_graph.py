"""Contrato puro de task_graph e perception sem depender de UI real."""

from __future__ import annotations

import pytest

from bro import perception, task_graph


def _node(name: str, modifiers: list[str] | None = None, depends: list[int] | None = None) -> dict:
    return {"name": name, "modifiers": list(modifiers or []), "depends": list(depends or [])}


def _control(name: str, x: float, y: float, *, enabled: bool = True, visible: bool = True) -> dict:
    return {"name": name, "role": "button", "x": x, "y": y, "enabled": enabled, "visible": visible}


@pytest.mark.parametrize("task", ["", "   ", "ação sem alvo explícito", "seja criativo e faça algo"])
def test_compile_graph_retorna_vazio_na_incerteza(task: str) -> None:
    assert task_graph.compile_graph(task, cap=8) == []


def test_compile_graph_ordem_topologica_e_depends_zero_based() -> None:
    task = 'Abra os links "Ajuda" e "Produtos" em abas em segundo plano usando Ctrl+clique, nessa ordem.'
    nodes = task_graph.compile_graph(task, cap=8)
    assert nodes, "contrato deve reconhecer alvos explícitos"
    assert [n["name"] for n in nodes] == ["Ajuda", "Produtos"]
    assert all("modifiers" in n and isinstance(n["modifiers"], list) for n in nodes)
    assert all("depends" in n and isinstance(n["depends"], list) for n in nodes)
    for i, node in enumerate(nodes):
        assert all(isinstance(d, int) and 0 <= d < i for d in node["depends"])
    assert all(m.lower() == "ctrl" for m in nodes[0]["modifiers"] + nodes[1]["modifiers"])
    assert nodes[1]["depends"] == [0]


def test_compile_graph_respeita_cap_e_rejeita_repeticao() -> None:
    task = 'Abra "Ajuda", "Produtos" e "Ajuda" em abas em segundo plano usando Ctrl+clique, nessa ordem.'
    assert task_graph.compile_graph(task, cap=10) == []
    capped = task_graph.compile_graph('Abra "Ajuda" e "Produtos" em abas, nessa ordem.', cap=1)
    assert capped == []


def test_resolve_retorna_clique_para_controle_unico() -> None:
    nodes = [_node("Ajuda", ["ctrl"])]
    controls = [_control("Ajuda", 500.0, 250.0)]
    actions = perception.resolve(nodes, controls, 1000, 500)
    assert actions == [{"type": "click", "x": 500, "y": 500, "modifiers": ["ctrl"]}]


def test_resolve_preserva_modifiers_e_ordem_de_multiplos_nos() -> None:
    nodes = [_node("Ajuda", ["ctrl"]), _node("Produtos", ["ctrl"], [0])]
    controls = [_control("Produtos", 750.0, 250.0), _control("Ajuda", 250.0, 250.0)]
    actions = perception.resolve(nodes, controls, 1000, 500)
    assert [a["x"] for a in actions] == [250, 750]
    assert all(a["modifiers"] == ["ctrl"] for a in actions)


def test_resolve_rejeita_ambiguidade_ausencia_e_geometria_invalida() -> None:
    controls = [
        _control("Ajuda", 100.0, 100.0),
        _control("Ajuda", 200.0, 100.0),
        _control("Produtos", 10_000.0, 100.0),
        _control("Suporte", 300.0, 300.0, visible=False),
        _control("Configurações", 400.0, 400.0, enabled=False),
    ]
    nodes = [_node("Ajuda"), _node("Produtos"), _node("Suporte"), _node("Configurações")]
    assert perception.resolve(nodes, controls, 1000, 500) == []
    assert perception.resolve([_node("Ausente")], controls, 1000, 500) == []
    assert perception.resolve(nodes, controls, 0, 0) == []


def test_compile_graph_aceita_aspas_simples_e_curvas() -> None:
    assert task_graph.compile_graph("Abra 'Ajuda' e 'Produtos' em abas.", cap=4) == []
    nodes = task_graph.compile_graph("Abra 'Ajuda' e \"Produtos\" em abas, nessa ordem.", cap=4)
    assert [n["name"] for n in nodes] == ["Ajuda", "Produtos"]
    curved = task_graph.compile_graph("Abra “Ajuda” e “Produtos” em abas, nessa ordem.", cap=4)
    assert [n["name"] for n in curved] == ["Ajuda", "Produtos"]


def test_compile_graph_rejeita_repeticao_ambigua_e_condicionais() -> None:
    assert task_graph.compile_graph("Abra 'Ajuda' e 'Ajuda' em abas.", cap=4) == []
    assert task_graph.compile_graph("Se der, abra 'Ajuda' em abas.", cap=4) == []
    assert task_graph.compile_graph("Abra 'Ajuda' ou 'Produtos' em abas.", cap=4) == []


def test_compile_graph_cap_invalido_retorna_vazio() -> None:
    assert task_graph.compile_graph("Abra 'Ajuda' em abas.", cap=0) == []
    assert task_graph.compile_graph("Abra 'Ajuda' em abas.", cap=-1) == []


def test_resolve_rejeita_modifier_fora_allowlist_e_conflito() -> None:
    controls = [_control("Ajuda", 100.0, 100.0), _control("Produtos", 200.0, 100.0)]
    nodes_bad_mod = [_node("Ajuda", ["super"])]
    assert perception.resolve(nodes_bad_mod, controls, 1000, 500) == []
    two_same = [_node("Ajuda"), _node("Ajuda", depends=[0])]
    assert perception.resolve(two_same, controls, 1000, 500) == []


def test_resolve_rejeita_modifier_duplicado() -> None:
    controls = [_control("Ajuda", 100.0, 100.0)]
    nodes = [_node("Ajuda", ["ctrl", "CTRL", "shift"])]
    assert perception.resolve(nodes, controls, 1000, 500) == []


def test_compile_graph_rejeita_ordem_ausente_e_alvos_repetidos() -> None:
    assert task_graph.compile_graph("Abra 'Ajuda' e 'Produtos' em abas.", cap=4) == []
    assert task_graph.compile_graph("Abra 'Ajuda', 'Ajuda' e 'Produtos' em abas.", cap=4) == []
    assert task_graph.compile_graph("Abra 'Ajuda' e 'Produtos' em abas ou clique.", cap=4) == []


def test_compile_graph_rejeita_aspas_nao_fechadas_e_misturadas() -> None:
    assert task_graph.compile_graph("Abra 'Ajuda e Produtos em abas.", cap=4) == []
    assert task_graph.compile_graph("Abra 'Ajuda\" e Produtos em abas.", cap=4) == []
    assert task_graph.compile_graph("Abra \"Ajuda' em abas.", cap=4) == []


def test_resolve_rejeita_alvos_repetidos_e_conflito_de_modifiers() -> None:
    controls = [_control("Ajuda", 100.0, 100.0), _control("Produtos", 200.0, 100.0)]
    two_same = [_node("Ajuda"), _node("Ajuda", depends=[0])]
    assert perception.resolve(two_same, controls, 1000, 500) == []
    conflict = [_node("Ajuda", ["ctrl", "shift"])]
    assert perception.resolve(conflict, controls, 1000, 500) == []


def test_resolve_rejeita_geometria_e_visibilidade_e_nome_normalizado() -> None:
    nodes = [_node("Ajuda")]
    assert perception.resolve(nodes, [_control("Ajuda", 100.0, 100.0, visible=False)], 1000, 500) == []
    assert perception.resolve(nodes, [_control("Ajuda", 100.0, 100.0, enabled=False)], 1000, 500) == []
    assert perception.resolve(nodes, [_control("Ajuda", 1000.0, 500.0)], 1000, 500) != []
    assert perception.resolve(nodes, [_control("AJUDA", 100.0, 100.0), _control("ajuda", 200.0, 100.0)], 1000, 500) == []
    assert perception.resolve(nodes, [], 1000, 500) == []
    assert perception.resolve(nodes, [_control("Ajuda", 100.0, 100.0)], 0, 500) == []
