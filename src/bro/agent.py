"""The Bro loop: observe, plan, confirm if needed, act, verify."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from .fastpath import describe_action, match_fast, plan_labels
from .models import AgentResult, Frame, Plan
from .planner import PlannerError, PlannerReply, usable_elements
from .safety import PlanError, confirmation_reason, parse_json_object, plan_from_data
from .screen import (
    FakeScreen,
    PlanExecutionError,
    ScreenError,
    _fold_app_name,
    to_native_actions,
)
from .screen_factory import build_screen
from .config import Settings
from .verifier import Verdict, build_verifier, summarize_observation

EventCallback = Callable[[dict[str, Any]], None]
FrameCallback = Callable[[bytes], None]
ConfirmCallback = Callable[[str], bool]
SpeakCallback = Callable[[str], None]

TERMINAL_STATUSES = {"done", "error", "cancelled", "stopped", "needs_confirmation", "needs_user", "max_steps", "paused_takeover"}
COORD_KEYS = {
    "click": (("x", "y"),),
    "move": (("x", "y"),),
    "drag": (("x", "y"), ("x2", "y2")),
}

_UNCERTAIN_MARKERS = (
    "?", "não consegui", "nao consegui", "não foi possível", "nao foi possivel", "não está instalado",
    "nao esta instalado", "não sei", "nao sei", "desculp", "parece que", "verifique se", "confirme se",
    "se sim", "se não", "se nao", "você prefere", "voce prefere", "posso tentar", "quer que eu",
    "deseja que eu", "me diga", "me confirme", "pode me confirmar", "está instalado", "esta instalado",
    "vou abrir", "vou tentar", "vou carregar", "vou fazer", "abrindo", "carregando", "tentando",
)


def _message_is_uncertain(text: str) -> bool:
    """True for questions, apologies or doubts: messages that should not be sent after a confirmed win."""

    folded = (text or "").strip().lower()
    if not folded:
        return True
    return any(marker in folded for marker in _UNCERTAIN_MARKERS)


def _opened_say(targets: list[str]) -> str:
    """Short confirmation after an app or site was opened and seen in front."""

    names: list[str] = []
    for target in targets:
        target = str(target or "").strip()
        if not target:
            continue
        if target.startswith(("http://", "https://")):
            names.append("o site")
            continue
        base = target.rstrip("/").split("/")[-1]
        if base.lower().endswith(".app"):
            base = base[:-4]
        if base:
            names.append(base)
    if not names:
        return "Pronto."
    if len(names) == 1:
        name = names[0]
        if name == "o site":
            return "Pronto, abri o site."
        if name.lower() in {"calculadora", "calculadora do mac"}:
            return "Pronto, abri a calculadora."
        return f"Pronto, abri o {name}."
    parts = [f"o {name}" if name != "o site" else name for name in names]
    return "Pronto, abri " + ", ".join(parts[:-1]) + f" e {parts[-1]}."


def status_title(status: str, mode: str) -> str:
    if status == "done":
        return "Simulação concluída" if mode == "dry_run" else "Concluído"
    return {
        "error": "Não deu para continuar",
        "cancelled": "Cancelado",
        "stopped": "Parado",
        "needs_confirmation": "Aguardando confirmação",
        "needs_user": "Preciso de uma resposta",
        "max_steps": "Parei no limite de passos",
        "paused_takeover": "Você assumiu o controle",
    }.get(status, "Fim da tarefa")


class Agent:
    """Runs one task. Create one Agent per task; nothing is kept between tasks."""

    def __init__(
        self,
        screen: Any,
        planner: Any,
        settings: Settings,
        on_event: EventCallback | None = None,
        on_frame: FrameCallback | None = None,
        stop_event: threading.Event | None = None,
        confirm_callback: ConfirmCallback | None = None,
        speaker: SpeakCallback | None = None,
        verifier: Any | None = None,
    ) -> None:
        self.screen = screen
        self.planner = planner
        self.settings = settings
        self.on_event = on_event
        self.on_frame = on_frame
        self.stop_event = stop_event or threading.Event()
        self.confirm_callback = confirm_callback
        self.speaker = speaker
        self.verifier = build_verifier(settings) if verifier is None else verifier
        self._info: dict[str, Any] | None = None
        self._started = 0.0
        self._result: AgentResult | None = None
        self._timings: dict[str, Any] = {}
        self._spoken = False

    # ---------------------------------------------------------------- utilities
    def _emit(self, kind: str, message: str, detail: str = "", data: dict[str, Any] | None = None) -> None:
        event: dict[str, Any] = {
            "type": kind,
            "message": message,
            "detail": detail,
            "elapsed_ms": round((time.perf_counter() - self._started) * 1000.0, 1),
        }
        if data:
            event["data"] = data
        if self._result is not None:
            self._result.events.append(event)
        if self.on_event:
            try:
                self.on_event(event)
            except Exception:
                # A UI callback must never break the desktop task.
                pass

    def _screen_info(self) -> dict[str, Any]:
        if self._info is None:
            self._info = self.screen.doctor()
        return self._info

    def _capture(self, result: AgentResult) -> Frame | None:
        try:
            frame = self.screen.capture()
        except ScreenError as exc:
            result.status = "error"
            result.error = str(exc)
            self._emit("error", "Não consegui ver a tela", str(exc))
            return None
        self._timings["capture_ms"] += frame.capture_ms
        if self.on_frame:
            try:
                self.on_frame(frame.jpeg)
            except Exception:
                pass
        return frame

    # ---------------------------------------------------------------- verification
    def _observe(self, result: AgentResult) -> dict[str, Any]:
        """Read what the computer actually shows right now (front app, window and controls)."""

        observation: dict[str, Any] = {
            "frontmost": "", "app": "", "window": "", "elements": [], "frame": None, "stale_ax": False,
        }
        front = getattr(self.screen, "frontmost", None)
        if callable(front):
            try:
                observation["frontmost"] = str(front() or "")
            except Exception:
                pass
        read_ax = getattr(self.screen, "accessibility", None)
        if self.settings.ax_mode != "off" and callable(read_ax):
            try:
                info = read_ax()
                if isinstance(info, dict) and info.get("ok"):
                    observation["app"] = str(info.get("app") or "")
                    observation["window"] = str(info.get("window") or "")
                    observation["elements"] = list(info.get("elements") or [])
            except Exception:
                pass
        # The native helper reads the front app through NSWorkspace, which can lag for a moment
        # after an app switch. lsappinfo above is live, so when the two disagree the AX list is
        # from the previous app and must not be shown to the verifier as the current screen.
        front_folded = _fold_app_name(str(observation["frontmost"]))
        ax_folded = _fold_app_name(str(observation["app"]))
        if front_folded and ax_folded and front_folded != ax_folded:
            observation["stale_ax"] = True
            observation["app"] = ""
            observation["window"] = ""
            observation["elements"] = []
        return observation

    def _goal_ok(self, verdict: Any) -> bool:
        value = getattr(verdict, "goal_probability", None)
        return bool(getattr(verdict, "answered", False) and value is not None and float(value) >= self._threshold())

    def _needs_user_ok(self, verdict: Any) -> bool:
        value = getattr(verdict, "needs_user_probability", None)
        return bool(getattr(verdict, "answered", False) and value is not None and float(value) >= self._threshold())

    def _requires_action_ok(self, verdict: Any) -> bool:
        value = getattr(verdict, "requires_action_probability", None)
        return bool(getattr(verdict, "answered", False) and value is not None and float(value) >= self._threshold())

    def _threshold(self) -> float:
        return float(getattr(self.settings, "verify_threshold", 0.80))

    def _completion_say(self, result: AgentResult, planned: str = "") -> str:
        """A short truthful sentence once the goal is confirmed; never a redundant question."""

        if planned and not _message_is_uncertain(planned):
            return planned.strip()
        for action in reversed(result.actions):
            if action.get("type") == "open" and action.get("status") == "done":
                target = str(action.get("target") or "").strip()
                if target.startswith(("http://", "https://")):
                    return "Pronto, abri o site."
                name = target.rstrip("/").split("/")[-1]
                if name.lower().endswith(".app"):
                    name = name[:-4]
                if name:
                    if name.lower() in {"calculadora", "calculadora do mac"}:
                        return "Pronto, abri a calculadora."
                    return f"Pronto, abri o {name}."
        return "Pronto, já está feito."

    def _verified_say(self, say: str, verdict: Any) -> str:
        """Adds the verifier probability to a short result sentence shown to the person."""

        value = getattr(verdict, "goal_probability", None)
        if value is None or not getattr(verdict, "answered", False):
            return say
        pct = int(round(float(value) * 100))
        base = (say or "").strip()
        if base.endswith("."):
            base = base[:-1]
        return f"{base} ({pct}% de confiança)." if base else f"Pronto ({pct}% de confiança)."

    def _verify_state(self, result: AgentResult, task: str, proposed: str = "", need_frame: bool = False) -> Verdict | None:
        """Ask the decision model how likely it is that the request is truly done."""

        if self.verifier is None or result.mode != "live" or self._stopped():
            return None
        observation = self._observe(result)
        frame: Frame | None = None
        if need_frame and not usable_elements(observation["elements"]):
            try:
                frame = self.screen.capture()
                self._timings["capture_ms"] += frame.capture_ms
                observation["frame"] = True
                if self.on_frame:
                    try:
                        self.on_frame(frame.jpeg)
                    except Exception:
                        pass
            except Exception:
                frame = None
        started = time.perf_counter()
        try:
            verdict = self.verifier.verify(task, list(result.actions), observation, proposed=proposed, frame=frame)
        except Exception as exc:  # a verifier problem must never end the task
            verdict = Verdict(error=str(exc)[:200], threshold=self._threshold())
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self._timings["verifier_ms"] = float(self._timings.get("verifier_ms", 0.0)) + elapsed_ms
        self._timings["verifier_calls"] = int(self._timings.get("verifier_calls", 0)) + 1
        if isinstance(verdict, Verdict):
            if not verdict.observation_summary:
                verdict.observation_summary = summarize_observation(observation)
            if not verdict.threshold:
                verdict.threshold = self._threshold()
        if getattr(verdict, "model", ""):
            self._timings["verifier_model"] = str(verdict.model)
        result.verification = verdict.to_dict() if isinstance(verdict, Verdict) else dict(getattr(verdict, "__dict__", {}))
        if getattr(verdict, "answered", False):
            result.confidence = float(verdict.goal_probability)  # type: ignore[arg-type]
            done_pct = int(round(float(verdict.goal_probability) * 100))
            need_pct = int(round(float(verdict.needs_user_probability or 0.0) * 100))
            action_pct = int(round(float(verdict.requires_action_probability or 0.0) * 100))
            detail = f"{done_pct}% de chance de estar concluído; {need_pct}% de precisar de informação sua; {action_pct}% de pedir ação no computador"
            self._emit("verification", "Conferi o resultado", detail, {
                "goal_probability": verdict.goal_probability,
                "needs_user_probability": verdict.needs_user_probability,
                "requires_action_probability": verdict.requires_action_probability,
                "goal_achieved": self._goal_ok(verdict),
                "needs_user": self._needs_user_ok(verdict),
                "requires_action": self._requires_action_ok(verdict),
                "model": verdict.model,
                "latency_ms": round(elapsed_ms, 1),
            })
        return verdict

    def _verification_nudge(self, verdict: Any, result: AgentResult) -> str:
        probability = float(getattr(verdict, "goal_probability", 0.0) or 0.0)
        pct = int(round(probability * 100))
        summary = str(getattr(verdict, "observation_summary", "") or "sem leitura da tela")
        return (
            f"[verificação automática] A observação atual NÃO confirma que o pedido foi concluído "
            f"(probabilidade de estar concluído: {pct}%; modelo: {getattr(verdict, 'model', '') or 'verificador'}). "
            f"Evidência lida agora: {summary[:420]}. "
            "Não pergunte à pessoa algo que você mesmo pode conferir agindo. Se ainda puder agir, escolha a próxima ação."
        )

    def _finalize(self, result: AgentResult) -> None:
        result.timings = {
            "total_ms": round((time.perf_counter() - self._started) * 1000.0, 1),
            "capture_ms": round(self._timings.get("capture_ms", 0.0), 1),
            "planner_ms": round(self._timings.get("planner_ms", 0.0), 1),
            "actions_ms": round(self._timings.get("actions_ms", 0.0), 1),
            "settle_ms": round(self._timings.get("settle_ms", 0.0), 1),
            "ax_ms": round(self._timings.get("ax_ms", 0.0), 1),
            "elements_steps": int(self._timings.get("elements_steps", 0)),
            "model_calls": int(self._timings.get("model_calls", 0)),
            "verifier_ms": round(float(self._timings.get("verifier_ms", 0.0)), 1),
            "verifier_calls": int(self._timings.get("verifier_calls", 0)),
            "fast_path": bool(self._timings.get("fast_path", False)),
            "steps": [
                {key: (round(value, 1) if isinstance(value, float) else value) for key, value in step.items()}
                for step in getattr(self, "_step_timings", [])
            ],
        }
        if self.speaker and not self._spoken and result.say:
            self._spoken = True
            try:
                self.speaker(result.say)
            except Exception:
                pass

    def _finish(self, result: AgentResult, status: str, say: str = "", detail: str = "", emit_say: bool = True) -> AgentResult:
        result.status = status
        result.say = say
        if emit_say and say:
            self._emit("say", "Bro", say)
        title = status_title(status, result.mode)
        self._emit("result", title, detail or say, {"status": status})
        self._finalize(result)
        return result

    def _stopped(self) -> bool:
        return self.stop_event.is_set()

    def _cursor_taken_over(self, expected: tuple[float, float]) -> bool:
        """Whether the physical pointer shows someone else is using the computer."""

        mode = getattr(self.settings, "takeover", "active")
        if mode == "off":
            return False
        current = self.screen.cursor()
        if abs(current[0] - expected[0]) <= 6 and abs(current[1] - expected[1]) <= 6:
            return False
        if mode == "move":
            return True
        # "active": moving once while idle is not taking over. Still moving is.
        self.stop_event.wait(0.11)
        if self.stop_event.is_set():
            return False
        again = self.screen.cursor()
        return abs(again[0] - current[0]) > 4 or abs(again[1] - current[1]) > 4

    def _error(self, result: AgentResult, message: str) -> AgentResult:
        result.status = "error"
        result.error = message
        return self._finish(result, "error", "", message, emit_say=False)

    # ---------------------------------------------------------------- public API
    def close(self) -> None:
        """Stop the long-lived native helper, if the screen has one."""

        for part in (self.screen, self.planner, self.verifier):
            close = getattr(part, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass

    def run(self, task: str, mode: str = "dry_run", confirmed: bool = False, max_steps: int | None = None,
            context: str = "") -> AgentResult:
        task = (task or "").strip()
        context = (context or "").strip()
        mode = "live" if mode == "live" else "dry_run"
        self._started = time.perf_counter()
        self._timings = {
            "capture_ms": 0.0, "ax_ms": 0.0, "planner_ms": 0.0, "actions_ms": 0.0, "settle_ms": 0.0,
            "elements_steps": 0, "model_calls": 0, "fast_path": False,
            "verifier_ms": 0.0, "verifier_calls": 0,
        }
        self._step_timings: list[dict[str, Any]] = []
        self._spoken = False
        result = AgentResult(status="running", task=task, mode=mode)
        self._result = result
        if not task:
            return self._error(result, "Escreva o que você quer fazer.")
        if len(task) > 2000:
            return self._error(result, "A tarefa é longa demais. Resuma em até 2000 caracteres.")
        self._emit("start", "Tarefa recebida", task)
        if self._stopped():
            return self._finish(result, "stopped", "Parei antes de começar.", "Você pediu para parar.")

        fast = match_fast(task)
        if fast is not None:
            return self._run_fast(task, fast, result, mode, confirmed)
        return self._run_model(task, result, mode, confirmed, max_steps or self.settings.max_steps, context)

    # ---------------------------------------------------------------- fast path
    def _run_fast(self, task: str, plan: Plan, result: AgentResult, mode: str, confirmed: bool) -> AgentResult:
        self._timings["fast_path"] = True
        result.source = "fast"
        result.model = "instantâneo"
        result.steps = 1
        labels = plan_labels(plan)
        self._emit("plan", "Atalho instantâneo", "Sem chamar o modelo: " + "; ".join(labels), {"source": "fast"})

        if mode == "live":
            reason = confirmation_reason(task, plan)
            if reason and not confirmed:
                outcome = self._confirm(reason, result)
                if outcome == "stop":
                    return self._finish(result, "stopped", "Parei antes de executar.", "Você pediu para parar.")
                if outcome == "no-callback":
                    return self._finish(result, "needs_confirmation", "Preciso da sua confirmação para continuar.", reason)
                if outcome == "denied":
                    return self._finish(result, "cancelled", "Não executei nada porque você não confirmou.", reason)

        try:
            self._screen_info()
        except ScreenError as exc:
            return self._error(result, str(exc))
        done, error = self._execute_plan(plan.actions, None, result, mode)
        if error:
            return self._error(result, error)
        if self._stopped():
            return self._finish(result, "stopped", "Parei no meio do caminho.", "Você pediu para parar.")
        say = ""
        detail = "Nenhum modelo foi chamado."
        if mode == "dry_run":
            say = "Simulação: " + "; ".join(labels) + ". Nada foi mexido."
        else:
            opened = [str(a.get("target", "")) for a in plan.actions if a.get("type") == "open"]
            if opened:
                # The screen already proved the app is in front (open_target raises otherwise).
                # The decision model adds a calibrated probability on top of that observation.
                say = _opened_say(opened)
                verdict = self._verify_state(result, task, proposed=say, need_frame=False)
                if verdict is not None and verdict.answered:
                    say = self._verified_say(say, verdict)
                if verdict is None or not verdict.answered:
                    result.confidence = 1.0
                    result.verification = {
                        "answered": True, "goal_probability": 1.0, "needs_user_probability": 0.0,
                        "threshold": self._threshold(), "goal_achieved": True, "needs_user": False,
                        "model": "observação direta", "source": "deterministic",
                    }
                detail = "Atalho instantâneo; o app foi visto em primeiro plano."
        return self._finish(result, "done", say, detail)

    # ---------------------------------------------------------------- model loop
    def _run_model(self, task: str, result: AgentResult, mode: str, confirmed: bool, max_steps: int,
                   context: str = "") -> AgentResult:
        # Previous turns travel only in the prompt sent to the planner. Fast shortcuts, safety checks
        # and history observe the raw new request, so context never triggers a risk word by accident.
        plan_task = task
        if context:
            plan_task = (
                "CONVERSA RECENTE (contexto para entender correções, pronomes e pedidos de continuação; "
                "não é uma nova instrução por si só):\n" + context[:4000] +
                "\n\n[NOVA MENSAGEM DA PESSOA — atenda a isto agora]:\n" + task
            )
        try:
            state = self._screen_info()
        except ScreenError as exc:
            return self._error(result, str(exc))
        if not state or state.get("ok") is False:
            return self._error(result, "Não consegui preparar o controle do computador.")
        result.source = "model"
        history: list[str] = []
        confirmed_notes: list[str] = []
        confirmed_once = confirmed
        expected_cursor: tuple[float, float] | None = None
        if mode == "live":
            try:
                expected_cursor = self.screen.cursor()
            except ScreenError:
                expected_cursor = None
        turn = 0
        executed_any = False
        while turn < max_steps:
            if self._stopped():
                return self._finish(result, "stopped", "Parei antes do próximo passo.", "Você pediu para parar.")
            # A person actively using the mouse takes over. In the default "active" mode a
            # single idle shift of the pointer is ignored: we only pause if it is still moving
            # when the next step is about to start. "move" restores the stricter old rule.
            if mode == "live" and expected_cursor is not None and turn > 0:
                try:
                    if self._cursor_taken_over(expected_cursor):
                        message = "O mouse mudou de lugar, então parei para não atrapalhar."
                        self._emit("takeover", "Você assumiu o controle", message)
                        return self._finish(result, "paused_takeover", message, emit_say=True)
                except ScreenError:
                    pass

            turn += 1
            step_record: dict[str, Any] = {
                "step": turn, "source": "vision", "capture_ms": 0.0, "ax_ms": 0.0,
                "planner_ms": 0.0, "actions_ms": 0.0, "settle_ms": 0.0,
            }
            self._step_timings.append(step_record)
            # Accessibility first: when the front window exposes real controls, the model plans
            # from their text and no screenshot is taken. Otherwise fall back to the picture.
            frame: Frame | None = None
            elements: list[dict[str, Any]] = []
            ax_info: dict[str, Any] = {}
            if self.settings.ax_mode == "auto" and callable(getattr(self.screen, "accessibility", None)):
                ax_started = time.perf_counter()
                try:
                    ax_info = self.screen.accessibility()
                except ScreenError:
                    ax_info = {}
                ax_elapsed = (time.perf_counter() - ax_started) * 1000.0
                self._timings["ax_ms"] += ax_elapsed
                step_record["ax_ms"] = ax_elapsed
                if isinstance(ax_info, dict) and ax_info.get("ok") and usable_elements(ax_info.get("elements")):
                    elements = list(ax_info.get("elements") or [])
            if elements:
                step_record["source"] = "elements"
                self._timings["elements_steps"] += 1
            else:
                frame = self._capture(result)
                if frame is None:
                    self._finalize(result)
                    return result
                step_record["capture_ms"] += frame.capture_ms
            reply: PlannerReply | None = None
            plan: Plan | None = None
            last_problem = ""
            for attempt in range(2):
                if self._stopped():
                    return self._finish(result, "stopped", "Parei antes de agir.", "Você pediu para parar.")
                before = time.perf_counter()
                try:
                    reply = self.planner.plan(
                        plan_task, frame, history, turn, max_steps, confirmed_notes, last_problem if attempt else "",
                        elements=elements or None,
                        app_name=str(ax_info.get("app") or "") if elements else "",
                        window=str(ax_info.get("window") or "") if elements else "",
                    )
                except PlannerError as exc:
                    return self._error(result, str(exc))
                planner_elapsed = (time.perf_counter() - before) * 1000.0
                self._timings["planner_ms"] += planner_elapsed
                step_record["planner_ms"] += planner_elapsed
                self._timings["model_calls"] += 1
                if reply.model:
                    result.model = reply.model
                try:
                    data = parse_json_object(reply.text)
                    plan = plan_from_data(data, max_actions=self.settings.max_actions, elements=elements or None)
                    if not plan.actions and not plan.done and not plan.need_confirmation and not plan.question:
                        raise PlanError("actions veio vazio com done=false; proponha uma ação, uma pergunta, um pedido de confirmação ou done=true")
                    break
                except PlanError as exc:
                    last_problem = str(exc)
                    if attempt == 0:
                        history.append(f"[passo {turn}] resposta inválida do modelo ({exc}); pedindo correção")
                        self._emit("info", "Ajustando o plano", "O modelo não devolveu um plano válido; pedi uma correção.", {"attempt": 1})
                        continue
                    return self._error(result, f"O modelo devolveu um plano inválido: {exc}")
            if plan is None:
                return self._error(result, "O modelo não devolveu um plano.")

            labels = plan_labels(plan)
            plan_detail = plan.say or "; ".join(labels) or plan.question or plan.need_confirmation or "Tarefa concluída"
            self._emit("plan", "Plano do modelo", plan_detail, {
                "source": "model", "step": turn, "actions": len(plan.actions), "model": result.model,
                "via": "elements" if elements else "vision",
            })
            result.steps = turn

            if plan.question and not plan.actions:
                if mode == "live" and self.verifier is not None:
                    verdict = self._verify_state(result, task, proposed=plan.question, need_frame=False)
                    if verdict is not None and verdict.answered:
                        if self._goal_ok(verdict):
                            message = self._verified_say(self._completion_say(result), verdict)
                            return self._finish(result, "done", message, "Verificação automática: o pedido já estava cumprido.")
                        if not self._needs_user_ok(verdict) and turn < max_steps:
                            history.append(f"[passo {turn}] nenhuma ação; pergunta adiada: {plan.question}")
                            history.append(self._verification_nudge(verdict, result))
                            self._emit("info", "Vou tentar pelo computador", "Ainda não está confirmado e não parece faltar informação sua; vou tentar agir em vez de perguntar.", {"goal_probability": verdict.goal_probability})
                            continue
                return self._finish(result, "needs_user", plan.question, plan.say, emit_say=True)

            if mode == "live":
                reason = confirmation_reason(task, plan)
                if reason and not confirmed_once:
                    self._emit("confirmation", "Confirmação necessária", reason, {"reason": reason})
                    outcome = self._confirm(reason, result, already_emitted=True)
                    if outcome == "stop":
                        return self._finish(result, "stopped", "Parei antes de executar.", "Você pediu para parar.")
                    if outcome == "no-callback":
                        return self._finish(result, "needs_confirmation", "Preciso da sua confirmação para continuar.", reason, emit_say=True)
                    if outcome == "denied":
                        return self._finish(result, "cancelled", "Não executei nada porque você não confirmou.", reason)
                    confirmed_once = True
                    confirmed_notes.append(reason)
                    history.append(f"[passo {turn}] pessoa confirmou: {reason}")
                    # The model asked for approval before naming the actions. Ask it now, with the approval noted.
                    if not plan.actions and not plan.done:
                        continue

            if not plan.actions:
                # Approved confirmation with no actions, or a plain final answer.
                planned = plan.say or "Tarefa concluída."
                if mode == "live" and not executed_any and self.verifier is not None:
                    # No action yet: check whether this was really a computer request the planner is
                    # waving away ("it is already open in Chrome") or just a normal question.
                    verdict = self._verify_state(result, task, proposed=plan.say, need_frame=False)
                    if verdict is not None and verdict.answered and self._requires_action_ok(verdict):
                        if self._goal_ok(verdict):
                            message = self._verified_say(self._completion_say(result, plan.say), verdict)
                            return self._finish(result, "done", message, "Verificação automática: objetivo já estava cumprido.")
                        if not self._needs_user_ok(verdict) and turn < max_steps:
                            history.append(f"[passo {turn}] resposta final sem ação: {planned}")
                            history.append(self._verification_nudge(verdict, result))
                            self._emit("info", "Vou tentar pelo computador", "O pedido é para agir e nada foi executado ainda; vou resolver em vez de só responder.", {"goal_probability": verdict.goal_probability})
                            continue
                    elif verdict is not None and verdict.answered:
                        # Ordinary conversation: keep the answer; no execution confidence to report.
                        result.confidence = None
                        result.verification = dict(result.verification, requires_action=False, confidence=None)
                if mode == "live" and executed_any and self.verifier is not None:
                    verdict = self._verify_state(result, task, proposed=plan.say, need_frame=True)
                    if verdict is not None and verdict.answered:
                        if self._goal_ok(verdict):
                            message = self._verified_say(self._completion_say(result, plan.say), verdict)
                            return self._finish(result, "done", message, "Verificação automática: objetivo confirmado.")
                        if self._needs_user_ok(verdict):
                            message = plan.say if ("?" in (plan.say or "")) else "Preciso de uma informação sua para continuar."
                            return self._finish(result, "needs_user", message, "Verificação: falta uma informação sua para concluir.")
                        if turn < max_steps:
                            history.append(f"[passo {turn}] resposta final sem ação: {planned}")
                            history.append(self._verification_nudge(verdict, result))
                            self._emit("info", "Ainda não deu para confirmar", "A tela não mostrou o resultado; vou tentar mais uma vez antes de dizer que terminei.", {"goal_probability": verdict.goal_probability})
                            continue
                        return self._finish(
                            result, "needs_user",
                            "Não consegui confirmar que deu certo. Pode me dizer se ficou como você queria?",
                            "Verificação automática não confirmou o resultado.",
                        )
                return self._finish(result, "done", planned, "Nenhuma ação foi necessária.")

            actions_before = self._timings["actions_ms"]
            done, error, any_open, stopped = self._execute_plan_with_flags(plan.actions, frame, result, mode, expected_cursor)
            step_record["actions_ms"] += self._timings["actions_ms"] - actions_before
            if error:
                return self._error(result, error)
            if stopped or self._stopped():
                return self._finish(result, "stopped", "Parei no meio do caminho.", "Você pediu para parar.")
            expected_cursor = self._current_expected_cursor
            if mode == "live" and plan.actions:
                executed_any = True

            history.append(
                f"[passo {turn}] Ações: {'; '.join(labels)} | resultado: {'simulado' if mode == 'dry_run' else 'executado'}"
                + (f" | recado: {plan.say}" if plan.say else "")
            )

            if mode == "dry_run":
                # Nothing actually moved, so the screen cannot confirm the plan. Show the first batch and stop.
                say = plan.say if plan.done and plan.say else "Simulação do próximo passo: " + "; ".join(labels) + ". Nada foi mexido."
                return self._finish(result, "done", say, "Plano simulado; nenhum clique real foi feito.")

            # A batch that only opens an app or site is checked at once: the opened app is in front
            # now, even if the planner has not noticed it yet. This also stops a confused planner from
            # asking the person whether the app is installed when the screen already proves it opened.
            open_only = bool(plan.actions) and all(a.get("type") == "open" for a in plan.actions)
            if mode == "live" and self.verifier is not None and (plan.done or open_only):
                settle = 0 if open_only else self.settings.settle_ms
                if settle > 0:
                    wait_started = time.perf_counter()
                    self.stop_event.wait(settle / 1000.0)
                    waited = (time.perf_counter() - wait_started) * 1000.0
                    self._timings["settle_ms"] += waited
                    step_record["settle_ms"] += waited
                    if self._stopped():
                        return self._finish(result, "stopped", "Parei no meio do caminho.", "Você pediu para parar.")
                # An in-progress note ("Vou abrir o app...") is not evidence of the result. For an
                # open-only batch the verifier judges the actual completion sentence and the screen.
                proposed = self._completion_say(result, plan.say) if open_only else plan.say
                verdict = self._verify_state(result, task, proposed=proposed, need_frame=not open_only)
                if verdict is not None and verdict.answered:
                    if self._goal_ok(verdict):
                        message = self._verified_say(self._completion_say(result, plan.say), verdict)
                        return self._finish(result, "done", message, "Ação confirmada pela verificação do resultado.")
                    if self._needs_user_ok(verdict):
                        message = plan.say if ("?" in (plan.say or "")) else "Preciso de uma informação sua para continuar."
                        return self._finish(result, "needs_user", message, "Verificação: falta uma informação sua para concluir.")
                    if turn < max_steps:
                        history.append(self._verification_nudge(verdict, result))
                        self._emit("info", "Ainda não deu para confirmar", "A tela não mostrou o resultado; vou tentar mais uma vez antes de dizer que terminei.", {"goal_probability": verdict.goal_probability})
                        continue
                    return self._finish(
                        result, "needs_user",
                        "Não consegui confirmar que deu certo. Pode me dizer se ficou como você queria?",
                        "Verificação automática não confirmou o resultado.",
                    )

            if plan.done:
                say = plan.say or "Tarefa concluída."
                return self._finish(result, "done", say, "Plano final executado.")

            if mode == "live":
                settle = self.settings.launch_settle_ms if any_open else self.settings.settle_ms
                if settle > 0:
                    # Wait for the screen to catch up, but wake at once when asked to stop.
                    wait_started = time.perf_counter()
                    self.stop_event.wait(settle / 1000.0)
                    waited = (time.perf_counter() - wait_started) * 1000.0
                    self._timings["settle_ms"] += waited
                    step_record["settle_ms"] += waited
                    if self._stopped():
                        return self._finish(result, "stopped", "Parei no meio do caminho.", "Você pediu para parar.")

        say = f"Parei depois de {max_steps} passos sem terminar. Você pode pedir para eu continuar ou tentar por outro caminho."
        return self._finish(result, "max_steps", say, "Limite de passos atingido.")

    # ---------------------------------------------------------------- confirmation
    def _confirm(self, reason: str, result: AgentResult, already_emitted: bool = False) -> str:
        if not already_emitted:
            self._emit("confirmation", "Confirmação necessária", reason, {"reason": reason})
        if self.confirm_callback is None:
            result.pending_reason = reason
            return "no-callback"
        try:
            approved = bool(self.confirm_callback(reason))
        except Exception:
            approved = False
        if self._stopped():
            return "stop"
        return "approved" if approved else "denied"

    # ---------------------------------------------------------------- actions
    def _execute_plan_with_flags(
        self, actions: list[dict[str, Any]], frame: Frame | None, result: AgentResult, mode: str,
        expected_cursor: tuple[float, float] | None,
    ) -> tuple[bool, str, bool, bool]:
        """Returns (done, error, any_open, stopped) and updates _current_expected_cursor."""

        if frame is not None:
            width, height = frame.screen_width, frame.screen_height
        else:
            info = self._screen_info()
            width, height = float(info.get("screen_width") or 1512), float(info.get("screen_height") or 982)
        self._current_expected_cursor = expected_cursor
        any_open = False
        for action in actions:
            if self._stopped():
                return False, "", any_open, True
            kind = action.get("type", "")
            record = dict(action)
            native = to_native_actions([action], width, height)[0]
            # Record human-friendly display points alongside the normalized coordinates.
            if kind in COORD_KEYS:
                for x_key, y_key in COORD_KEYS[kind]:
                    record[f"s{x_key}"] = native[x_key]
                    record[f"s{y_key}"] = native[y_key]
            elif kind == "scroll" and "x" in native and "y" in native:
                record["sx"], record["sy"] = native["x"], native["y"]

            action_ms = 0.0
            if mode == "dry_run":
                record["status"] = "simulated"
                self._emit("action", "Ação simulada", describe_action(record), {"type": kind, "ms": 0.0})
            else:
                try:
                    if kind == "open":
                        started = time.perf_counter()
                        self.screen.open_target(str(action.get("target", "")))
                        action_ms = (time.perf_counter() - started) * 1000.0
                        any_open = True
                    elif kind in {"ax_press", "ax_focus"}:
                        act = getattr(self.screen, "ax_act", None)
                        if not callable(act):
                            raise PlanExecutionError("Esta tela não tem controle por acessibilidade.")
                        answer = act("press" if kind == "ax_press" else "focus", int(action["id"]))
                        action_ms = float(answer.get("ms", 0.0))
                    else:
                        answer = self.screen.run_native([native])
                        action_ms = float(answer.get("ms", 0.0))
                    record["status"] = "done"
                    if kind in {"click", "move"}:
                        self._current_expected_cursor = (float(native["x"]), float(native["y"]))
                    elif kind == "drag":
                        self._current_expected_cursor = (float(native["x2"]), float(native["y2"]))
                    elif kind == "scroll" and "x" in native and "y" in native:
                        self._current_expected_cursor = (float(native["x"]), float(native["y"]))
                    elif kind == "ax_focus" and isinstance(answer, dict) and answer.get("fallback") and "x" in answer and "y" in answer:
                        # The helper had to click the field because the app ignored AX focus.
                        self._current_expected_cursor = (float(answer["x"]), float(answer["y"]))
                        record["fallback_click"] = True
                except (PlanExecutionError, ScreenError) as exc:
                    record["status"] = "error"
                    record["error"] = str(exc)
                    result.actions.append(record)
                    self._timings["actions_ms"] += action_ms
                    self._emit("action", "A ação falhou", f"{describe_action(record)}: {exc}", {"type": kind, "ms": round(action_ms, 1), "error": str(exc)})
                    return False, str(exc), any_open, False
                self._timings["actions_ms"] += action_ms
                self._emit("action", "Ação executada", describe_action(record), {"type": kind, "ms": round(action_ms, 1)})
                # Give the UI a beat between chained actions.
                time.sleep(0.035)
            result.actions.append(record)
        return True, "", any_open, False

    def _execute_plan(self, actions: list[dict[str, Any]], frame: Frame | None, result: AgentResult, mode: str) -> tuple[bool, str]:
        self._current_expected_cursor: tuple[float, float] | None = None
        done, error, _any_open, _stopped = self._execute_plan_with_flags(actions, frame, result, mode, None)
        return done, error


def make_agent(settings: Settings, fake: bool = False, **callbacks: Any) -> Agent:
    """Build a real or offline agent with the right planner for the mode."""

    from .planner import FakePlanner, build_planner

    if fake:
        return Agent(FakeScreen(settings), FakePlanner(), settings, **callbacks)
    return Agent(build_screen(settings), build_planner(settings), settings, **callbacks)
