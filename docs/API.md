# API local e uso em outras soluções

O painel sobe um servidor HTTP em `127.0.0.1:8787` por padrão. Ele é a forma mais simples de dar olhos e mãos a outro app, script ou agente.

- **Só local**: não há autenticação porque o servidor escuta apenas na interface de loopback. Não mude `SKYDIVE_HOST` para `0.0.0.0` sem colocar uma camada de autenticação na frente.
- **Uma tarefa por vez**: existe um único desktop. Um segundo `POST /api/tasks` enquanto há tarefa ativa devolve `409`.
- **Sem persistência**: tarefas e imagens ficam em memória e são descartadas quando o servidor fecha. As 30 tarefas mais recentes ficam disponíveis para consulta.
- **Provedor fixo por servidor**: `POST /api/tasks` não escolhe provedor nem modelo; isso é definido ao subir o `serve` (ou pelas variáveis `SKYDIVE_PROVIDER`, `SKYDIVE_MODEL` etc.). O status informa `provider`, `model` e `fallback_model`.

## Subir o servidor

```bash
.venv/bin/skydive serve                      # modelo real, porta 8787
.venv/bin/skydive serve --port 9000          # outra porta
.venv/bin/skydive serve --provider openai     # OpenAI direto (usa OPENAI_API_KEY)
.venv/bin/skydive serve --provider anthropic  # Anthropic (Claude) direto (usa ANTHROPIC_API_KEY)
.venv/bin/skydive serve --fake --open        # demonstração offline, sem tela real
```

## Endpoints

| Método | Caminho | Para quê |
| --- | --- | --- |
| `GET` | `/` | Painel local. |
| `GET` | `/api/status` | Versão, provedor, modelo, reserva, backend, permissões, limites e tarefa ativa. |
| `GET` | `/api/tasks` | Até 15 tarefas recentes, mais nova primeiro. |
| `POST` | `/api/tasks` | Inicia uma tarefa. |
| `GET` | `/api/tasks/{id}` | Estado completo, eventos, ações, tempos e URL da prévia. |
| `GET` | `/api/tasks/{id}/frame` | Último JPEG capturado (enquanto a tarefa está na memória). |
| `POST` | `/api/tasks/{id}/confirm` | Aprova ou nega uma tarefa que está em `waiting_confirmation`. |
| `POST` | `/api/tasks/{id}/stop` | Pede para parar. |

### `POST /api/tasks`

Corpo JSON:

```json
{
  "task": "role para baixo",
  "mode": "live",
  "max_steps": 12,
  "confirmed": false
}
```

| Campo | Obrigatório | Descrição |
| --- | --- | --- |
| `task` | sim | Texto de 1 a 2000 caracteres. É a mensagem nova; atalhos e checagens de risco olham só para ela. |
| `mode` | não | `"dry_run"` (padrão) ou `"live"`. Em `dry_run`, o primeiro lote é mostrado mas nada é executado. |
| `max_steps` | não | Inteiro de 1 a 40; padrão da configuração (12). |
| `confirmed` | não | `true` pula a confirmação inicial de risco. Use só quando quem chamou já obteve aprovação humana para aquela ação. |
| `context` | não | Texto de até 4000 caracteres com turnos anteriores da conversa (quem falou e o quê). O planejador recebe esse bloco antes da mensagem nova para entender correções e continuações; atalhos e trava de risco continuam usando só `task`. O app nativo limita esse texto a ~3400 caracteres (até 8 mensagens recentes mais um resumo curto das antigas). |

Resposta `202 Accepted` com o snapshot inicial da tarefa, incluindo `id`. Início imediato; acompanhe por `GET /api/tasks/{id}`.

Erros: `400` para campo inválido, `409` se já houver tarefa ativa, `413` para corpo acima de 64 KB.


Exemplo com contexto de conversa (o app nativo envia assim):

```json
{
  "task": "não, eu quero o aplicativo",
  "mode": "live",
  "context": "Mensagens recentes:\nPessoa: abra o ChatGPT\nSkydive: abri o site chatgpt.com no Chrome"
}
```

### `GET /api/tasks/{id}`

Exemplo reduzido de uma tarefa ao vivo concluída:

