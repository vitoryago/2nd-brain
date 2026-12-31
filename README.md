# Bro Open Source

**Seu computador, no seu ritmo.** Um núcleo aberto e enxuto de controle do computador por texto ou voz, feito para rodar no seu Mac e para ser usado como motor em outras soluções.

O Bro lê botões e campos pela Acessibilidade do Mac e só tira uma foto quando a janela não oferece controles. Ele fala direto com **OpenRouter, OpenAI e Anthropic (Claude)**, planeja em lotes, executa cliques e digitação de verdade e pede a sua confirmação antes de qualquer ação de risco, inclusive quando o botão tem nome perigoso. Tarefas simples, como rolar a página, abrir um app, trocar de aba ou digitar um texto, funcionam como atalhos instantâneos e **não chamam nenhum modelo**. No Mac ele tem um **aplicativo nativo** (Swift + SwiftUI): você fala, ele transcreve em tempo real com a OpenAI e já age no computador.

> Versão **0.1.0 (alfa)**. É uma base funcional e testada, não um clone completo do produto da OpenAI. Veja [o que já funciona](#o-que-já-funciona) e [o que ainda não existe](#o-que-ainda-não-existe).

![Painel local do Bro Open Source](docs/assets/painel.png)

## Por que mais um?

Porque a maioria das alternativas abertas que surgiram em dezembro de 2026 é pesada, cheia de camadas, ou exige um app nativo gigante. O Bro Open Source começa pelo que mais importa para quem quer velocidade e reaproveitamento:

- **Atalhos sem modelo** para o dia a dia, com resposta em dezenas de milissegundos.
- **Texto antes de pixels**: botões, links e campos vêm da Acessibilidade do Mac em texto, sem foto e sem tokens de imagem. O modelo de visão só entra quando a janela não expõe controles, com plano em lotes de até 4 ações.
- **Três provedores prontos**: OpenRouter (padrão, com o Qwen rápido), OpenAI e Anthropic (Claude) direto, cada um com modelo principal e reserva. Trocar de provedor é uma opção (`--provider` ou `BRO_PROVIDER`), sem mexer no resto do motor.
- **Captura direta com ScreenCaptureKit** e mãos em Swift mínimo, sem Electron e sem dependências Python obrigatórias.
- **API HTTP local e código Python importável** para outras soluções usarem o mesmo motor.
- **Segurança legível**: ações de risco, senhas, dinheiro, exclusão e publicação pedem um “sim” humano, e a trava confere o rótulo real do botão que será pressionado.

A pesquisa que orientou essas escolhas está em [docs/RESEARCH.md](docs/RESEARCH.md).

## O que já funciona

- **Aplicativo nativo de Mac** (`app/Bro.app`, Swift + SwiftUI, sem dependências externas): janela flutuante que não rouba o foco do app que você está usando, ícone na barra de menu, botão de microfone grande, conversa em bolhas, cartão de confirmação com botões e respostas faladas com a voz do sistema.
- **Aplicativo de mesa para Linux e Windows** (`src/bro/desktop.py`, Python + Tkinter, sem pacote externo): janela escura com o logo do Bro, conversa por texto, modos Agir e Simular, cartão de confirmação e botão de parar. Embute o mesmo motor local e usa a foto da tela para planejar; no Linux (X11) fala com o sistema por `xdotool`, ImageMagick e `xclip`, e no Windows usa o PowerShell e os recursos nativos. Os executáveis de arquivo único são gerados pelo GitHub Actions e ficam nas [versões publicadas](https://github.com/vitoryago/2nd-brain/releases/latest).
- **Conversa por voz em tempo real**: enquanto a janela está aberta, o app ouve e detecta quando você para de falar; a fala vai em fluxo para o modelo `gpt-live-transcribe` da OpenAI e o texto aparece enquanto você fala. A mesma conexão de voz é reaproveitada entre falas (sem abrir uma conexão nova a cada pedido). O atalho global **⌥⌘Espaço** (segure para falar) funciona de qualquer app, e também há um campo de texto opcional no ícone de teclado.
- **Contexto da conversa com limite**: cada fala leva junto as trocas recentes (até 8 mensagens, cada uma encurtada) e um resumo curto das mais antigas, com teto de ~3.400 caracteres. “Não, eu quero o aplicativo” é entendido como correção do pedido anterior, sem estourar a janela de contexto. O histórico fica só na memória, na conversa atual; “Nova conversa” limpa tudo.
- **Confere o resultado antes de dizer que terminou**: depois de agir, o Bro pergunta a um modelo de decisão (`typesafe/jev-1.16`, da TypeSafe, com `google/gemini-decision-2` como reserva, pela API de Decisões do OpenRouter) qual é a chance de o pedido estar realmente cumprido, olhando o que o computador mostra naquele momento. A resposta é uma probabilidade de 0 a 100%, não um texto. Acima de 80% (configurável), ele conclui e mostra a confiança junto da resposta (“Pronto, abri o ChatGPT (97% de confiança).”). Abaixo disso, ele não aceita um “pronto” nem pergunta à toa: devolve a evidência ao planejador para tentar de novo. Quando o pedido é só abrir um app, a conferência acontece assim que ele chega à frente. Perguntas de verdade continuam chegando até você; perguntas redundantes do tipo “o app está instalado?” são descartadas quando a tela já mostra o app aberto.
- **Abre o aplicativo instalado, não o site**: pedidos como “abre pra mim o chatGPT, o aplicativo” viram atalho instantâneo que lança o `ChatGPT.app`; quando o nome do pacote tem sufixo (por exemplo `WhatsApp 2.app`), o motor procura o app certo e espera ele vir para a frente. Se o app não vier para a frente, o motor diz que não conseguiu em vez de fingir sucesso; nomes em português como “Calculadora” são traduzidos para o nome real do macOS (`Calculator`).
- **Painel local** em `http://127.0.0.1:8787` com modo **Simular** e modo **Agir no computador**, diário de bordo, prévia da tela, confirmação e botão de parar.
- **Atalhos instantâneos em português e inglês**: rolar para cima/baixo, topo/fim, nova aba, fechar aba, copiar, colar, salvar, desfazer, selecionar tudo, zoom, abrir apps conhecidos, abrir sites `http(s)` e digitar texto literal.
- **Agente que lê texto antes de fotos**: a cada passo, o ajudante lista os botões, links, campos e textos da janela em foco pela Acessibilidade do Mac. Se houver controles úteis, o modelo recebe só essa lista em texto, sem foto, e responde com ações por id (`ax_press`, `ax_focus`) ou teclado.
- **Visão como reserva**: quando a janela não expõe controles úteis (um canvas, um jogo, um app que não responde) ou com `BRO_AX=vision`, ele tira uma foto da tela principal e planeja por coordenadas, como antes.
- **Provedores de modelo**: OpenRouter (`qwen/qwen4-35b-a3b`, reserva `openai/gpt-6.1-terra`), OpenAI direto (`gpt-5.4-mini`, reserva `gpt-6.1-terra`) e Anthropic direto (`claude-sonnet-5-5`, reserva `claude-sonnet-5-6`). Cada adaptador aceita o passo só com texto ou com foto e reaproveita a conexão entre chamadas. Em 31/12 os três responderam tarefas reais na janela de teste; veja [docs/BENCHMARKS.md](docs/BENCHMARKS.md).
- **Rápido nos detalhes**: o ajudante nativo fica ligado durante a tarefa (sem abrir um processo a cada foto ou clique), a conexão com o provedor é reaproveitada entre passos, e a pausa entre passos acorda na hora quando você pede para parar. Os tempos de acessibilidade, captura, modelo, ações e pausa aparecem separados por passo.
- **Confirmação humana** para publicar, enviar, comprar, pagar, apagar, instalar, mexer em conta, senhas ou atalhos perigosos. No caminho por Acessibilidade, o rótulo real do botão também é conferido: “Finalizar compra”, “Pagar agora”, “Enviar” ou “Excluir” disparam a confirmação mesmo numa tarefa escrita de forma inocente, como “clique no botão laranja”. O modelo também pode pedir confirmação por conta própria.
- **Pausa quando você mexe no mouse (opcional)** durante uma tarefa ao vivo. No motor puro o padrão (`BRO_TAKEOVER=active`) só pausa se o ponteiro está se movendo no momento da checagem; `move` volta à regra antiga (qualquer mexida) e `off` desliga. O app de voz usa `off` por padrão para terminar o pedido mesmo que você mexa no mouse. A trava de confirmação continua valendo sempre.
- **Parar** pelo painel, pelo botão, por `Esc` na página, por `Ctrl+C` no Terminal ou por `POST /api/tasks/{id}/stop`.
- **Voz**: o app nativo ouve, transcreve em tempo real, responde por voz (botão de alto-falante liga/desliga) e permite interromper a fala segurando o microfone. No painel web, o botão de microfone usa o reconhecimento do navegador quando disponível; no Terminal, `--voice` lê a resposta final com o comando `say` do Mac.
- **API local** para criar tarefas, acompanhar eventos, aprovar, cancelar, parar e obter a prévia.
- **Modo demonstração offline** (`--fake` / `make demo`) sem chave, sem rede e sem tocar na tela.
- **252 testes automáticos** cobrindo atalhos, abertura de aplicativos, verificação probabilística do resultado, planos, contexto da conversa, segurança, trava pelo rótulo do botão, caminho por Acessibilidade e queda para a foto, laço do agente, tempos por passo, conexão reaproveitada, provedores OpenRouter/OpenAI/Anthropic, fallback de modelo, CLI, API, backends de tela do Linux e do Windows e o app de mesa. O build automático roda os testes no Linux e no Windows e gera os dois executáveis.

## O que ainda não existe

- Palavra de ativação (“Bro…”): o app nativo ouve enquanto a janela está aberta e o atalho ⌥⌘Espaço funciona de qualquer app, mas ele não fica escondido esperando uma palavra. Também ainda não há memória entre sessões: o contexto da conversa some quando o app fecha.
- Captura de voz no Terminal e no painel web: a voz em tempo real existe no aplicativo nativo; o Terminal recebe texto e o painel web depende do reconhecimento do navegador.
- Áudio e vídeo em tempo real como no Skydive da OpenAI: a voz é transcrita em texto e cada passo de tela usa a lista de elementos da Acessibilidade ou uma foto, com o modelo escolhido.
- Leitura da página do navegador em texto (DOM) e OCR local: o caminho por Acessibilidade do Mac já existe, mas foi validado só na janela de teste; ainda não medimos como Safari, Chrome, apps Electron e apps nativos de terceiros expõem seus botões. Para compras e formulários no navegador, a página precisa aparecer nessa árvore; se não aparecer, o Bro volta para a foto.
- Desenho ou anotações por cima dos apps, e modo “guia” apontando sem clicar.
- **Voz no Linux e no Windows**: o app de mesa desses sistemas recebe texto; a voz em tempo real continua só no app nativo do Mac. Também ainda não há suporte a múltiplos monitores nem captura nativa no Wayland (no Linux, use uma sessão X11).
- **Acessibilidade no Linux e no Windows**: nesses sistemas o planejador usa a foto da tela e coordenadas, não a lista de botões e campos; por isso a trava pelo rótulo do botão só vale no Mac. A confirmação por palavras de risco e pelo modelo continua valendo em todos.
- Servidor MCP pronto. A API HTTP já permite integrar; o MCP está no roteiro.
- Um classificador de risco estatístico. O verificador de resultado (Jev/Google) mede a chance de o pedido ter sido cumprido, não o risco da ação; a proteção continua sendo a lista de palavras na tarefa e no rótulo do botão pressionado, mais o pedido de confirmação feito pelo modelo. Não é uma garantia contra todos os casos, e o caminho por foto não tem a checagem de rótulo. Se o verificador estiver sem chave, sem internet ou fora do ar, o fluxo antigo continua sem ele (e o resultado fica sem confiança registrada).

## Começo rápido

Requisitos no Mac: **macOS 14 ou mais recente**, Apple Silicon (testado em macOS 26.7.3, M4 Pro), Python 3.10+ e as Ferramentas de Linha de Comando da Apple (`xcode-select --install`) para compilar o ajudante em Swift. Nenhum pacote Python externo é obrigatório para usar. Para Linux e Windows, veja [Aplicativo para Linux e Windows](#aplicativo-para-linux-e-windows).

```bash
cd bro
make setup
.venv/bin/bro doctor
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
.venv/bin/bro serve --provider openai

# Anthropic (Claude) direto:
export ANTHROPIC_API_KEY="sua-chave"
.venv/bin/bro serve --provider anthropic
```

O painel abre em `http://127.0.0.1:8787`. Comece no modo **Simular**; quando gostar do plano, troque para **Agir no computador**.

### Aplicativo de Mac com voz

O app nativo fica em `app/Bro.app` e é compilado sem dependências externas (só Swift e as estruturas do macOS):

```bash
make app                        # compila app/Bro.app (Swift + SwiftUI)
open app/Bro.app            # abre a janela flutuante e o ícone na barra de menu
```

Para a voz, ele usa a sua chave da **OpenAI** (`gpt-live-transcribe`); para planejar, usa o provedor configurado no motor (OpenRouter por padrão). O app procura as chaves nas variáveis de ambiente ou em arquivos fora do repositório:

```text
~/.config/bro/openai_key       (obrigatória para ouvir e transcrever; também serve de motor OpenAI)
~/.config/bro/openrouter_key   (motor no padrão OpenRouter)
~/.config/bro/anthropic_key    (motor Anthropic, se for o escolhido)
```

Cada arquivo contém só a chave, com permissão `600`; nada é gravado dentro do projeto. Se o motor ainda não estiver rodando, o app tenta abri-lo sozinho com `serve` e `BRO_TAKEOVER=off`. Nesse caso, o macOS pede permissão de **Microfone** para o Bro e, para controlar a tela, o `Bro.app` precisa estar ligado em **Acessibilidade** e **Gravação de Tela**. Se o motor já estiver ligado pelo Terminal/OpenBot (com essas permissões dadas a eles), o app só se conecta a ele.

Como usar:

- **Fale**: com a janela aberta, é só falar e fazer uma pausa; ele entende e age. O anel em volta do microfone pulsa quando há voz.
- **De qualquer app**: segure **⌥⌘Espaço**, fale e solte. A janela não rouba o foco do app que está na frente.
- **Interromper**: aperte **Parar** enquanto ele age ou fale. Segurar o microfone durante a fala dele também interrompe.
- **Confirmação**: ações de risco mostram um cartão âmbar com **Pode fazer** e **Cancelar**; só um clique libera.
- **Botões pequenos**: alto-falante liga/desliga a voz; teclado abre o campo de texto; a orelha liga/desliga a escuta automática; o círculo com X esconde a janela (o Bro continua na barra de menu). Depois de um “Parei”, aparece **Tentar de novo**, e você também pode dizer “continua”.
- **Simular ou Agir**: o seletor no topo começa em **Agir**; **Simular** mostra o que seria feito sem clicar.

### Aplicativo para Linux e Windows

A mesma pasta gera um app de mesa com texto para Linux e Windows. Baixe o arquivo pronto nas [versões publicadas](https://github.com/vitoryago/2nd-brain/releases/latest) (`Bro-linux-x86_64.tar.gz` ou `Bro-windows-x64.zip`), ou rode direto do código:

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/bro-desktop        # no Windows: .venv\Scripts\bro-desktop.exe
```

No **Linux** (sessão X11) instale as ferramentas do sistema antes: `sudo apt install python3-tk xdotool imagemagick xclip x11-utils` (ou o equivalente da sua distribuição). No **Windows**, o app usa o PowerShell e os componentes nativos que já vêm no sistema. As chaves ficam em `~/.config/bro/openrouter_key` no Linux ou em `%APPDATA%\Bro\openrouter_key` no Windows (ou nas variáveis `OPENROUTER_API_KEY`, `OPENAI_API_KEY` e `ANTHROPIC_API_KEY`).

Na janela, escreva o pedido e tecle **Enter**: **Agir** executa de verdade e **Simular** só mostra o plano. Enquanto ele age, a janela sai da frente para não atrapalhar os cliques e volta quando termina ou quando uma ação de risco precisa do seu **Pode fazer**. O mesmo motor também roda pelo terminal nesses sistemas com `.venv/bin/bro run "..." --live`; o `bro doctor` mostra o que falta no Linux. Os executáveis de arquivo único são gerados pelo workflow `.github/workflows/desktop.yml` a cada envio para a linha principal e em tags `v*`.

Testes rápidos sem interface e sem microfone conectado (usam a chave de ~/.config/bro/openai_key; `--engine` também executa a tarefa no motor local):

```bash
# Transcreve um WAV PCM16 mono 24 kHz e mede o tempo até o texto final
./app/Bro.app/Contents/MacOS/Bro --selftest-wav minhaFala.wav
# Injeta um ou mais WAVs no mesmo caminho de escuta automática (VAD + transcrição em fluxo)
./app/Bro.app/Contents/MacOS/Bro --selftest-sim fala1.wav,fala2.wav
# Grava do microfone de verdade por N segundos (pede permissão ao macOS)
./app/Bro.app/Contents/MacOS/Bro --selftest-mic 5
```

### Pelo Terminal

```bash
# Simular (padrão): mostra o plano sem clicar
.venv/bin/bro run "Clique no botão New chat"
.venv/bin/bro run "role para baixo"

# Agir de verdade
.venv/bin/bro run "role para baixo" --live
.venv/bin/bro run "Clique no campo de busca e digite: bro" --live
.venv/bin/bro run "abra o Safari" --live

# Ver tudo em JSON
.venv/bin/bro run "nova aba" --live --json
```

O padrão é **simular**. Sem `--live`, nada é clicado ou digitado.

## Permissões no Mac

O `bro doctor` mostra o que está ligado e o que falta. O Terminal (ou o app de onde o Bro roda) precisa de:

- **Gravação de Tela** para ver o monitor principal.
- **Acessibilidade** para clicar, digitar e enviar teclas.
- **Monitoramento de Entrada** para ler teclado e mouse (usado para detectar movimento físico e atalhos).
- **Microfone** para o aplicativo nativo ouvir e transcrever a sua fala (o pedido aparece na primeira vez que ele abre).

Ligue em **Ajustes do Sistema > Privacidade e Segurança**. O `Bro.app` usa permissões próprias quando é ele quem inicia o motor; se preferir, deixe o motor ligado pelo Terminal/OpenBot (que já tem as permissões) e abra só o app. Depois de mudar uma permissão, feche e abra o app ou o Terminal de novo. Depois de mudar, feche e abra o Terminal de novo. Se você já usa o OpenCode/OpenBot com controle do computador, essas permissões podem já estar dadas ao processo.

## Configuração

Tudo tem um padrão e pode ser mudado por variável de ambiente. Veja [.env.example](.env.example). Nunca coloque chaves no repositório.

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `BRO_PROVIDER` | `openrouter` | `openrouter`, `openai` ou `anthropic`. Também dá para passar `--provider` no `run`, no `serve` e no `doctor`. |
| `OPENROUTER_API_KEY` | — | Chave do OpenRouter (provedor padrão). Sem chave, atalhos e modo demo continuam funcionando. |
| `OPENAI_API_KEY` | — | Chave usada quando o provedor é `openai`. |
| `ANTHROPIC_API_KEY` | — | Chave usada quando o provedor é `anthropic`. |
| `BRO_MODEL` | padrão do provedor | Sobrescreve o modelo principal. |
| `BRO_FALLBACK_MODEL` | padrão do provedor | Sobrescreve o modelo reserva; vazio desliga a reserva. |
| `BRO_API_BASE` | padrão do provedor | Endpoint da API; útil para um gateway compatível. |
| `BRO_API_KEY_ENV` | padrão do provedor | Nome da variável de ambiente que guarda a chave. |
| `BRO_TAKEOVER` | `active` | Pausa por movimento do mouse: `active` só pausa se o ponteiro está em movimento na checagem; `move` pausa com qualquer mexida; `off` desliga. O app de voz usa `off`. |
| `BRO_VERIFIER` | `auto` | Verificador de resultado: `auto` usa quando há chave do OpenRouter; `on` exige; `off` desliga. |
| `BRO_VERIFIER_MODEL` | `typesafe/jev-1.16` | Modelo de decisão principal da API de Decisões do OpenRouter. Ex.: `google/gemini-decision-2`. |
| `BRO_VERIFIER_FALLBACK` | `google/gemini-decision-2` | Modelo reserva se o principal falhar ou recusar; vazio desliga a reserva. |
| `BRO_VERIFY_THRESHOLD` | `0.80` | Probabilidade mínima (0,5 a 0,99) para aceitar que o objetivo foi cumprido ou que a pergunta é realmente necessária. |
| `BRO_VERIFIER_TIMEOUT` | `4.0` | Tempo máximo, em segundos, por chamada ao verificador. |
| `BRO_TRANSCRIBE_MODEL` | `gpt-live-transcribe` | Modelo de voz do app nativo (transcrição em fluxo pela OpenAI). |
| `BRO_VAD_SILENCE_MS` | `420` | Silêncio (em ms) que encerra a fala no app nativo; de 250 a 1500. |
| `BRO_CONFIG_DIR` | `~/.config/bro` | Onde o app nativo procura `openai_key`, `openrouter_key` etc. |
| `BRO_AX` | `auto` | `auto` lê botões e campos pela Acessibilidade e só tira foto se não houver controles úteis; `vision` força a foto em todo passo; `off` desliga a leitura por Acessibilidade. |
| `BRO_REASONING` | `low` | Esforço de raciocínio: `low`, `medium`, `high` ou `off`. |
| `BRO_ROUTING` | `throughput` | Preferência de rota do OpenRouter: `throughput`, `price`, `latency` ou `off`. |
| `BRO_MAX_STEPS` | `12` | Limite de passos do modelo por tarefa. |
| `BRO_MAX_ACTIONS` | `4` | Ações por lote. |
| `BRO_SETTLE_MS` | `280` | Pausa após um lote antes de tirar nova foto. |
| `BRO_LAUNCH_SETTLE_MS` | `900` | Pausa depois de abrir um app ou site. |
| `BRO_VOICE` | desligado | `1` liga a fala da resposta final pelo comando `say` do Mac. |
| `BRO_HOST` / `BRO_PORT` | `127.0.0.1` / `8787` | Onde o painel local escuta. |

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
.venv/bin/bro doctor --provider openai
.venv/bin/bro run "role para baixo" --provider openai --live

# Anthropic (Claude)
export ANTHROPIC_API_KEY="sua-chave"
.venv/bin/bro run "role para baixo" --provider anthropic --live

# Outro modelo do mesmo provedor, só nesta tarefa:
.venv/bin/bro run "role para baixo" --provider anthropic --model claude-opus-5-6 --live
```

`BRO_AX=vision` força o caminho por foto; `BRO_REASONING` e `BRO_ROUTING` só valem para o OpenRouter (a OpenAI direta recusa o campo `reasoning` e a Anthropic usa outro formato de pedido). Ainda é possível apontar `BRO_API_BASE` para outro serviço compatível com OpenAI; nesse caso o adaptador de chat completions continua sendo usado.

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
from bro.agent import Agent
from bro.config import Settings
from bro.planner import build_planner
from bro.screen import MacScreen

settings = Settings.from_env()
agent = Agent(MacScreen(settings), build_planner(settings), settings)
result = agent.run("abra o Safari e pesquise passagens", mode="dry_run")
print(result.status, result.actions)
```

A referência completa de endpoints, estados e exemplos em JavaScript está em [docs/API.md](docs/API.md).

## Segurança e privacidade

- **Simular é o padrão** no Terminal e no painel. `--live` e o botão **Agir no computador** são escolhas explícitas.
- **Confirmação antes de risco**: tarefas que mencionam enviar, publicar, comprar, pagar, transferir, apagar, instalar, senhas, cartão e afins param antes de qualquer ação ao vivo. No caminho por Acessibilidade, o rótulo real do botão a pressionar também é conferido; botões sem nome não são oferecidos. O modelo também é instruído a pedir confirmação e nunca digitar senhas, e o ajudante nunca lê o valor de campos de senha.
- **Você no comando**: no motor puro, mexer no mouse durante uma tarefa ao vivo pausa o agente (modo `active`); o app de voz desliga essa pausa para terminar o pedido, mas `Parar`, o botão de interromper no microfone, `Esc` e `Ctrl+C` encerram na hora. Se você pedir algo que exige uma decisão sua, ele pergunta em vez de adivinhar.
- **Privacidade**: no app nativo, o áudio da sua fala é enviado em fluxo para a transcrição da OpenAI e o texto reconhecido (com o contexto limitado da conversa) vai para o provedor do modelo escolhido. O histórico da conversa fica só na memória do app e não é gravado em disco. Para o modelo, o que sai é uma de duas coisas: a foto reduzida para cerca de 1280 px de largura, quando o passo é por visão, ou a lista em texto dos botões, campos e textos visíveis da janela, quando o passo é por Acessibilidade (o valor de campos de senha nunca é lido). Nada disso é gravado em disco pelo Bro, e só vai para o provedor configurado. O servidor escuta só em `127.0.0.1`.
- **Limites conhecidos**: a proteção de risco é baseada em palavras na tarefa e, no caminho por Acessibilidade, no rótulo do botão, além do julgamento do modelo. Ela pode errar para mais (pedir confirmação sem precisar) ou para menos (não reconhecer uma ação perigosa descrita de forma indireta, um ícone sem nome ou um botão chamado apenas “OK”). Use o modo Agir com supervisão, principalmente nas primeiras vezes. `--yes` pula a confirmação e só deve ser usado por quem já recebeu aprovação para a ação.

Mais detalhes em [SECURITY.md](SECURITY.md).

## Arquitetura em uma olhada

```mermaid
flowchart LR
    U[Você ou outro app] --> C[bro CLI / painel local / HTTP]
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

- `src/bro/fastpath.py`: reconhece comandos instantâneos.
- `src/bro/safety.py`: valida o JSON do modelo, resolve ids da Acessibilidade e decide quando pedir confirmação, inclusive pelo rótulo do botão.
- `src/bro/screen.py`: leitura e ações por Acessibilidade no Mac, captura com ScreenCaptureKit (via ajudante nativo) e fallback com `screencapture`.
- `src/bro/screen_factory.py`: escolhe o backend de tela conforme o sistema (macOS, Linux X11 ou Windows).
- `src/bro/screen_linux.py` e `src/bro/screen_windows.py`: captura por foto e ações de mouse e teclado no Linux (xdotool, ImageMagick, xclip) e no Windows (PowerShell e user32.dll), sem dependência Python.
- `src/bro/desktop.py`: janela Tkinter do Bro para Linux e Windows, com motor local embutido, confirmação e modo simular.
- `src/bro/planner.py`: adaptadores OpenRouter, OpenAI e Anthropic, fábrica `build_planner`, fallback e prompt dos dois modos de observação.
- `src/bro/verifier.py`: pergunta ao modelo de decisão (Jev, com reserva Google Gemini Decision 2, pela API de Decisões do OpenRouter) a probabilidade de o pedido estar cumprido, de ainda precisar de informação sua e de ser um pedido de ação no computador.
- `src/bro/agent.py`: o laço olhar (Acessibilidade ou foto) → planejar → confirmar → agir → conferir o resultado.
- `src/bro/server.py` e `ui.html`: painel e API local.
- `native/BroNative.swift`: leitura e ações por Acessibilidade, captura, cliques, teclado, rolagem e arrasto.
- `src/bro/cli.py`: `run`, `serve`, `doctor`, `demo` e `version`.

Detalhes em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Medições desta versão

Máquina de teste: Apple M4 Pro, 48 GB de RAM, macOS 26.7.3, tela principal de 1512 × 982 pontos. Números de 30 e 31/12/2026; são medições locais, não um ranking universal. As linhas de captura, atalhos e da comparação antes/depois são de 30/12 às 18h06; as de Acessibilidade, das 18h21 às 18h23; as de provedores, modelos, voz e app nativo, de 31/12.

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
| Voz em tempo real (`gpt-live-transcribe`, 5 frases em WAV): 1º texto parcial | **1,15 a 1,25 s** depois de o áudio começar |
| Voz em tempo real: texto final depois do fim da fala | **0,64 a 0,84 s** (mediana ~0,77 s) |
| App nativo, escuta automática simulada com dois WAVs na mesma sessão (31/12) | sessão pronta em **1,0 s** uma vez; texto final **777 ms** e **773 ms** após o commit, sem nova conexão na segunda fala; silêncio que encerra a fala: 420 ms |
| Atalho de voz “Abre pra mim o chatGPT, o aplicativo.” com o app nativo | **780 ms** no total, **0 chamadas ao modelo**, ChatGPT.app na frente |
| Verificador de decisão em 8 casos de texto (31/12): Jev 1.16 · Gemini Decision 2 | mediana **237 ms** · **304 ms** por checagem; cerca de US$ 0,000007 · US$ 0,000017 por chamada; acertos de probabilidade: sucesso 0,90 a 0,99, falha 0,02 a 0,08, pergunta genuína 0,86 a 0,97 |
| App nativo, “Abre pra mim o chatGPT, o aplicativo.” com verificação (31/12) | **1,08 s** no total já aquecido (primeira checagem fria: 2,5 s), **0 chamadas ao planejador**, ChatGPT na frente, **97% de confiança**; resposta “Pronto, abri o ChatGPT (97% de confiança).” |
| App nativo, “pode abrir a calculadora pra mim?” fora do atalho (31/12) | **1,66 s**, **1 chamada ao planejador**, Calculadora na frente, **98% de confiança** |
| App nativo, pergunta geral “me explica em uma frase o que é fotossíntese” (31/12) | **1,19 s**, verificador disse 0% de pedido de ação no computador; resposta normal mantida, sem confiança de execução |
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

Roda 252 testes sem rede, sem chave e sem tocar na tela. No Linux, rode com `xvfb-run -a .venv/bin/python -m pytest -q` para o teste da janela. Para testar de verdade o ajudante nativo em uma janela segura, veja `tests/BroTestLab.swift`, `scripts/live_sandbox_test.sh`, `scripts/bench_live_ab.py`, `scripts/bench_live_ax.py` e [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença e créditos

Código original sob licença [MIT](LICENSE). O projeto não é afiliado à OpenAI e não usa código proprietário dela. As ideias e benchmarks públicos de Freefall, Opensky, DeskDive, Open Skydive e outros projetos abertos serviram de referência; nenhum código deles foi copiado para esta versão. Obrigado a quem publicou pesquisa e código aberto sobre controle do computador.

---

### English in brief

Bro Open Source is a small, MIT-licensed, local-first computer-use core for macOS, Linux and Windows. Instant shortcuts (scroll, tabs, typing, opening apps/URLs) never call a model. For everything else it first reads the front window's buttons, fields and labels as text through macOS Accessibility and asks the model to plan from that list with no screenshot and no image tokens; only when the window exposes no usable controls does it fall back to a downscaled screenshot. It speaks directly to OpenRouter, OpenAI and Anthropic (Claude) with per-provider default and fallback models (`--provider` switches between them). On macOS it also ships as a native SwiftUI app (floating panel plus menu bar item): hold ⌥⌘Space or simply talk while its window is open; speech streams through OpenAI `gpt-live-transcribe` over one reused connection, the transcript plus a bounded summary of recent turns goes to the local engine, and actions or confirmations appear in the conversation. Risky steps still wait for a button; the native app keeps acting even if the mouse moves idly. After acting, it asks a decision model on OpenRouter's Decisions API (TypeSafe Jev 1.16, falling back to Google Gemini Decision 2) for the probability that the request was really completed and whether the user's input is genuinely needed; it only accepts completion above the configured threshold (0.80 by default), shows the confidence in its short reply, and sends the evidence back to the planner instead of asking redundant questions. It runs batches of up to four actions through one long-lived Swift helper and reuses the provider connection between steps. It stops for human confirmation before risky actions, and on the Accessibility path it also checks the real label of the button being pressed, so "Finalizar compra" or "Pagar agora" asks first even when the task sounds harmless. On Linux (X11) and Windows it also ships as a small Tkinter desktop app with text input, the same local engine, screenshot-based planning and confirmations; Linux uses xdotool/ImageMagick/xclip and Windows uses built-in PowerShell and user32, and GitHub Actions builds single-file executables for both systems. Voice input remains macOS-only for now. It ships with a local web console and HTTP API so other tools can embed the same engine. See [Quick start](#começo-rápido) for the commands; docs are in Portuguese.
