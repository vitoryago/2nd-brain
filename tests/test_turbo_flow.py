from __future__ import annotations

import pytest

try:
    import bro
    from bro.agent import Agent
except ImportError:
    bro = Agent = None

try:
    from bro.anticipate import Prefetch
    from bro.perception import resolve
    from bro.scene import signature
    from bro.task_graph import compile_graph
except ImportError:
    Prefetch = resolve = signature = compile_graph = None

class FakeScreen:
    def __init__(self, controls=None):
        self.controls = controls or []
        self.cursor_pos = (0, 0)
        self.clicks = []
        self.captures = 0
        self.accessibility_calls = 0
        self.motion = False
        self.allow_local_repeat = False

    def local_controls(self):
        return list(self.controls)

    def cursor(self):
        return self.cursor_pos

    def accessibility(self):
        self.accessibility_calls += 1
        return {"ok": False, "elements": []}

    def capture(self):
        from bro.core import Frame
        self.captures += 1
        return Frame(jpeg=b"\xff\xd8\xff\xd9", width=100, height=100, screen_width=100, screen_height=100)

    def click_at(self, x, y, modifiers=None):
        self.clicks.append((x, y, list(modifiers or [])))
        return {"ok": True}

    def move_at(self, x, y):
        self.cursor_pos = (x, y)
        return {"ok": True}

    def screen_info(self):
        return {"ok": True, "width": 100, "height": 100}


def _require_integration():
    if bro is None:
        pytest.skip("bro indisponível neste ambiente")
    if any(m is None for m in (Agent, compile_graph, resolve, signature, Prefetch)):
        pytest.fail("módulos de integração ausentes: anticipate/task_graph/perception/scene/agent")
def test_grafo_e_resolucao_sem_rotulos_ambiguos():
    _require_integration()
    graph = compile_graph(
        "Abra os links 'Ajuda' e 'Produtos' em abas em segundo plano usando Ctrl+clique, nessa ordem.",
        10,
    )
    assert isinstance(graph, list) and graph, "compile_graph deve aceitar aspas simples e devolver grafo"
    names = [str(n.get("name") or "").strip().lower() for n in graph]
    assert names.count("ajuda") == 1 and names.count("produtos") == 1
    assert names.index("ajuda") < names.index("produtos")
    for node in graph:
        assert isinstance(node.get("name"), str) and node["name"]
        assert isinstance(node.get("modifiers"), list)
        assert all(isinstance(d, int) and d >= 0 for d in node.get("depends", []))
    controls = [
        {"name": "Ajuda", "role": "link", "x": 10, "y": 20, "enabled": True, "visible": True},
        {"name": "Ajuda", "role": "link", "x": 30, "y": 20, "enabled": True, "visible": True},
        {"name": "Produtos", "role": "link", "x": 50, "y": 20, "enabled": True, "visible": True},
        {"name": "Produtos", "role": "link", "x": 70, "y": 20, "enabled": True, "visible": True},
    ]
    actions = resolve(graph, controls, 100, 100)
    assert isinstance(actions, list)
    assert not actions, "rótulos ambíguos não podem gerar clique"


def test_resolve_multiplos_ctrl_clique_em_ordem():
    _require_integration()
    graph = compile_graph(
        "Abra os links 'Ajuda' e 'Produtos' em abas em segundo plano usando Ctrl+clique, nessa ordem.",
        10,
    )
    assert graph, "grafo não pode estar vazio para 2 alvos explícitos"
    controls = [
        {"name": "Ajuda", "role": "link", "x": 10, "y": 20, "enabled": True, "visible": True},
        {"name": "Produtos", "role": "link", "x": 50, "y": 20, "enabled": True, "visible": True},
    ]
    actions = resolve(graph, controls, 100, 100)
    assert isinstance(actions, list)
    assert len(actions) == 2, "dois alvos distintos e visíveis devem gerar dois cliques"
    assert all(a.get("type") == "click" for a in actions)
    assert all("ctrl" in [str(m).lower() for m in (a.get("modifiers") or [])] for a in actions)
    assert actions[0].get("x") <= actions[1].get("x")

def test_prefetch_deduplica_e_cancela():
    _require_integration()
    calls = {"count": 0}
    prefetch = Prefetch()
    key = "mesma_entrada"

    def work():
        calls["count"] += 1
        return "valor"

    try:
        prefetch.start(key, work)
        prefetch.start(key, work)
        first = prefetch.take(key)
        assert first is None or first == "valor"
        prefetch.cancel()
    finally:
        prefetch.cancel()
        prefetch.close()
        prefetch.close()
    assert calls["count"] <= 1


def test_agent_fallback_sem_clique_ambiguo():
    _require_integration()
    controls = [
        {"name": "Salvar", "role": "button", "x": 40, "y": 40, "enabled": True, "visible": True},
        {"name": "Salvar", "role": "button", "x": 60, "y": 40, "enabled": True, "visible": True},
    ]
    from bro.config import Settings
    from bro.screen import FakeScreen as Desktop
    from bro.planner import ScriptedPlanner
    settings = Settings.from_env(max_actions=4)
    screen = Desktop(settings,100,100)
    screen.local_controls = lambda: controls
    planner = ScriptedPlanner([{"question":"Qual botão?", "actions":[]}])
    agent = Agent(screen,planner,settings)
    try:
        assert not resolve([dict(name="Salvar",depends=[],modifiers=[])],controls,100,100)
        result = agent.run("Clique em Salvar", mode="live", max_steps=2)
        assert result is not None and planner.calls >= 1
        assert not screen.executed and screen.captures >= 1
    finally:
        agent.close()


def test_assinatura_de_cena_e_fallback():
    _require_integration()
    jpeg = b"\xff\xd8\xff\xd9"
    sig1 = signature(jpeg, "janela")
    sig2 = signature(jpeg, "janela")
    sig3 = signature(jpeg, "outra")
    assert isinstance(sig1, str) and sig1
    assert sig1 == sig2
    assert sig1 != sig3
    assert signature(b"", "janela")