```json
{
  "id": "e97a4e83afc3",
  "task": "Clique no campo de texto e digite 'Servidor ao vivo'.",
  "mode": "live",
  "fake": false,
  "status": "done",
  "elapsed_ms": 5282.3,
  "events": [
    {"type": "start", "message": "Tarefa recebida", "detail": "...", "elapsed_ms": 0.1},
    {"type": "plan", "message": "Plano do modelo", "detail": "...", "elapsed_ms": 1870.2, "data": {"source": "model", "step": 1, "actions": 2}},
    {"type": "action", "message": "Ação executada", "detail": "Clicar com o botão esquerdo 1x em (615, 329)", "elapsed_ms": 1910.1, "data": {"type": "click", "ms": 51.0}},
    {"type": "verification", "message": "Conferi o resultado", "detail": "97% de chance de estar concluído; 1% de precisar de informação sua; 100% de pedir ação no computador", "elapsed_ms": 5220.0, "data": {"goal_probability": 0.97, "needs_user_probability": 0.01, "requires_action_probability": 1.0, "goal_achieved": true, "needs_user": false, "model": "typesafe/jev-1.16-20261216"}},
    {"type": "say", "message": "Skydive", "detail": "O campo de texto já contém exatamente 'Servidor ao vivo' (97% de confiança).", "elapsed_ms": 5220.0},
    {"type": "result", "message": "Concluído", "detail": "Nenhuma ação foi necessária.", "elapsed_ms": 5281.0}
  ],
  "actions": [
    {"type": "click", "x": 407, "y": 333, "button": "left", "clicks": 1, "sx": 615.0, "sy": 329.0, "status": "done"}
  ],
  "say": "O campo de texto já contém exatamente 'Servidor ao vivo', tarefa concluída.",
  "error": "",
  "pending_reason": "",
  "timings": {
    "total_ms": 1920.4, "capture_ms": 0.0, "ax_ms": 41.2, "planner_ms": 1320.5,
    "actions_ms": 78.0, "settle_ms": 280.0, "elements_steps": 2,
    "model_calls": 2, "fast_path": false, "verifier_ms": 238.0, "verifier_calls": 1,
    "steps": [
      {"step": 1, "source": "elements", "capture_ms": 0.0, "ax_ms": 38.0, "planner_ms": 690.1, "actions_ms": 78.0, "settle_ms": 280.0},
      {"step": 2, "source": "elements", "capture_ms": 0.0, "ax_ms": 3.2, "planner_ms": 630.4, "actions_ms": 0.0, "settle_ms": 0.0}
    ]
  },
  "confidence": 0.97,
  "verification": {
    "answered": true, "goal_probability": 0.97, "needs_user_probability": 0.01,
    "requires_action_probability": 1.0, "threshold": 0.8, "goal_achieved": true,
    "needs_user": false, "requires_action": true, "model": "typesafe/jev-1.16-20261216",
    "latency_ms": 238.0, "cost": 0.0000074, "error": "", "source": "decision_model"
  },
  "source": "model",
  "model": "qwen/qwen4-35b-a3b",
  "steps": 3,
  "frame_version": 3,
  "frame_url": "/api/tasks/e97a4e83afc3/frame"
}
```

`confidence` é a probabilidade (0 a 1) de o pedido ter sido cumprido, medida pelo modelo de decisão depois das ações; fica `null` quando não houve verificação (simulação, conversa sem ação, verificador desligado ou indisponível). `verification` traz as três probabilidades (`goal_probability`, `needs_user_probability`, `requires_action_probability`), o limite usado, o modelo, a latência e o custo estimado. O `verification_ms`/`verifier_calls` em `timings` mostram quanto custou a checagem. Quando o verificador responde que o objetivo já está cumprido (acima do limite, 0,80 por padrão), uma pergunta redundante do planejador é descartada e o texto final pode trazer a confiança entre parênteses; quando não está cumprido e não falta informação sua, o agente devolve a evidência ao planejador em vez de perguntar. A checagem é opcional (`SKYDIVE_VERIFIER=off` desliga) e nunca substitui a confirmação de ações de risco.

Os nomes e exemplos acima são ilustrativos; valores exatos variam por execução. Neste exemplo o passo foi resolvido pela Acessibilidade, sem foto: `actions` teria algo como `{"type": "ax_press", "id": 6, "role": "Button", "label": "Clique aqui", "status": "done"}` e o evento `plan` viria com `"via": "elements"`. Quando o passo usa a foto, `timings.elements_steps` fica em 0, `ax_ms` fica em 0, `capture_ms` sobe e cada entrada de `timings.steps` tem `"source": "vision"` com `ax_ms: 0.0`. Os totais são a soma dos passos: `ax_ms` é o tempo lendo a Acessibilidade, `capture_ms` o da foto, `planner_ms` o das chamadas ao modelo, `actions_ms` o das ações e `settle_ms` o das pausas.

Estados possíveis:

| Status | Significado | É final? |
| --- | --- | --- |
| `queued` | Criada, aguardando a thread começar. | não |
| `running` | Trabalhando. | não |
| `waiting_confirmation` | Parou pedindo aprovação. `pending_reason` explica. | não |
| `done` | Terminou (ou simulação mostrou o primeiro lote). | sim |
| `cancelled` | A pessoa negou a confirmação. | sim |
| `stopped` | Parada pedida por `stop`. | sim |
| `needs_user` | O modelo devolveu uma pergunta em vez de agir. | sim |
| `needs_confirmation` | Usado quando o agente roda sem callback de confirmação (não ocorre no servidor; ocorre na API Python). | sim |
| `paused_takeover` | O mouse físico se moveu durante a tarefa ao vivo. | sim |
| `max_steps` | Limite de passos atingido sem `done`. | sim |
| `error` | Falha de rede, modelo, permissão ou ação. `error` descreve. | sim |

