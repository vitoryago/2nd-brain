from __future__ import annotations

import pytest

from skydive.fastpath import match_fast


@pytest.mark.parametrize("text,dy", [
    ("role para baixo", 6), ("rola pra baixo", 6), ("scroll down", 6),
    ("desce a página", 6), ("desça a página", 6), ("scroll down 2", 12),
    ("role para baixo 3 vezes", 18), ("scroll down a page", 8),
    ("deslize para baixo um pouco", 2), ("desce", 6),
    ("role a página para baixo", 6), ("rola a página pra baixo", 6),
    ("role a tela para baixo", 6), ("desça a tela", 6),
])
def test_scroll_down(text, dy):
    plan = match_fast(text)
    assert plan is not None and plan.source == "fast" and plan.done
    assert plan.actions == [{"type": "scroll", "dx": 0, "dy": dy}]


@pytest.mark.parametrize("text,dy", [
    ("role para cima", -6), ("scroll up", -6), ("sobe a página", -6),
    ("scroll up 2", -12), ("deslize para cima", -6),
    ("role a página para cima", -6), ("sobe a tela", -6),
])
def test_scroll_up(text, dy):
    plan = match_fast(text)
    assert plan is not None
    assert plan.actions == [{"type": "scroll", "dx": 0, "dy": dy}]


@pytest.mark.parametrize("text,keys", [
    ("nova aba", ["cmd", "t"]), ("New tab", ["cmd", "t"]), ("fechar aba", ["cmd", "w"]),
    ("copiar", ["cmd", "c"]), ("colar", ["cmd", "v"]), ("salvar", ["cmd", "s"]),
    ("desfazer", ["cmd", "z"]), ("refazer", ["cmd", "shift", "z"]),
    ("selecionar tudo", ["cmd", "a"]), ("topo da página", ["cmd", "up"]),
    ("fim da página", ["cmd", "down"]), ("enter", ["return"]), ("esc", ["escape"]),
    ("voltar", ["cmd", "["]), ("avançar", ["cmd", "]"]),
    ("pressione cmd+l", ["cmd", "l"]), ("aperte command + shift + t", ["cmd", "shift", "t"]),
    ("press escape", ["escape"]), ("pressione a tecla enter", ["return"]),
])
def test_shortcuts(text, keys):
    plan = match_fast(text)
    assert plan is not None, text
    assert plan.actions == [{"type": "press", "keys": keys}]


def test_type_is_literal_and_keeps_accents():
    plan = match_fast("digite: Olá, mundo! Tudo bem?")
    assert plan.actions == [{"type": "type", "text": "Olá, mundo! Tudo bem?"}]
    assert match_fast('digite "bom dia"').actions == [{"type": "type", "text": "bom dia"}]
    assert match_fast("type hello world").actions == [{"type": "type", "text": "hello world"}]


def test_multi_step_request_is_not_fast_path():
    assert match_fast("digite oi e aperte enter") is None
    assert match_fast("digite oi and press enter") is None
    assert match_fast("role para baixo e clique no botão azul") is None
    assert match_fast("role para baixo 100 vezes") is None


def test_open_known_apps_and_aliases():
    assert match_fast("abra o Safari").actions == [{"type": "open", "target": "Safari"}]
    assert match_fast("abrir google chrome").actions == [{"type": "open", "target": "Google Chrome"}]
    assert match_fast("open calculator").actions == [{"type": "open", "target": "Calculator"}]
    assert match_fast("abra o app Slack").actions == [{"type": "open", "target": "Slack"}]
    assert match_fast("abra o Safari e pesquise gatos") is None
    assert match_fast("abra uma nova aba") is None


def test_open_urls_only_http_and_https():
    assert match_fast("abra https://example.com/a?b=1").actions == [{"type": "open", "target": "https://example.com/a?b=1"}]
    assert match_fast("abrir site exemplo.com").actions == [{"type": "open", "target": "https://exemplo.com"}]
    assert match_fast("open example.com/docs").actions == [{"type": "open", "target": "https://example.com/docs"}]
    assert match_fast("abra http://example.com") is None
    assert match_fast("abra file:///etc/passwd") is None
    assert match_fast("abra javascript:alert(1)") is None


@pytest.mark.parametrize("text", ["", "   ", "pressione", "abra", "digite", "pressione cmd+", "pressione banana", "scroll down muito", "role para baixo 0"])
def test_non_commands_fall_through(text):
    assert match_fast(text) is None
