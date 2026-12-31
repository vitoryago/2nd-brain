from __future__ import annotations

from skydive.agent import Agent
from skydive.screen import FakeScreen
from skydive.verifier import Verdict

from conftest import RecordingPlanner


class FakeVerifier:
    """Deterministic stand-in for the OpenRouter decision model."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def verify(self, task, actions, observation, proposed="", frame=None):
        self.calls.append({
            "task": task, "actions": [dict(a) for a in actions],
            "observation": dict(observation), "proposed": proposed, "frame": frame,
        })
        if not self.answers:
            return Verdict(model="fake-verifier", error="roteiro acabou")
        item = self.answers.pop(0)
        goal, needs = item[0], item[1]
        requires = item[2] if len(item) > 2 else 0.95
        if goal is None:
            return Verdict(model="fake-verifier", error="verificador indisponível")
        return Verdict(
            goal_probability=goal, needs_user_probability=needs, requires_action_probability=requires,
            model="fake-verifier", latency_ms=12.0, cost=0.00001, threshold=0.8,
        )


def _agent(settings, replies, verifier, mode="live", screen=None):
    screen = screen or FakeScreen(settings)
    planner = RecordingPlanner(replies)
    agent = Agent(screen, planner, settings, verifier=verifier)
    return agent, screen, planner


def test_model_final_action_gets_probabilistic_check(settings):
    fake = FakeVerifier((0.97, 0.03))
    agent, screen, planner = _agent(settings, [
        {"say": "Pronto, abri o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": True},
    ], fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")  # not a fast shortcut phrase
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (97% de confiança)."
    assert result.confidence == 0.97
    assert result.verification["goal_achieved"] is True and result.verification["model"] == "fake-verifier"
    assert result.timings["verifier_calls"] == 1 and result.timings["verifier_ms"] >= 0
    assert len(planner.calls) == 1 and screen.opened == ["ChatGPT"]
    assert fake.calls[0]["observation"]["frontmost"] == "ChatGPT"
    assert any(e["type"] == "verification" for e in result.events)


def test_redundant_question_after_success_is_suppressed(settings):
    fake = FakeVerifier((0.99, 0.02))
    replies = [
        {"say": "Vou abrir o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}, {"type": "wait", "ms": 50}], "done": False},
        {"say": "O aplicativo ChatGPT está instalado no seu Mac? Se sim, posso tentar abrir de novo!",
         "actions": [], "done": False, "question": "O aplicativo ChatGPT está instalado no seu Mac?"},
    ]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.confidence == 0.99
    assert "?" not in result.say and "instalado" not in result.say
    assert result.say == "Pronto, abri o ChatGPT (99% de confiança)."
    assert len(planner.calls) == 2
    assert fake.calls[0]["proposed"].startswith("O aplicativo ChatGPT está instalado")


def test_open_only_batch_finishes_as_soon_as_verifier_confirms(settings):
    fake = FakeVerifier((0.99, 0.02))
    replies = [{"say": "Vou abrir o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": False}]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (99% de confiança)."
    assert len(planner.calls) == 1 and screen.opened == ["ChatGPT"] and result.confidence == 0.99
    assert fake.calls[0]["proposed"] == "Pronto, abri o ChatGPT."


def test_question_like_success_message_is_replaced_by_short_confirmation(settings):
    fake = FakeVerifier((0.98, 0.02))
    replies = [
        {"say": "Pronto, o ChatGPT está aberto. Quer que eu faça mais alguma coisa?",
         "actions": [{"type": "open", "target": "ChatGPT"}], "done": True},
    ]
    agent, _screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (98% de confiança)."
    assert len(planner.calls) == 1 and result.confidence == 0.98


def test_wrong_done_is_not_accepted_and_planner_tries_again(settings):
    fake = FakeVerifier((0.22, 0.15), (0.96, 0.03))
    replies = [
        {"say": "Pronto, abri o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": True},
        {"say": "Pronto, abri o ChatGPT.", "actions": [], "done": True},
    ]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (96% de confiança)."
    assert result.confidence == 0.96 and len(planner.calls) == 2 and len(fake.calls) == 2
    assert any("NÃO confirma" in line for line in planner.calls[1]["history"])
    assert len(screen.executed) == 0  # the second reply only answered; Chat was opened once via open_target


def test_planner_question_is_skipped_when_verifier_says_it_is_not_needed(settings):
    fake = FakeVerifier((0.30, 0.10), (0.97, 0.02))
    replies = [
        {"say": "", "actions": [], "question": "O aplicativo ChatGPT está instalado no seu Mac?", "done": False},
        {"say": "Pronto, abri o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": True},
    ]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (97% de confiança)."
    assert len(planner.calls) == 2 and screen.opened == ["ChatGPT"]
    assert any("pergunta adiada" in line for line in planner.calls[1]["history"])


def test_genuine_question_still_reaches_the_person(settings):
    fake = FakeVerifier((0.02, 0.96))
    replies = [{"say": "", "actions": [], "question": "Qual arquivo você quer abrir?", "done": False}]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("abra o arquivo", mode="live")
    assert result.status == "needs_user" and result.say == "Qual arquivo você quer abrir?"
    assert len(planner.calls) == 1 and len(fake.calls) == 1 and screen.executed == []


def test_question_is_skipped_when_goal_is_already_confirmed(settings):
    fake = FakeVerifier((0.95, 0.04))
    replies = [{"say": "", "actions": [], "question": "Você já está com o ChatGPT aberto?", "done": False}]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.confidence == 0.95
    assert "?" not in result.say and len(planner.calls) == 1


def test_unavailable_verifier_falls_back_to_normal_flow(settings):
    fake = FakeVerifier((None, None))
    replies = [{"say": "Pronto, abri o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": True}]
    agent, _screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT."
    assert result.confidence is None and result.verification["answered"] is False
    assert len(planner.calls) == 1


def test_general_question_keeps_answer_even_without_actions(settings):
    fake = FakeVerifier((0.2, 0.1, 0.02))
    replies = [{"say": "Está tudo certo.", "actions": [], "done": True}]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("como está?", mode="live")
    assert result.status == "done" and result.say == "Está tudo certo."
    assert result.confidence is None and result.verification["requires_action"] is False
    assert len(fake.calls) == 1 and len(planner.calls) == 1


def test_answer_without_action_is_not_trusted_when_computer_action_is_requested(settings):
    fake = FakeVerifier((0.30, 0.05, 0.96), (0.98, 0.02, 0.98))
    replies = [
        {"say": "O ChatGPT já está aberto no Chrome.", "actions": [], "done": True},
        {"say": "Pronto, abri o ChatGPT.", "actions": [{"type": "open", "target": "ChatGPT"}], "done": True},
    ]
    agent, screen, planner = _agent(settings, replies, fake)
    result = agent.run("pode abrir o ChatGPT pra mim?", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT (98% de confiança)."
    assert len(planner.calls) == 2 and screen.opened == ["ChatGPT"] and result.confidence == 0.98
    assert any("NÃO confirma" in line for line in planner.calls[1]["history"])


def test_fast_open_confirms_observed_app_and_records_probability(settings):
    fake = FakeVerifier((0.98, 0.01))
    agent, screen, planner = _agent(settings, [], fake)
    result = agent.run("Abre pra mim o chatGPT, o aplicativo.", mode="live")
    assert result.status == "done" and result.source == "fast"
    assert result.say == "Pronto, abri o ChatGPT (98% de confiança)." and screen.opened == ["ChatGPT"]
    assert result.confidence == 0.98 and result.timings["fast_path"] is True and planner.calls == []
    assert fake.calls[0]["observation"]["frontmost"] == "ChatGPT"
    assert "chatgpt" in fake.calls[0]["task"].lower()


def test_fast_open_without_verifier_uses_direct_observation_confidence(settings):
    screen = FakeScreen(settings)
    agent = Agent(screen, RecordingPlanner([]), settings, verifier=None)
    agent.verifier = None  # explicit: no decision model at all
    result = agent.run("Abre pra mim o chatGPT, o aplicativo.", mode="live")
    assert result.status == "done" and result.say == "Pronto, abri o ChatGPT."
    assert result.confidence == 1.0 and result.verification["source"] == "deterministic"


def test_fast_open_reports_failure_when_app_cannot_be_opened(settings):
    screen = FakeScreen(settings)
    screen.open_fails = True
    agent = Agent(screen, RecordingPlanner([]), settings, verifier=None)
    agent.verifier = None
    result = agent.run("Abre pra mim o chatGPT, o aplicativo.", mode="live")
    assert result.status == "error" and "Não consegui abrir" in result.error
    assert result.say == "" and result.confidence is None


class StaleAccessibilityScreen(FakeScreen):
    """The helper's AX scan still shows the previous app just after a switch (NSWorkspace lag)."""

    def accessibility(self):
        return {
            "ok": True, "app": "Google Chrome", "window": "Chrome - antigo",
            "elements": [{"id": 1, "role": "Button", "name": "Old button", "pressable": True}],
        }


def test_stale_accessibility_from_previous_app_is_not_fed_to_verifier(settings):
    fake = FakeVerifier((0.98, 0.02))
    screen = StaleAccessibilityScreen(settings)
    agent, screen, planner = _agent(settings, [], fake, screen=screen)
    result = agent.run("Abre pra mim o chatGPT, o aplicativo.", mode="live")
    assert result.status == "done" and result.confidence == 0.98
    observation = fake.calls[0]["observation"]
    assert observation["frontmost"] == "ChatGPT" and observation["app"] == "" and observation["elements"] == []
    assert fake.calls[0]["frame"] is None  # open-only verification trusts the live frontmost app
