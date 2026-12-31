# Contribuindo

Obrigado por olhar o projeto. Ele é pequeno de propósito: prefira uma mudança clara e testada a uma camada nova de abstração.

## Ambiente

```bash
make setup     # venv + ajudante Swift + pacote em modo editável
make test      # 237 testes sem rede, sem chave e sem efeitos reais
make demo      # passeio offline
make app       # compila o aplicativo nativo de Mac (app/Skydive.app)
```

Requisitos: macOS 14+, Python 3.10+ e as Ferramentas de Linha de Comando da Apple. O pacote Python não tem dependências obrigatórias; o app nativo usa só Swift, SwiftUI, AVFoundation e Carbon, já incluídos no macOS.

O app nativo fica em `app/Sources/*.swift` e é compilado por `scripts/build_app.sh` em `app/Skydive.app`. Para mexer nele, rode `make app` e abra `app/Skydive.app`. Os testes de voz sem interface ficam no próprio binário: `--selftest-wav`, `--selftest-sim` e `--selftest-mic` (gastam chamadas reais na OpenAI e precisam da chave em `~/.config/skydive/openai_key` ou em `OPENAI_API_KEY`). O verificador de resultado (`src/skydive/verifier.py`) tem testes com um cliente HTTP falso; para experimentar outro modelo de decisão no OpenRouter, use `SKYDIVE_VERIFIER_MODEL` (por exemplo `google/gemini-decision-2`) e `SKYDIVE_VERIFIER_FALLBACK`.

## Regras de ouro

- **Nada de rede nos testes automáticos.** Use `FakeScreen`, `RecordingPlanner`, `ScriptedPlanner` e `MockOpener`.
- **Nunca rode testes ao vivo na tela de outra pessoa.** Use a janela `Skydive Test Lab` (`tests/SkydiveTestLab.swift`), que é flutuante, cobre só o centro da tela e registra o que recebeu em um arquivo temporário.
- **Segurança faz parte da mudança.** Se mexer em validação, confirmação, parada ou takeover, adicione um teste que falharia sem a proteção. A trava de confirmação pelo rótulo do botão (`RISKY_ELEMENT_RE` em `safety.py`) é uma delas.
- **Acessibilidade sem foto nos testes.** Use `FakeScreen(elements=[...])` para exercitar o caminho de texto; ele não tira capturas e registra `ax_press`/`ax_focus` em `ax_actions`. O teste ao vivo do caminho real é `scripts/live_sandbox_test.sh`, e o comparativo foto contra elementos é `scripts/bench_live_ax.py` (gasta chamadas reais).
- **Texto para pessoas em português claro.** Nomes internos, logs de depuração e comentários podem ficar em inglês ou português, mas o que aparece no painel e no CLI deve soar natural em português.
- **Sem código copiado de terceiros.** Ideias podem ser creditadas em `docs/RESEARCH.md`; o código entra sob MIT e original.

## Teste ao vivo seguro

O ajudante nativo precisa de permissões de Acessibilidade, Gravação de Tela e Monitoramento de Entrada. Para exercitar cliques e digitação de verdade sem tocar nos seus apps:

```bash
make setup
swiftc -O tests/SkydiveTestLab.swift -o bin/skydive-test-lab -framework AppKit
SKYDIVE_TEST_LOG=/tmp/skydive-test-lab.log ./bin/skydive-test-lab &
LAB_PID=$!
sleep 1.5
export OPENROUTER_API_KEY="sua-chave"   # ou OPENAI_API_KEY / ANTHROPIC_API_KEY com --provider
.venv/bin/skydive run "Clique no botão laranja 'Clique aqui' e depois digite 'Skydive funcionou' no campo de texto." --live
cat /tmp/skydive-test-lab.log
kill "$LAB_PID"
```

Ou use `scripts/live_sandbox_test.sh`, que faz o mesmo com atalhos, digitação com acento, Enter e rolagem. Ele **gasta uma chamada real ao modelo** e só deve ser rodado por quem configurou a chave. Para comparar antes e depois do ajudante persistente e da conexão reaproveitada na mesma tarefa, `scripts/bench_live_ab.py` roda 3 tarefas de cada lado, alternadas, e confere o texto no registro da janela; ele gasta cerca de 12 chamadas ao modelo e também só deve ser rodado por quem configurou a chave. `scripts/bench_live_ax.py` compara foto e Acessibilidade e aceita `--provider openrouter|openai|anthropic`, `--model` e `--modes foto|elementos|ambos`; também gasta chamadas reais. Os testes ao vivo usam `SKYDIVE_TEST_STAY_FRONT=1` no laboratório: ele volta para a frente se outra janela roubar o foco, e o medidor se recusa a rodar se a janela de teste não estiver ativa. Não rode esses testes enquanto estiver usando o mouse, porque o próprio Skydive pausa a tarefa ao detectar movimento físico (`paused_takeover`) e a rodada fica incompleta.

## Antes de abrir um pull request

1. `make test` passa.
2. `python -m compileall -q src tests` não acusa erro.
3. Se mudou a interface, confira o painel em 1512 × 786 e em 380 × 700 (sem rolagem horizontal).
4. Se mudou algo de desempenho, rode `scripts/bench_local.py` (e opcionalmente `--live`) e atualize `docs/BENCHMARKS.md` com data e máquina.
5. Descreva o que mudou, por que, e o que ficou de fora.

Ao contribuir, você concorda em licenciar sua contribuição sob a licença MIT deste repositório.
