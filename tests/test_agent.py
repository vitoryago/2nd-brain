from __future__ import annotations

import threading

from skydive.agent import Agent
from skydive.planner import PlannerError
from skydive.screen import FakeScreen

from conftest import RecordingPlanner


def click(x=500, y=500, **extra):
    return {"type": "click", "x": x, "y": y, **extra}


def make(settings, replies=None, mode="dry_run", **kwargs):
    screen = kwargs.pop("screen", None) or FakeScreen(settings)
    planner = kwargs.pop("planner", None) or RecordingPlanner(replies or [])
    agent = Agent(screen, planner, settings, **kwargs)
    return agent, screen, planner


def test_timings_are_also_reported_per_step(settings):
    replies = [
        {"say": "Vou clicar.", "actions": [click(500, 250)], "done": False},
        {"say": "Pronto.", "actions": [], "done": True},
    ]
    agent, _screen, _planner = make(settings, replies)
    result = agent.run("clique no botão do meio", mode="live")
    steps = result.timings["steps"]
    assert result.status == "done" and [s["step"] for s in steps] == [1, 2]
    for item in steps:
        assert set(item) == {"step", "source", "capture_ms", "ax_ms", "planner_ms", "actions_ms", "settle_ms"}
        assert item["capture_ms"] >= 0 and item["planner_ms"] >= 0 and item["ax_ms"] >= 0
        assert item["source"] == "vision"
    assert steps[0]["actions_ms"] > 0 and steps[1]["actions_ms"] == 0
    assert result.timings["elements_steps"] == 0 and result.timings["ax_ms"] >= 0


def test_fast_scroll_in_simulation_never_calls_the_model_or_moves_anything(settings):
    planner = RecordingPlanner([AssertionError("o modelo não deveria ser chamado")])
    screen = FakeScreen(settings)
    events = []
    agent = Agent(screen, planner, settings, on_event=events.append)
    result = agent.run("role para baixo", mode="dry_run")
    assert result.status == "done" and result.source == "fast" and result.model == "instantâneo"
    assert result.say.startswith("Simulação:")
    assert planner.calls == []
    assert screen.executed == []
    assert result.actions[0]["type"] == "scroll" and result.actions[0]["status"] == "simulated"
    assert result.timings["fast_path"] is True and result.timings["model_calls"] == 0
    assert any(e["type"] == "plan" and e["message"] == "Atalho instantâneo" for e in events)


def test_fast_scroll_live_runs_on_the_screen(settings):
    agent, screen, planner = make(settings)
    result = agent.run("scroll down 2", mode="live")
    assert result.status == "done" and result.say == ""
    assert screen.executed == [{"type": "scroll", "dx": 0, "dy": 12}]
    assert result.actions[0]["status"] == "done"
    assert planner.calls == []


def test_fast_live_quit_shortcut_needs_confirmation(settings):
    seen = []
    agent, screen, _ = make(settings, confirm_callback=lambda reason: seen.append(reason) or False)
    result = agent.run("pressione cmd+q", mode="live")
    assert result.status == "cancelled"
    assert screen.executed == [] and len(seen) == 1 and "fecha" in seen[0]
    # The same shortcut in Simular never asks and never runs.
    agent2, screen2, _ = make(settings, confirm_callback=lambda reason: (_ for _ in ()).throw(AssertionError("não perguntar")))
    result2 = agent2.run("pressione cmd+q", mode="dry_run")
    assert result2.status == "done" and screen2.executed == []


