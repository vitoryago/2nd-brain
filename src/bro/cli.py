"""Command line for Bro: run one task, open the local console, or check setup."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import webbrowser
from typing import Any

from . import __version__
from .agent import Agent, status_title
from .fastpath import match_fast
from .config import PROVIDER_SPECS, Settings, api_key
from .planner import FakePlanner, build_planner
from .screen import FakeScreen, ScreenError
from .screen_factory import build_screen

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
COLORS = {
    "dim": "\033[2m", "cyan": "\033[36m", "green": "\033[32m", "yellow": "\033[33m",
    "red": "\033[31m", "bold": "\033[1m", "reset": "\033[0m",
}


def paint(code: str, text: str) -> str:
    if not USE_COLOR:
        return text
    return f"{COLORS.get(code, '')}{text}{COLORS['reset']}"


def glyph(kind: str) -> str:
    return {
        "start": "●", "plan": "◆", "action": "↗", "confirmation": "!", "say": "“",
        "result": "✓", "error": "✗", "takeover": "↶", "info": "·",
    }.get(kind, "·")


def print_event(event: dict[str, Any]) -> None:
    kind = str(event.get("type", "info"))
    color = {"error": "red", "confirmation": "yellow", "say": "cyan", "result": "green", "takeover": "yellow"}.get(kind, "dim")
    stamp = paint("dim", f"[{float(event.get('elapsed_ms', 0.0)):>7.0f} ms]")
    message = event.get("message", "")
    detail = str(event.get("detail", "") or "")
    if kind == "say":
        print(f"{stamp} {paint('cyan', glyph(kind))} {paint('bold', 'Bro')}: “{detail}”", flush=True)
        return
    if detail:
        detail = f": {detail}" if kind in {"start", "confirmation"} else f" — {detail}"
    line = f"{stamp} {paint(color, glyph(kind))} {paint('bold', str(message))}{detail}"
    print(line, flush=True)


def fmt_ms(ms: float) -> str:
    if ms < 1000:
        return f"{ms:.0f} ms"
    return f"{ms / 1000:.2f} s".replace(".", ",")


def cmd_version(_: argparse.Namespace) -> int:
    print(f"Bro Open Source {__version__}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    settings = Settings.from_env(provider=getattr(args, "provider", None))
    report: dict[str, Any] = {
        "version": __version__, "platform": sys.platform, "provider": settings.provider,
        "model": settings.model, "fallback_model": settings.fallback_model, "api_base": settings.api_base,
        "api_key_env": settings.api_key_env, "api_key_present": bool(api_key(settings.api_key_env)),
    }
    problems: list[str] = []
    backend = "macos" if sys.platform == "darwin" else ("linux" if sys.platform.startswith("linux") else "windows")
    report["backend"] = backend
    screen = None
    try:
        screen = build_screen(settings)
        info = screen.doctor()
        backend = str(info.get("backend") or backend)
        report["backend"] = backend
        if backend == "macos":
            report["permissions"] = {
                "screen_capture": bool(info.get("screen_capture")),
                "accessibility": bool(info.get("accessibility")),
                "post_events": bool(info.get("post_events")),
                "listen_events": bool(info.get("listen_events")),
                "accessibility_trusted": bool(info.get("accessibility")),
            }
            if not info.get("screen_capture"):
                problems.append("Ver a tela: ligue Gravação de Tela para o Terminal (ou app onde o Bro roda).")
            if not info.get("accessibility") or not info.get("post_events"):
                problems.append("Controlar o computador: ligue Acessibilidade para o Terminal (ou app onde o Bro roda).")
            if not info.get("listen_events"):
                problems.append("Teclado e mouse: ligue Monitoramento de Entrada para o Terminal.")
        else:
            report["permissions"] = {
                "screen_capture": True, "accessibility": True, "post_events": True, "listen_events": False,
            }
        report["screen"] = {
            "width": info.get("screen_width"), "height": info.get("screen_height"),
            "display_count": info.get("display_count"),
        }
    except ScreenError as exc:
        report["permissions"] = {}
        problems.append(str(exc))
    finally:
        if screen is not None:
            try:
                screen.close()
            except Exception:
                pass
    report["ok"] = not problems
    report["problems"] = problems
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    print(paint("bold", f"Bro Open Source {__version__} · diagnóstico"))
    print()
    permissions = report.get("permissions", {})
    if backend == "macos":
        labels = [
            ("screen_capture", "Ver a tela (Gravação de Tela)"),
            ("accessibility", "Controlar o computador (Acessibilidade)"),
            ("post_events", "Enviar cliques e teclas (Acessibilidade)"),
            ("listen_events", "Ler teclado e mouse (Monitoramento de Entrada)"),
        ]
    else:
        labels = [
            ("screen_capture", "Ver a tela"),
            ("accessibility", "Controlar o computador (cliques e teclado)"),
        ]
    for key, label in labels:
        ok = bool(permissions.get(key))
        mark = paint("green", "✓") if ok else paint("red", "✗")
        print(f"  {mark} {label}")
    screen = report.get("screen") or {}
    if screen.get("width"):
        displays = screen.get("display_count") or 1
        print(f"  {paint('dim', '·')} Tela principal: {screen.get('width')} × {screen.get('height')} pontos · {displays} monitor(es)")
    print()
    key_ok = report.get("api_key_present")
    key_mark = paint("green", "✓") if key_ok else paint("yellow", "!")
    print(f"  {key_mark} Chave {settings.api_key_env}: {'encontrada' if key_ok else 'não encontrada (atalhos rápidos ainda funcionam)'}")
    print(f"  {paint('dim', '·')} Provedor: {PROVIDER_SPECS[settings.provider].label} · {settings.api_base}")
    print(f"  {paint('dim', '·')} Modelo principal: {settings.model}")
    print(f"  {paint('dim', '·')} Modelo reserva: {settings.fallback_model or '(nenhum)'}")
    print()
    if problems:
        print(paint("yellow", "O que falta:"))
        for problem in problems:
            print(f"  · {problem}")
        print(paint("dim", "  Depois de ligar as permissões, feche e abra o Terminal de novo."))
        return 1
    print(paint("green", "Tudo pronto para o Bro ver e controlar este Mac."))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    settings = Settings.from_env(provider=getattr(args, "provider", None))
    overrides: dict[str, Any] = {}
    if args.model:
        overrides["model"] = args.model
    if args.max_steps:
        overrides["max_steps"] = int(args.max_steps)
    if args.voice:
        overrides["voice"] = True
    settings = dataclasses.replace(settings, **overrides)
    mode = "live" if args.live else "dry_run"
    task = " ".join(args.task).strip() if args.task else ""
    if not task and not sys.stdin.isatty():
        task = sys.stdin.read().strip()

    def confirm(reason: str) -> bool:
        if args.yes:
            return True
        if not sys.stdin.isatty():
            return False
        print()
        print(paint("yellow", "! Confirmação necessária"))
        print(f"  {reason}")
        try:
            answer = input("  Pode fazer? [s/N] ").strip().lower()
        except EOFError:
            return False
        return answer in {"s", "sim", "y", "yes"}

    def speaker(text: str) -> None:
        import subprocess

        command = ["/usr/bin/say"]
        if settings.say_voice:
            command += ["-v", settings.say_voice]
        command.append(text[:1000])
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def on_event(event: dict[str, Any]) -> None:
        if not args.json:
            print_event(event)

    if args.fake or (mode == "dry_run" and match_fast(task) is not None):
        screen: Any = FakeScreen(settings)
        planner: Any = FakePlanner()
    else:
        try:
            screen = build_screen(settings)
        except ScreenError as exc:
            print(paint("red", f"Erro: {exc}"), file=sys.stderr)
            return 1
        planner = build_planner(settings)

    agent = Agent(
        screen, planner, settings, on_event=on_event,
        confirm_callback=confirm, speaker=speaker if settings.voice else None,
    )
    try:
        result = agent.run(task, mode=mode, confirmed=bool(args.yes))
    except KeyboardInterrupt:
        print()
        print(paint("yellow", "Interrompido."))
        return 130
    finally:
        agent.close()

    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print()
        color = "green" if result.status == "done" else "yellow" if result.status in {"needs_confirmation", "cancelled", "stopped", "needs_user", "max_steps", "paused_takeover"} else "red"
        print(paint(color + "", status_title(result.status, result.mode) if result.status != "done" else "Concluído") + (f" — {result.say}" if result.say else ""))
        if result.error:
            print(paint("red", result.error))
        if result.pending_reason and result.status == "needs_confirmation":
            print(f"Motivo: {result.pending_reason}")
            print(paint("dim", "Para aprovar no Terminal, rode de novo com --live --yes. No painel, use o botão “Pode fazer”."))
        t = result.timings
        parts = [f"tempo total {fmt_ms(float(t.get('total_ms', 0)))}", f"modelo {fmt_ms(float(t.get('planner_ms', 0)))}"]
        if int(t.get("elements_steps", 0)):
            parts.append(f"elementos {fmt_ms(float(t.get('ax_ms', 0)))} ({int(t.get('elements_steps', 0))} passo(s))")
        if float(t.get("capture_ms", 0)) > 0:
            parts.append(f"tela {fmt_ms(float(t.get('capture_ms', 0)))}")
        parts.append(f"{int(t.get('model_calls', 0))} chamada(s) ao modelo")
        print(paint("dim", " · ".join(parts)))

    if result.status == "done":
        return 0
    if result.status == "needs_confirmation":
        return 2
    return 1


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import TaskManager, make_server

    settings = Settings.from_env(provider=getattr(args, "provider", None))
    overrides: dict[str, Any] = {}
    if args.port is not None:
        overrides["server_port"] = int(args.port)
    if args.host:
        overrides["server_host"] = str(args.host)
    if args.model:
        overrides["model"] = args.model
    settings = dataclasses.replace(settings, **overrides)
    manager = TaskManager(settings, fake=bool(args.fake))
    try:
        server = make_server(manager, host=settings.server_host, port=settings.server_port, quiet=not args.verbose)
    except OSError as exc:
        print(paint("red", f"Não consegui abrir a porta {settings.server_port}: {exc}"), file=sys.stderr)
        return 1
    actual_port = server.server_address[1]
    url = f"http://{settings.server_host}:{actual_port}"
    mode = "demonstração offline" if args.fake else f"{PROVIDER_SPECS[settings.provider].label} · modelo {settings.model}"
    print(paint("bold", "Bro Open Source") + f" · painel local em {paint('cyan', url)}")
    print(paint("dim", f"Modo: {mode} · um toque em Ctrl+C encerra · a página fica só neste computador."))
    if args.open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print()
        print(paint("yellow", "Painel encerrado."))
    finally:
        server.server_close()
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    settings = dataclasses.replace(Settings.from_env(), voice=False)
    print(paint("bold", "Bro Open Source · demonstração offline"))
    print(paint("dim", "Nada sai do computador: tela e modelo são simulados."))
    print()
    print(paint("cyan", "1) Atalho instantâneo"))
    agent_fast = Agent(FakeScreen(settings), FakePlanner(), settings, on_event=print_event)
    fast = agent_fast.run("role para baixo", mode="live")
    print()
    print(paint("cyan", "2) Passeio com o modelo de demonstração"))
    agent_demo = Agent(FakeScreen(settings), FakePlanner(), settings, on_event=print_event)
    demo = agent_demo.run("mostre como seria um clique no centro da tela", mode="dry_run")
    print()
    ok = fast.status == "done" and demo.status == "done"
    print(paint("green" if ok else "red", "Demonstração concluída." if ok else "A demonstração não terminou como esperado."))
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bro",
        description="Bro Open Source: um motor de controle do computador por texto ou voz, local e aberto.",
    )
    parser.add_argument("--version", action="version", version=f"Bro Open Source {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="executar uma tarefa (simulação por padrão)")
    p_run.add_argument("task", nargs="*", help="o que você quer fazer, entre aspas")
    p_run.add_argument("--live", action="store_true", help="agir de verdade no computador (o padrão é simular)")
    p_run.add_argument("--yes", action="store_true", help="já tenho aprovação para ações de risco; não perguntar de novo")
    p_run.add_argument("--fake", action="store_true", help="usar tela e modelo simulados, sem rede")
    p_run.add_argument("--voice", action="store_true", help="falar a resposta final com a voz do sistema")
    p_run.add_argument("--provider", choices=tuple(PROVIDER_SPECS), help="provedor do modelo: openrouter, openai ou anthropic")
    p_run.add_argument("--model", help="trocar o modelo só nesta tarefa")
    p_run.add_argument("--max-steps", type=int, choices=range(1, 41), metavar="N", help="limite de passos do modelo (1 a 40)")
    p_run.add_argument("--json", action="store_true", help="imprimir o resultado completo em JSON")
    p_run.set_defaults(func=cmd_run)

    p_serve = sub.add_parser("serve", help="abrir o painel local e a API para outros apps")
    p_serve.add_argument("--host", help="endereço de escuta (padrão 127.0.0.1, só neste computador)")
    p_serve.add_argument("--port", type=int, help="porta (padrão 8787)")
    p_serve.add_argument("--fake", action="store_true", help="modo demonstração offline, sem tela real nem chave")
    p_serve.add_argument("--open", action="store_true", help="abrir o painel no navegador")
    p_serve.add_argument("--provider", choices=tuple(PROVIDER_SPECS), help="provedor do modelo: openrouter, openai ou anthropic")
    p_serve.add_argument("--model", help="trocar o modelo do painel")
    p_serve.add_argument("--verbose", action="store_true", help="mostrar cada pedido HTTP no Terminal")
    p_serve.set_defaults(func=cmd_serve)

    p_doc = sub.add_parser("doctor", help="ver permissões do Mac, chave e modelo")
    p_doc.add_argument("--provider", choices=tuple(PROVIDER_SPECS), help="conferir outro provedor do modelo")
    p_doc.add_argument("--json", action="store_true", help="saída em JSON")
    p_doc.set_defaults(func=cmd_doctor)

    p_demo = sub.add_parser("demo", help="ver uma demonstração offline, sem chave nem permissões")
    p_demo.set_defaults(func=cmd_demo)

    p_ver = sub.add_parser("version", help="mostrar a versão")
    p_ver.set_defaults(func=cmd_version)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except ValueError as exc:
        print(paint("red", f"Erro: {exc}"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