Tipos de evento: `start`, `plan`, `action`, `verification`, `confirmation`, `say`, `result`, `takeover`, `info`, `error`.

### `POST /api/tasks/{id}/confirm`

```json
{"approve": true}
```

Só funciona com a tarefa em `waiting_confirmation`; caso contrário devolve `409`. `approve: false` cancela sem executar nada e leva a `cancelled`. A aprovação vale para a tarefa atual.

### `POST /api/tasks/{id}/stop`

Interrompe a tarefa. Se estiver esperando confirmação, ela termina como `stopped`; se estiver dormindo entre passos, para no próximo ponto de verificação. Uma chamada de modelo já em andamento não é abortada na rede: ela termina (ou estoura o tempo limite) e só então o agente para antes de agir.

## Exemplo em JavaScript

```javascript
const base = "http://127.0.0.1:8787";

async function skydive(task, mode = "dry_run") {
  let response = await fetch(`${base}/api/tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task, mode }),
  });
  if (!response.ok) throw new Error((await response.json()).error);
  let snapshot = await response.json();

  while (!["done", "error", "cancelled", "stopped", "needs_user", "max_steps", "paused_takeover"].includes(snapshot.status)) {
    await new Promise((resolve) => setTimeout(resolve, 350));
    snapshot = await (await fetch(`${base}/api/tasks/${snapshot.id}`)).json();

    if (snapshot.status === "waiting_confirmation") {
      // Nunca aprove automaticamente uma ação de risco vinda do modelo.
      // Mostre snapshot.pending_reason para uma pessoa e envie a decisão dela.
      const approve = await askHuman(snapshot.pending_reason);
      await fetch(`${base}/api/tasks/${snapshot.id}/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approve }),
      });
    }
  }
  return snapshot;
}
```

## Usar como biblioteca Python

```python
from skydive.agent import Agent
from skydive.config import Settings
from skydive.planner import build_planner
from skydive.screen import MacScreen

settings = Settings.from_env()          # ou Settings.from_env(provider="openai")
events = []
agent = Agent(
    MacScreen(settings),
    build_planner(settings),            # escolhe OpenRouter, OpenAI ou Anthropic pelo provedor
    settings,
    on_event=events.append,
    confirm_callback=lambda reason: input(f"{reason} [s/N] ").lower().startswith("s"),
)
result = agent.run("Clique no botão azul e digite: pronto", mode="live", confirmed=False)
print(result.status, result.say, result.actions, result.timings)
```

`build_planner(settings)` devolve `OpenRouterPlanner` para `openrouter` (chat completions compatível com OpenRouter) e para `openai` (chat completions direto, com `max_completion_tokens`, sem temperatura nem campos só do OpenRouter), e `AnthropicPlanner` para `anthropic` (Messages API, com chave em `x-api-key`). Os três leem a chave da variável indicada em `settings.api_key_env`, aceitam `elements` ou `frame`, fazem reserva para o modelo secundário e reutilizam a conexão. Os nomes de modelo e as chaves seguem a tabela do [README](../README.md#configuração).

Para integrar outro modelo, implemente um objeto com o método:

```python
def plan(self, task, frame, history, step, max_steps, confirmed_notes=None, last_error="",
         elements=None, app_name="", window="") -> PlannerReply:
    ...
```

`PlannerReply` está em `skydive.planner`. Há dois formatos de observação: quando `elements` vem preenchido, `frame` é `None` e a lista de elementos da Acessibilidade deve ser formatada em texto (o `format_elements` de `planner.py` já faz isso); quando `elements` é `None`, `frame` é a foto e `frame.jpeg` contém os bytes JPEG (`frame.b64` já devolve o base64 para montar um `data:` URL). O planejador deve devolver texto JSON no formato do contrato descrito em [ARCHITECTURE.md](ARCHITECTURE.md); em passo de elementos, use `ax_press` e `ax_focus` com ids da lista atual.

Para integrar outra tela ou sistema operacional, implemente um objeto com `doctor()`, `capture()`, `cursor()`, `run_native(actions)` e `open_target(target)`. Para participar do caminho por elementos, opcionalmente implemente também `accessibility()` (devolve `{"ok": true, "elements": [...], "app": "...", "window": "..."}`) e `ax_act("press" | "focus", id)` (devolve `{"ok": true, "ms": ...}` ou levanta `PlanExecutionError`). Sem esses dois métodos, ou com `SKYDIVE_AX=vision`, o agente usa só a foto. `FakeScreen`, em `screen.py`, é um exemplo completo: aceita `elements=[...]` no construtor e registra chamadas de `ax_act` em `ax_actions`.
