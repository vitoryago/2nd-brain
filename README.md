# Skydive Open Source

**Seu computador, no seu ritmo.** Um núcleo aberto e enxuto de controle do computador por texto ou voz, feito para rodar no seu Mac e para ser usado como motor em outras soluções.

O Skydive lê botões e campos pela Acessibilidade do Mac e só tira uma foto quando a janela não oferece controles. Ele fala direto com **OpenRouter, OpenAI e Anthropic (Claude)**, planeja em lotes, executa cliques e digitação de verdade e pede a sua confirmação antes de qualquer ação de risco, inclusive quando o botão tem nome perigoso. Tarefas simples, como rolar a página, abrir um app, trocar de aba ou digitar um texto, funcionam como atalhos instantâneos e **não chamam nenhum modelo**.

> Versão **0.1.0 (alfa)**. É uma base funcional e testada, não um clone completo do produto da OpenAI. Veja [o que já funciona](#o-que-já-funciona) e [o que ainda não existe](#o-que-ainda-não-existe).

![Painel local do Skydive Open Source](docs/assets/painel.png)

## Por que mais um?

Porque a maioria das alternativas abertas que surgiram em dezembro de 2026 é pesada, cheia de camadas, ou exige um app nativo gigante. O Skydive Open Source começa pelo que mais importa para quem quer velocidade e reaproveitamento:

- **Atalhos sem modelo** para o dia a dia, com resposta em dezenas de milissegundos.
- **Texto antes de pixels**: botões, links e campos vêm da Acessibilidade do Mac em texto, sem foto e sem tokens de imagem. O modelo de visão só entra quando a janela não expõe controles, com plano em lotes de até 4 ações.
- **Três provedores prontos**: OpenRouter (padrão, com o Qwen rápido), OpenAI e Anthropic (Claude) direto, cada um com modelo principal e reserva. Trocar de provedor é uma opção (`--provider` ou `SKYDIVE_PROVIDER`), sem mexer no resto do motor.
- **Captura direta com ScreenCaptureKit** e mãos em Swift mínimo, sem Electron e sem dependências Python obrigatórias.
- **API HTTP local e código Python importável** para outras soluções usarem o mesmo motor.
- **Segurança legível**: ações de risco, senhas, dinheiro, exclusão e publicação pedem um “sim” humano, e a trava confere o rótulo real do botão que será pressionado.

A pesquisa que orientou essas escolhas está em [docs/RESEARCH.md](docs/RESEARCH.md).

## O que já funciona

- **Painel local** em `http://127.0.0.1:8787` com modo **Simular** e modo **Agir no computador**, diário de bordo, prévia da tela, confirmação e botão de parar.
- **Atalhos instantâneos em português e inglês**: rolar para cima/baixo, topo/fim, nova aba, fechar aba, copiar, colar, salvar, desfazer, selecionar tudo, zoom, abrir apps conhecidos, abrir sites `http(s)` e digitar texto literal.
- **Agente que lê texto antes de fotos**: a cada passo, o ajudante lista os botões, links, campos e textos da janela em foco pela Acessibilidade do Mac. Se houver controles úteis, o modelo recebe só essa lista em texto, sem foto, e responde com ações por id (`ax_press`, `ax_focus`) ou teclado.
- **Visão como reserva**: quando a janela não expõe controles úteis (um canvas, um jogo, um app que não responde) ou com `SKYDIVE_AX=vision`, ele tira uma foto da tela principal e planeja por coordenadas, como antes.
- **Provedores de modelo**: OpenRouter (`qwen/qwen4-35b-a3b`, reserva `openai/gpt-6.1-terra`), OpenAI direto (`gpt-5.4-mini`, reserva `gpt-6.1-terra`) e Anthropic direto (`claude-sonnet-5-5`, reserva `claude-sonnet-5-6`). Cada adaptador aceita o passo só com texto ou com foto e reaproveita a conexão entre chamadas. Em 31/12 os três responderam tarefas reais na janela de teste; veja [docs/BENCHMARKS.md](docs/BENCHMARKS.md).
- **Rápido nos detalhes**: o ajudante nativo fica ligado durante a tarefa (sem abrir um processo a cada foto ou clique), a conexão com o provedor é reaproveitada entre passos, e a pausa entre passos acorda na hora quando você pede para parar. Os tempos de acessibilidade, captura, modelo, ações e pausa aparecem separados por passo.
- **Confirmação humana** para publicar, enviar, comprar, pagar, apagar, instalar, mexer em conta, senhas ou atalhos perigosos. No caminho por Acessibilidade, o rótulo real do botão também é conferido: “Finalizar compra”, “Pagar agora”, “Enviar” ou “Excluir” disparam a confirmação mesmo numa tarefa escrita de forma inocente, como “clique no botão laranja”. O modelo também pode pedir confirmação por conta própria.
- **Pausa quando você mexe no mouse** durante uma tarefa ao vivo.
- **Parar** pelo painel, pelo botão, por `Esc` na página, por `Ctrl+C` no Terminal ou por `POST /api/tasks/{id}/stop`.
- **Voz**: a leitura da resposta final funciona com a voz do Mac (`--voice`) ou do navegador (botão **Voz**). O painel mostra o botão de microfone quando o navegador oferece reconhecimento de voz, mas a captura por microfone ainda não foi validada com fala real nesta versão.
- **API local** para criar tarefas, acompanhar eventos, aprovar, cancelar, parar e obter a prévia.
- **Modo demonstração offline** (`--fake` / `make demo`) sem chave, sem rede e sem tocar na tela.
- **198 testes automáticos** cobrindo atalhos, planos, segurança, trava pelo rótulo do botão, caminho por Acessibilidade e queda para a foto, laço do agente, tempos por passo, conexão reaproveitada, provedores OpenRouter/OpenAI/Anthropic, fallback de modelo, CLI e API.

## O que ainda não existe

- Captura de voz **dentro do núcleo** para o Terminal e fala real no microfone do painel: o botão aparece quando o navegador oferece reconhecimento de voz, mas não foi validado com áudio de microfone nesta versão. No Terminal, a entrada é por texto; a resposta falada já funciona.
- Áudio e vídeo em tempo real, como no Skydive da OpenAI. Aqui cada passo usa a lista de elementos da Acessibilidade ou uma foto da tela, e o modelo escolhido.
- Leitura da página do navegador em texto (DOM) e OCR local: o caminho por Acessibilidade do Mac já existe, mas foi validado só na janela de teste; ainda não medimos como Safari, Chrome, apps Electron e apps nativos de terceiros expõem seus botões. Para compras e formulários no navegador, a página precisa aparecer nessa árvore; se não aparecer, o Skydive volta para a foto.
- Janela nativa de barra de menu, desenho/ anotações por cima dos apps, ou modo “guia” apontando sem clicar.
- Suporte a Windows, Linux ou múltiplos monitores (esta versão usa só o monitor principal no macOS).
- Servidor MCP pronto. A API HTTP já permite integrar; o MCP está no roteiro.
- Um classificador de risco estatístico. A proteção atual é uma lista de palavras na tarefa e no rótulo do botão pressionado, mais o pedido de confirmação feito pelo modelo. Não é uma garantia contra todos os casos, e o caminho por foto não tem a checagem de rótulo.

## Começo rápido

Requisitos: **macOS 14 ou mais recente**, Apple Silicon (testado em macOS 26.7.3, M4 Pro), Python 3.10+ e as Ferramentas de Linha de Comando da Apple (`xcode-select --install`) para compilar o ajudante em Swift. Nenhum pacote Python externo é obrigatório para usar.

```bash
cd skydive
make setup
.venv/bin/skydive doctor
```

Para ver algo funcionando sem chave e sem clicar em nada:

```bash
make demo
# ou o painel em modo demonstração:
make serve-demo
```

Para usar o modelo de verdade, exporte a chave do provedor escolhido (veja [Configuração](#configuração)):

```bash
export OPENROUTER_API_KEY="sua-chave"   # provedor padrão
make serve

# OpenAI direto:
export OPENAI_API_KEY="sua-chave"
.venv/bin/skydive serve --provider openai

# Anthropic (Claude) direto:
export ANTHROPIC_API_KEY="sua-chave"
.venv/bin/skydive serve --provider anthropic
```

O painel abre em `http://127.0.0.1:8787`. Comece no modo **Simular**; quando gostar do plano, troque para **Agir no computador**.

### Pelo Terminal

```bash
# Simular (padrão): mostra o plano sem clicar
.venv/bin/skydive run "Clique no botão New chat"
.venv/bin/skydive run "role para baixo"

# Agir de verdade
.venv/bin/skydive run "role para baixo" --live
.venv/bin/skydive run "Clique no campo de busca e digite: skydive" --live
.venv/bin/skydive run "abra o Safari" --live

# Ver tudo em JSON
.venv/bin/skydive run "nova aba" --live --json
```

O padrão é **simular**. Sem `--live`, nada é clicado ou digitado.

## Permissões no Mac

O `skydive doctor` mostra o que está ligado e o que falta. O Terminal (ou o app de onde o Skydive roda) precisa de:

- **Gravação de Tela** para ver o monitor principal.
- **Acessibilidade** para clicar, digitar e enviar teclas.
- **Monitoramento de Entrada** para ler teclado e mouse (usado para detectar movimento físico e atalhos).

Ligue em **Ajustes do Sistema > Privacidade e Segurança**. Depois de mudar, feche e abra o Terminal de novo. Se você já usa o OpenCode/OpenBot com controle do computador, essas permissões podem já estar dadas ao processo.

## Configuração

Tudo tem um padrão e pode ser mudado por variável de ambiente. Veja [.env.example](.env.example). Nunca coloque chaves no repositório.

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `SKYDIVE_PROVIDER` | `openrouter` | `openrouter`, `openai` ou `anthropic`. Também dá para passar `--provider` no `run`, no `serve` e no `doctor`. |
| `OPENROUTER_API_KEY` | — | Chave do OpenRouter (provedor padrão). Sem chave, atalhos e modo demo continuam funcionando. |
| `OPENAI_API_KEY` | — | Chave usada quando o provedor é `openai`. |
| `ANTHROPIC_API_KEY` | — | Chave usada quando o provedor é `anthropic`. |
| `SKYDIVE_MODEL` | padrão do provedor | Sobrescreve o modelo principal. |
| `SKYDIVE_FALLBACK_MODEL` | padrão do provedor | Sobrescreve o modelo reserva; vazio desliga a reserva. |
| `SKYDIVE_API_BASE` | padrão do provedor | Endpoint da API; útil para um gateway compatível. |
| `SKYDIVE_API_KEY_ENV` | padrão do provedor | Nome da variável de ambiente que guarda a chave. |
| `SKYDIVE_AX` | `auto` | `auto` lê botões e campos pela Acessibilidade e só tira foto se não houver controles úteis; `vision` força a foto em todo passo; `off` desliga a leitura por Acessibilidade. |
| `SKYDIVE_REASONING` | `low` | Esforço de raciocínio: `low`, `medium`, `high` ou `off`. |
| `SKYDIVE_ROUTING` | `throughput` | Preferência de rota do OpenRouter: `throughput`, `price`, `latency` ou `off`. |
| `SKYDIVE_MAX_STEPS` | `12` | Limite de passos do modelo por tarefa. |
| `SKYDIVE_MAX_ACTIONS` | `4` | Ações por lote. |
| `SKYDIVE_SETTLE_MS` | `280` | Pausa após um lote antes de tirar nova foto. |
| `SKYDIVE_LAUNCH_SETTLE_MS` | `900` | Pausa depois de abrir um app ou site. |
| `SKYDIVE_VOICE` | desligado | `1` liga a fala da resposta final pelo comando `say` do Mac. |
| `SKYDIVE_HOST` / `SKYDIVE_PORT` | `127.0.0.1` / `8787` | Onde o painel local escuta. |

Modelos e endereços padrão por provedor:

| Provedor | Modelo principal | Reserva | Endereço |
| --- | --- | --- | --- |
| `openrouter` | `qwen/qwen4-35b-a3b` | `openai/gpt-6.1-terra` | `https://openrouter.ai/api/v1` |
| `openai` | `gpt-5.4-mini` | `gpt-6.1-terra` | `https://api.openai.com/v1` |
| `anthropic` | `claude-sonnet-5-5` | `claude-sonnet-5-6` | `https://api.anthropic.com/v1` |

Usando OpenAI ou Anthropic direto:

```bash
# OpenAI
export OPENAI_API_KEY="sua-chave"
.venv/bin/skydive doctor --provider openai
.venv/bin/skydive run "role para baixo" --provider openai --live

# Anthropic (Claude)
export ANTHROPIC_API_KEY="sua-chave"
.venv/bin/skydive run "role para baixo" --provider anthropic --live

# Outro modelo do mesmo provedor, só nesta tarefa:
.venv/bin/skydive run "role para baixo" --provider anthropic --model claude-opus-5-6 --live
```

`SKYDIVE_AX=vision` força o caminho por foto; `SKYDIVE_REASONING` e `SKYDIVE_ROUTING` só valem para o OpenRouter (a OpenAI direta recusa o campo `reasoning` e a Anthropic usa outro formato de pedido). Ainda é possível apontar `SKYDIVE_API_BASE` para outro serviço compatível com OpenAI; nesse caso o adaptador de chat completions continua sendo usado.

## Usar em outras soluções

O mesmo motor atende pelo Terminal, por importação Python e por HTTP local. O jeito mais simples de reaproveitar é subir o painel uma vez e chamar a API de qualquer app, script ou agente:

```bash
curl -s http://127.0.0.1:8787/api/tasks \
  -H 'Content-Type: application/json' \
  -d '{"task":"role para baixo","mode":"live"}'
# {"id":"...","status":"queued",...}

curl -s http://127.0.0.1:8787/api/tasks/COLE_O_ID
# acompanhe até status "done"; eventos e tempos vêm junto
```

Em Python, sem passar pelo servidor:

```python
from skydive.agent import Agent
from skydive.config import Settings
from skydive.planner import build_planner
from skydive.screen import MacScreen

settings = Settings.from_env()
agent = Agent(MacScreen(settings), build_planner(settings), settings)
result = agent.run("abra o Safari e pesquise passagens", mode="dry_run")
print(result.status, result.actions)
```

A referência completa de endpoints, estados e exemplos em JavaScript está em [docs/API.md](docs/API.md).

## Segurança e privacidade

- **Simular é o padrão** no Terminal e no painel. `--live` e o botão **Agir no computador** são escolhas explícitas.
- **Confirmação antes de risco**: tarefas que mencionam enviar, publicar, comprar, pagar, transferir, apagar, instalar, senhas, cartão e afins param antes de qualquer ação ao vivo. No caminho por Acessibilidade, o rótulo real do botão a pressionar também é conferido; botões sem nome não são oferecidos. O modelo também é instruído a pedir confirmação e nunca digitar senhas, e o ajudante nunca lê o valor de campos de senha.
- **Você no comando**: mexer no mouse durante a tarefa ao vivo pausa o agente; `Parar`/`Esc`/`Ctrl+C` encerram. Se você pedir para o modelo fazer algo que exige uma decisão sua, ele pergunta em vez de adivinhar.
- **Privacidade**: o que sai para o provedor do modelo é uma de duas coisas: a foto reduzida para cerca de 1280 px de largura, quando o passo é por visão, ou a lista em texto dos botões, campos e textos visíveis da janela, quando o passo é por Acessibilidade (o valor de campos de senha nunca é lido). Nada disso é gravado em disco pelo Skydive, e só vai para o provedor configurado. O servidor escuta só em `127.0.0.1`.
- **Limites conhecidos**: a proteção de risco é baseada em palavras na tarefa e, no caminho por Acessibilidade, no rótulo do botão, além do julgamento do modelo. Ela pode errar para mais (pedir confirmação sem precisar) ou para menos (não reconhecer uma ação perigosa descrita de forma indireta, um ícone sem nome ou um botão chamado apenas “OK”). Use o modo Agir com supervisão, principalmente nas primeiras vezes. `--yes` pula a confirmação e só deve ser usado por quem já recebeu aprovação para a ação.

Mais detalhes em [SECURITY.md](SECURITY.md).

## Arquitetura em uma olhada

```mermaid
flowchart LR
    U[Você ou outro app] --> C[skydive CLI / painel local / HTTP]
    C --> F{Atalho conhecido?}
    F -->|sim| N[Nativo Swift: teclas, clique, rolagem, digitação]
    F -->|não| A[Acessibilidade do Mac: botões e campos em texto]
    A -->|tem controles úteis| P[Modelo em lotes, só texto, sem foto]
    A -->|não tem| V[ScreenCaptureKit: foto da tela] --> P2[Modelo em lotes, com foto]
    P --> G[Validação + trava de confirmação, inclusive pelo rótulo do botão]
    P2 --> G
    G -->|aprovado| N
    N --> A
    C --> R[Resultado, eventos e tempos]
```

- `src/skydive/fastpath.py`: reconhece comandos instantâneos.
- `src/skydive/safety.py`: valida o JSON do modelo, resolve ids da Acessibilidade e decide quando pedir confirmação, inclusive pelo rótulo do botão.
- `src/skydive/screen.py`: leitura e ações por Acessibilidade, captura com ScreenCaptureKit (via ajudante nativo) e fallback com `screencapture`.
- `src/skydive/planner.py`: adaptadores OpenRouter, OpenAI e Anthropic, fábrica `build_planner`, fallback e prompt dos dois modos de observação.
- `src/skydive/agent.py`: o laço olhar (Acessibilidade ou foto) → planejar → confirmar → agir.
- `src/skydive/server.py` e `ui.html`: painel e API local.
- `native/SkydiveNative.swift`: leitura e ações por Acessibilidade, captura, cliques, teclado, rolagem e arrasto.
- `src/skydive/cli.py`: `run`, `serve`, `doctor`, `demo` e `version`.

Detalhes em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Medições desta versão

Máquina de teste: Apple M4 Pro, 48 GB de RAM, macOS 26.7.3, tela principal de 1512 × 982 pontos. Números de 30 e 31/12/2026; são medições locais, não um ranking universal. As linhas de captura, atalhos e da comparação antes/depois são de 30/12 às 18h06; as de Acessibilidade, das 18h21 às 18h23; as de provedores e modelos, de 31/12.

| O quê | Resultado |
| --- | --- |
| Captura de tela (10 vezes, já aquecida, ajudante ligado) | mediana **75 ms** (73 a 77 ms); antes, com um processo por foto: 198 ms |
| Atalho `role para baixo` simulado, só o núcleo | mediana **71 ms**; Terminal completo **150 ms** |
| Atalho `role para baixo` ao vivo, só o núcleo | mediana **123 ms**; Terminal completo **211 ms** |
| Escrever no campo da janela de teste: antes, 3 rodadas | mediana **5,62 s**, pior **6,97 s**, acertos **3/3** |
| Escrever no campo da janela de teste: depois, 3 rodadas | mediana **4,76 s**, pior **5,45 s**, acertos **3/3** |
| Leitura por Acessibilidade da janela de teste, já aquecida | **4,5 a 8,3 ms**; primeira leitura de um app recém-aberto: cerca de 55 ms |
| Escrever no campo: caminho por foto, 3 rodadas | mediana 3,60 s, pior 3,74 s, acertos 3/3, 2 chamadas por rodada |
| Escrever no campo: caminho por Acessibilidade, 3 rodadas | mediana **1,92 s**, pior **2,89 s**, acertos **3/3**, 2 chamadas por rodada, nenhuma foto |
| Clicar no botão e escrever no campo: caminho por foto, 3 rodadas | mediana 4,17 s, pior 12,27 s, acertos 1/3 (o texto entrou; nas outras o clique errou o alvo) |
| Clicar no botão e escrever no campo: caminho por Acessibilidade, 3 rodadas | mediana **2,98 s**, pior **3,36 s**, acertos **3/3**, 2 chamadas por rodada, nenhuma foto |
| Escrever no campo só com texto (3 rodadas, 31/12): Qwen no OpenRouter · Claude Sonnet 5.5 · GPT-5.4 mini | mediana **1,82 s** · **2,58 s** · **2,91 s**; acertos **3/3** nos três |
| `role para baixo` simulado no servidor já ligado (primeira versão) | 75 ms de núcleo, 111 ms de ponta a ponta no HTTP |
| `pressione esc` ao vivo no servidor já ligado (primeira versão) | 207 ms de núcleo, 216 ms de ponta a ponta no HTTP |
| Uma chamada ao modelo `qwen/qwen4-35b-a3b` (visão, JSON, `reasoning=low`) | mediana **1,14 s** em 6 chamadas de triagem (0,95 a 1,58 s) |
| Simulação de uma tarefa com o modelo pelo painel (primeira versão) | **2,15 s** (1,86 s de modelo, 0,22 s de tela) |
| Tarefa ao vivo com 3 passos pelo painel (primeira versão) | **5,28 s** (3,22 s de modelo, 0,59 s de tela, 0,27 s de ações) |

Os testes ao vivo usaram uma janela de teste própria; o registro da janela confirmou o clique e o texto final, não o “concluído” do modelo. O script `scripts/bench_live_ab.py` repete a comparação antes/depois do ajudante e da conexão; o `scripts/bench_live_ax.py` compara foto contra Acessibilidade na mesma tarefa. Metodologia, contas por etapa e o que não deu certo em [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## Testes

```bash
make test
```

Roda 198 testes sem rede, sem chave e sem tocar na tela. Para testar de verdade o ajudante nativo em uma janela segura, veja `tests/SkydiveTestLab.swift`, `scripts/live_sandbox_test.sh`, `scripts/bench_live_ab.py`, `scripts/bench_live_ax.py` e [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença e créditos

Código original sob licença [MIT](LICENSE). O projeto não é afiliado à OpenAI e não usa código proprietário dela. As ideias e benchmarks públicos de Freefall, Opensky, DeskDive, Open Skydive e outros projetos abertos serviram de referência; nenhum código deles foi copiado para esta versão. Obrigado a quem publicou pesquisa e código aberto sobre controle do computador.

---

### English in brief

Skydive Open Source is a small, MIT-licensed, local-first computer-use core for macOS. Instant shortcuts (scroll, tabs, typing, opening apps/URLs) never call a model. For everything else it first reads the front window's buttons, fields and labels as text through macOS Accessibility and asks the model to plan from that list with no screenshot and no image tokens; only when the window exposes no usable controls does it fall back to a downscaled screenshot. It speaks directly to OpenRouter, OpenAI and Anthropic (Claude) with per-provider default and fallback models (`--provider` switches between them). It runs batches of up to four actions through one long-lived Swift helper and reuses the provider connection between steps. It stops for human confirmation before risky actions, and on the Accessibility path it also checks the real label of the button being pressed, so "Finalizar compra" or "Pagar agora" asks first even when the task sounds harmless. It ships with a local web console and HTTP API so other tools can embed the same engine. See [Quick start](#começo-rápido) for the commands; docs are in Portuguese.