def test_model_simulation_previews_first_batch_then_stops(settings):
    replies = [{"say": "Vou clicar.", "actions": [click(500, 250)], "done": False}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("clique no botão do meio", mode="dry_run")
    assert result.status == "done" and result.source == "model"
    assert len(planner.calls) == 1 and screen.executed == []
    assert result.actions[0]["status"] == "simulated"
    assert result.actions[0]["sx"] == 756.0 and result.actions[0]["sy"] == 245.5
    assert result.say.startswith("Simulação do próximo passo:")
    assert result.timings["capture_ms"] >= 0


def test_model_live_executes_batches_until_done(settings):
    replies = [
        {"say": "Abrindo.", "actions": [click(500, 500), {"type": "type", "text": "olá"}, {"type": "press", "keys": ["cmd", "l"]}], "done": False},
        {"say": "Pronto, tudo feito.", "actions": [], "done": True},
    ]
    agent, screen, planner = make(settings, replies)
    result = agent.run("faça a tarefa", mode="live")
    assert result.status == "done" and result.say == "Pronto, tudo feito."
    assert result.steps == 2 and result.timings["model_calls"] == 2
    assert [a["type"] for a in screen.executed] == ["click", "type", "press"]
    assert screen.executed[0]["x"] == 756.0 and screen.executed[0]["y"] == 491.0
    assert screen.executed[1]["text"] == "olá"
    assert screen.executed[2]["keys"] == ["cmd", "l"]
    assert "[passo 1]" in planner.calls[1]["history"][0]
    assert len([e for e in result.events if e["type"] == "say"]) == 1


def test_invalid_json_gets_one_repair_attempt(settings):
    replies = ["não é json", {"say": "Agora sim.", "actions": [click(100, 100)], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("clique ali", mode="live")
    assert result.status == "done"
    assert result.steps == 1 and result.timings["model_calls"] == 2
    assert planner.calls[0]["last_error"] == "" and "JSON" in planner.calls[1]["last_error"]
    assert len(screen.executed) == 1
    assert any(e["type"] == "info" for e in result.events)


def test_two_invalid_json_answers_end_with_a_clear_error(settings):
    agent, screen, planner = make(settings, ["nada", {"actions": "errado"}])
    result = agent.run("clique ali", mode="live")
    assert result.status == "error" and "plano inválido" in result.error.lower()
    assert result.timings["model_calls"] == 2 and screen.executed == []


def test_empty_actions_without_done_is_retried_as_invalid(settings):
    replies = [{"say": "hm", "actions": [], "done": False}, {"say": "Achei.", "actions": [click(10, 10)], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("clique no canto", mode="live")
    assert result.status == "done"
    assert "vazio" in planner.calls[1]["last_error"]
    assert len(screen.executed) == 1


def test_planner_failure_is_reported_not_raised(settings):
    agent, screen, _ = make(settings, [PlannerError("sem conexão com o provedor")])
    result = agent.run("faça algo", mode="live")
    assert result.status == "error" and "sem conexão" in result.error
    assert result.events[-1]["type"] == "result"
    assert result.say == ""


def test_question_returns_needs_user(settings):
    replies = [{"say": "", "actions": [], "question": "Qual arquivo você quer abrir?", "done": False}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("abra o arquivo", mode="live")
    assert result.status == "needs_user" and result.say == "Qual arquivo você quer abrir?"
    assert planner.calls and screen.executed == []


def test_max_steps_stops_the_loop(settings):
    replies = [{"actions": [click(10, 10)], "done": False}]
    agent, screen, _ = make(settings, replies)
    result = agent.run("nunca termina", mode="live", max_steps=1)
    assert result.status == "max_steps" and result.steps == 1 and len(screen.executed) == 1
    assert "Parei depois de 1 passos" in result.say


def test_done_with_last_action_finishes_without_extra_call(settings):
    replies = [{"say": "Feito!", "actions": [click(50, 50)], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("clique e termine", mode="live")
    assert result.status == "done" and result.say == "Feito!"
    assert len(planner.calls) == 1 and len(screen.executed) == 1


def test_open_action_uses_open_target_not_native(settings):
    replies = [{"say": "Abrindo o Safari.", "actions": [{"type": "open", "target": "Safari"}], "done": True}]
    agent, screen, _ = make(settings, replies)
    result = agent.run("abra o navegador Safari", mode="live")
    assert result.status == "done" and screen.opened == ["Safari"] and screen.executed == []


def test_plain_answer_needs_no_capture_or_action(settings):
    replies = [{"say": "Está tudo certo.", "actions": [], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("como está?", mode="live")
    assert result.status == "done" and result.say == "Está tudo certo."
    assert screen.captures == 1 and screen.executed == []


def test_risky_task_asks_first_and_runs_only_after_yes(settings):
    replies = [
        {"say": "", "actions": [click(100, 100)], "done": True},
    ]
    reasons = []
    agent, screen, planner = make(settings, replies, confirm_callback=lambda reason: reasons.append(reason) or True)
    result = agent.run("envie uma mensagem para a Maria", mode="live")
    assert result.status == "done" and len(reasons) == 1 and "envie" in reasons[0].lower()
    assert len(screen.executed) == 1
    assert any(e["type"] == "confirmation" for e in result.events)


def test_risky_task_is_cancelled_on_no(settings):
    replies = [{"say": "", "actions": [click(100, 100)], "done": True}]
    agent, screen, _ = make(settings, replies, confirm_callback=lambda reason: False)
    result = agent.run("apague este arquivo", mode="live")
    assert result.status == "cancelled" and "não executei" in result.say.lower()
    assert screen.executed == []


def test_needs_confirmation_without_callback_stops_before_acting(settings):
    replies = [{"say": "", "actions": [click(100, 100)], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run("envie uma mensagem", mode="live")
    assert result.status == "needs_confirmation"
    assert result.pending_reason and screen.executed == []
    assert len(planner.calls) == 1


def test_model_can_ask_confirmation_before_naming_actions(settings):
    replies = [
        {"say": "", "actions": [], "need_confirmation": "Posso clicar em enviar?", "done": False},
        {"say": "Enviado.", "actions": [click(200, 300)], "done": True},
    ]
    seen = []
    agent, screen, planner = make(settings, replies, confirm_callback=lambda reason: seen.append(reason) or True)
    result = agent.run("mande a mensagem", mode="live")
    assert result.status == "done" and seen == ["Posso clicar em enviar?"]
    assert planner.calls[1]["confirmed_notes"] == ["Posso clicar em enviar?"]
    assert len(screen.executed) == 1


def test_model_confirmation_can_be_denied(settings):
    replies = [{"say": "", "actions": [], "need_confirmation": "Posso continuar?", "done": False}]
    agent, screen, planner = make(settings, replies, confirm_callback=lambda reason: False)
    result = agent.run("tarefa normal", mode="live")
    assert result.status == "cancelled" and len(planner.calls) == 1 and screen.executed == []


def test_simulation_never_asks_confirmation(settings):
    replies = [{"say": "", "actions": [click(100, 100)], "need_confirmation": "Confirma?", "done": True}]
    agent, screen, _ = make(settings, replies, confirm_callback=lambda reason: (_ for _ in ()).throw(AssertionError("não perguntar")))
    result = agent.run("apague tudo", mode="dry_run")
    assert result.status == "done" and screen.executed == []


class TakeoverScreen(FakeScreen):
    """The cursor shifts once, then stays still: an idle nudge, not someone using the mouse."""

    def run_native(self, actions):
        result = super().run_native(actions)
        self.cursor_position = (1200.0, 700.0)
        return result


class MovingTakeoverScreen(FakeScreen):
    """The cursor keeps moving while the next step is being checked: active use."""

    def __init__(self, settings):
        super().__init__(settings)
        self._moving = False
        self._samples_after_move = 0

    def run_native(self, actions):
        result = super().run_native(actions)
        self._moving = True
        self._samples_after_move = 0
        return result

    def cursor(self):
        if not self._moving:
            return super().cursor()
        self._samples_after_move += 1
        if self._samples_after_move == 1:
            return (1200.0, 700.0)
        return (1236.0, 742.0)


def test_idle_cursor_shift_does_not_pause_the_task(settings):
    replies = [{"actions": [click(100, 100)], "done": False}, {"actions": [click(200, 200)], "done": True}]
    screen = TakeoverScreen(settings)
    agent, _, planner = make(settings, replies, screen=screen)
    result = agent.run("clique duas vezes em lugares diferentes", mode="live")
    assert result.status == "done"
    assert len(screen.executed) == 2 and len(planner.calls) == 2
    assert not any(e["type"] == "takeover" for e in result.events)


def test_actively_moving_mouse_pauses_before_the_next_step(settings):
    replies = [{"actions": [click(100, 100)], "done": False}, {"actions": [click(200, 200)], "done": True}]
    screen = MovingTakeoverScreen(settings)
    agent, _, planner = make(settings, replies, screen=screen)
    result = agent.run("clique duas vezes em lugares diferentes", mode="live")
    assert result.status == "paused_takeover"
    assert len(screen.executed) == 1 and len(planner.calls) == 1
    assert result.say.startswith("O mouse mudou de lugar")
    assert any(e["type"] == "takeover" for e in result.events)


def test_strict_move_mode_pauses_on_any_cursor_shift(settings):
    import dataclasses

    strict = dataclasses.replace(settings, takeover="move")
    replies = [{"actions": [click(100, 100)], "done": False}, {"actions": [click(200, 200)], "done": True}]
    screen = TakeoverScreen(strict)
    agent, _, planner = make(strict, replies, screen=screen)
    result = agent.run("clique duas vezes em lugares diferentes", mode="live")
    assert result.status == "paused_takeover"
    assert len(screen.executed) == 1 and len(planner.calls) == 1


def test_takeover_off_never_pauses_for_the_mouse(settings):
    import dataclasses

    relaxed = dataclasses.replace(settings, takeover="off")
    replies = [{"actions": [click(100, 100)], "done": False}, {"actions": [click(200, 200)], "done": True}]
    screen = MovingTakeoverScreen(relaxed)
    agent, _, planner = make(relaxed, replies, screen=screen)
    result = agent.run("clique duas vezes em lugares diferentes", mode="live")
    assert result.status == "done"
    assert len(screen.executed) == 2 and len(planner.calls) == 2


def test_stop_during_settle_ends_at_once_without_another_model_call(settings):
    import dataclasses
    import time

    replies = [
        {"say": "Vou clicar.", "actions": [click(500, 250)], "done": False},
        {"say": "não deveria chegar aqui", "actions": [click(600, 250)], "done": True},
    ]
    stop = threading.Event()
    slow = dataclasses.replace(settings, settle_ms=2000)
    agent, screen, planner = make(slow, replies, stop_event=stop)
    outcome = {}

    def run():
        outcome["result"] = agent.run("clique no botão do meio", mode="live")

    thread = threading.Thread(target=run)
    started = time.perf_counter()
    thread.start()
    deadline = time.perf_counter() + 2.0
    while len(screen.executed) == 0 and time.perf_counter() < deadline:
        time.sleep(0.01)
    stop.set()
    thread.join(timeout=2.0)
    elapsed = time.perf_counter() - started
    result = outcome["result"]
    assert not thread.is_alive()
    assert result.status == "stopped" and len(planner.calls) == 1
    assert elapsed < 1.2 and result.timings["settle_ms"] < 1200
    assert len(screen.executed) == 1


def test_pre_stopped_task_does_nothing(settings):
    stop = threading.Event()
    stop.set()
    agent, screen, planner = make(settings, [{"actions": [click(10, 10)], "done": True}], stop_event=stop)
    result = agent.run("role para baixo", mode="live")
    assert result.status == "stopped" and screen.executed == [] and planner.calls == []


def test_bad_inputs_are_handled_plainly(settings):
    agent, screen, planner = make(settings)
    empty = agent.run("   ", mode="live")
    assert empty.status == "error" and "Escreva" in empty.error
    too_long = agent.run("x" * 2001, mode="live")
    assert too_long.status == "error" and "longa demais" in too_long.error
    assert planner.calls == [] and screen.executed == []


def test_empty_batches_never_happen_and_fake_screen_takes_cursor(settings):
    replies = [{"actions": [click(100, 100)], "done": False}, {"say": "Fim.", "actions": [], "done": True}]
    agent, screen, _ = make(settings, replies)
    result = agent.run("clique", mode="live")
    assert result.status == "done"
    # FakeScreen moved the cursor to the click point, which matches the agent's expectation.
    assert screen.cursor_position == (151.2, 98.2)


AX_ELEMENTS = [
    {"id": 1, "role": "StaticText", "name": "Cliques: 0", "value": "", "enabled": True, "pressable": False},
    {"id": 2, "role": "TextField", "name": "Digite algo aqui...", "value": "", "enabled": True, "pressable": False, "field": True, "focused": False},
    {"id": 3, "role": "Button", "name": "Clique aqui", "value": "", "enabled": True, "pressable": True},
    {"id": 4, "role": "Button", "name": "Finalizar compra", "value": "", "enabled": True, "pressable": True},
    {"id": 5, "role": "Button", "name": "Pagar agora", "value": "", "enabled": True, "pressable": True},
    {"id": 6, "role": "Button", "name": "Indisponível", "value": "", "enabled": False, "pressable": True},
]


def test_elements_step_plans_from_text_and_skips_the_screenshot(settings):
    replies = [
        {"say": "Vou clicar e digitar.", "actions": [
            {"type": "ax_press", "id": 3}, {"type": "ax_focus", "id": 2}, {"type": "type", "text": "oi"},
        ], "done": False},
        {"say": "Pronto.", "actions": [], "done": True},
    ]
    screen = FakeScreen(settings, elements=AX_ELEMENTS)
    planner = RecordingPlanner(replies)
    agent = Agent(screen, planner, settings)
    result = agent.run("clique no botão e digite oi no campo", mode="live")
    assert result.status == "done" and result.say == "Pronto."
    assert screen.captures == 0  # no photo was taken at all
    assert screen.ax_actions == [
        {"type": "ax_press", "id": 3, "name": "Clique aqui"},
        {"type": "ax_focus", "id": 2, "name": "Digite algo aqui..."},
    ]
    assert screen.executed == [{"type": "type", "text": "oi"}]
    first = planner.calls[0]
    assert first["frame"] is None and first["elements"] == AX_ELEMENTS
    assert first["window"] == "Janela de teste" and first["app_name"] == "App de teste"
    assert planner.calls[1]["elements"] == AX_ELEMENTS
    t = result.timings
    assert t["elements_steps"] == 2 and t["capture_ms"] == 0 and t["ax_ms"] >= 0
    assert [s["source"] for s in t["steps"]] == ["elements", "elements"]
    assert result.actions[0]["type"] == "ax_press" and result.actions[0]["label"] == "Clique aqui"
    assert result.actions[1]["type"] == "ax_focus" and result.actions[1]["label"] == "Digite algo aqui..."
    details = [e["detail"] for e in result.events if e["type"] == "action"]
    assert any("Pressionar o botão “Clique aqui”" in d for d in details)
    assert any("Focar o campo “Digite algo aqui...”" in d for d in details)
    assert any(e["type"] == "plan" and e.get("data", {}).get("via") == "elements" for e in result.events)


def test_without_usable_elements_it_falls_back_to_the_screenshot(settings):
    replies = [{"say": "Vou clicar.", "actions": [click(500, 250)], "done": False}, {"say": "Pronto.", "actions": [], "done": True}]
    for elements in ([], [{"id": 1, "role": "StaticText", "name": "Só um aviso", "value": "", "enabled": True, "pressable": False}]):
        screen = FakeScreen(settings, elements=elements)
        planner = RecordingPlanner(replies)
        agent = Agent(screen, planner, settings)
        result = agent.run("clique no meio", mode="live")
        assert result.status == "done"
        assert screen.captures == 2 and len(screen.executed) == 1
        assert screen.executed[0]["type"] == "click" and screen.executed[0]["x"] == 756.0
        assert planner.calls[0]["frame"] is not None and planner.calls[0]["elements"] is None
        assert result.timings["elements_steps"] == 0 and result.timings["capture_ms"] > 0
        assert [s["source"] for s in result.timings["steps"]] == ["vision", "vision"]


def test_ax_mode_off_or_vision_never_uses_elements(settings):
    import dataclasses

    replies = [{"say": "", "actions": [click(500, 250)], "done": False}, {"say": "Pronto.", "actions": [], "done": True}]
    for mode in ("off", "vision"):
        local = dataclasses.replace(settings, ax_mode=mode)
        screen = FakeScreen(local, elements=AX_ELEMENTS)
        planner = RecordingPlanner(replies)
        agent = Agent(screen, planner, local)
        result = agent.run("clique no meio", mode="live")
        assert result.status == "done" and screen.captures == 2 and screen.ax_actions == []
        assert planner.calls[0]["elements"] is None and result.timings["elements_steps"] == 0
        assert result.timings["ax_ms"] == 0


def test_a_dangerous_button_asks_for_confirmation_even_when_the_task_sounds_harmless(settings):
    replies = [{"say": "", "actions": [{"type": "ax_press", "id": 4}], "done": True}]
    screen = FakeScreen(settings, elements=AX_ELEMENTS)
    planner = RecordingPlanner(replies)
    result = Agent(screen, planner, settings).run("clique no botão laranja", mode="live")
    assert result.status == "needs_confirmation" and screen.ax_actions == []
    assert "Finalizar compra" in result.pending_reason and "confirmar" not in result.pending_reason.lower().replace("confirme", "")
    assert len(planner.calls) == 1

    seen = []
    screen = FakeScreen(settings, elements=AX_ELEMENTS)
    replies = [{"say": "", "actions": [{"type": "ax_press", "id": 5}], "done": True}]
    ok = Agent(screen, RecordingPlanner(replies), settings, confirm_callback=lambda reason: seen.append(reason) or True)
    result = ok.run("clique no botão laranja", mode="live")
    assert result.status == "done" and screen.ax_actions == [{"type": "ax_press", "id": 5, "name": "Pagar agora"}]
    assert len(seen) == 1 and "Pagar agora" in seen[0]

    replies = [{"say": "", "actions": [{"type": "ax_press", "id": 4}], "done": True}]
    denied = Agent(FakeScreen(settings, elements=AX_ELEMENTS), RecordingPlanner(replies), settings, confirm_callback=lambda reason: False)
    result = denied.run("clique no botão laranja", mode="live")
    assert result.status == "cancelled" and result.say.startswith("Não executei nada")


def test_simulation_never_asks_confirmation_for_a_dangerous_button(settings):
    replies = [{"say": "Simulado.", "actions": [{"type": "ax_press", "id": 4}], "done": True}]
    screen = FakeScreen(settings, elements=AX_ELEMENTS)
    agent = Agent(screen, RecordingPlanner(replies), settings, confirm_callback=lambda reason: (_ for _ in ()).throw(AssertionError("não perguntar")))
    result = agent.run("clique no botão laranja", mode="dry_run")
    assert result.status == "done" and screen.ax_actions == [] and result.actions[0]["status"] == "simulated"


def test_unknown_or_wrong_ids_are_rejected_and_the_model_gets_one_correction(settings):
    bad_plans = [
        ([{"type": "ax_press", "id": 99}], "id 99"),
        ([{"type": "ax_press", "id": 2}], "não aceita ax_press"),
        ([{"type": "ax_focus", "id": 3}], "não é um campo de texto"),
        ([{"type": "ax_press", "id": 6}], "desabilitado"),
        ([click(500, 250)], "sem foto neste passo"),
        ([{"type": "ax_press", "id": True}], "número inteiro"),
        ([{"type": "drag", "x": 1, "y": 1, "x2": 5, "y2": 5}], "sem foto neste passo"),
    ]
    for actions, expected in bad_plans:
        replies = [{"say": "", "actions": actions, "done": True}, {"say": "Fim.", "actions": [], "done": True}]
        screen = FakeScreen(settings, elements=AX_ELEMENTS)
        planner = RecordingPlanner(replies)
        result = Agent(screen, planner, settings).run("faça o que foi pedido sem palavra de risco", mode="live")
        assert result.status == "done" and expected in planner.calls[1]["last_error"], (actions, planner.calls[1]["last_error"])
        assert result.steps == 1 and expected in planner.calls[1]["last_error"]
        assert screen.ax_actions == [] and screen.executed == []


def test_two_invalid_plans_end_with_a_clear_error(settings):
    replies = [{"type": "ax_press", "id": 99}, {"type": "ax_press", "id": 98}]
    screen = FakeScreen(settings, elements=AX_ELEMENTS)
    agent = Agent(screen, RecordingPlanner(replies), settings)
    result = agent.run("clique no botão sem palavra de risco", mode="live")
    assert result.status == "error" and "plano inválido" in result.error and screen.ax_actions == []


def test_ax_actions_are_not_valid_without_an_element_list(settings):
    replies = [
        {"say": "", "actions": [{"type": "ax_press", "id": 1}], "done": True},
        {"say": "Fim.", "actions": [], "done": True},
    ]
    screen = FakeScreen(settings)  # no elements: vision step
    planner = RecordingPlanner(replies)
    agent = Agent(screen, planner, settings)
    result = agent.run("clique em algo sem palavra de risco", mode="live")
    assert result.status == "done" and screen.captures == 1 and screen.ax_actions == []
    assert "não há lista de elementos" in planner.calls[1]["last_error"]


def test_ax_failure_is_reported_without_retrying_the_action(settings):
    from skydive.screen import PlanExecutionError

    class FailingAx(FakeScreen):
        def ax_act(self, kind, element_id):
            self.ax_actions.append({"type": f"ax_{kind}", "id": element_id})
            raise PlanExecutionError("O macOS recusou a ação.")

    replies = [{"say": "", "actions": [{"type": "ax_press", "id": 3}], "done": True}]
    screen = FailingAx(settings, elements=AX_ELEMENTS)
    agent = Agent(screen, RecordingPlanner(replies), settings)
    result = agent.run("clique no botão sem palavra de risco", mode="live")
    assert result.status == "error" and "recusou" in result.error
    assert screen.ax_actions == [{"type": "ax_press", "id": 3}]
    assert result.actions[0]["status"] == "error"


def test_context_goes_only_to_the_planner_and_not_to_safety_or_fastpath(settings):
    replies = [{"say": "Feito.", "actions": [], "done": True}]
    agent, screen, planner = make(settings, replies)
    result = agent.run(
        "quero o aplicativo", mode="dry_run",
        context="Pessoa: abra o ChatGPT\nSkydive: abri o site chatgpt.com no Chrome",
    )
    assert result.status == "done"
    sent = planner.calls[0]["task"]
    assert sent.startswith("CONVERSA RECENTE") and "[NOVA MENSAGEM DA PESSOA" in sent
    assert sent.rstrip().endswith("quero o aplicativo")
    assert result.task == "quero o aplicativo"

    # A shortcut still matches the raw message even when the app sends conversation context.
    shortcut_agent, shortcut_screen, shortcut_planner = make(settings, [])
    shortcut = shortcut_agent.run("role para baixo", mode="dry_run", context="Pessoa: abra o Safari\nSkydive: abri")
    assert shortcut.status == "done" and shortcut.timings["fast_path"] is True
    assert shortcut_planner.calls == []


def test_open_a_shortcut_with_context_never_adds_risk_from_old_turns(settings):
    # The old turn mentions "apague"; the new request is a harmless bare Enter press.
    replies = [{"say": "Pressionei Enter.", "actions": [{"type": "press", "keys": ["return"]}], "done": True}]
    agent, _screen, _planner = make(settings, replies)
    result = agent.run("pressione enter", mode="live", context="Pessoa: apague tudo\nSkydive: não posso fazer isso")
    assert result.status == "done"
