# Arquitetura

O Bro Open Source é um núcleo pequeno com três ideias centrais:

1. **Não acorde o modelo para o que já é conhecido.** Rolar, trocar de aba, copiar, colar, salvar, digitar e abrir apps/sites têm atalhos locais.
2. **Texto antes de pixels.** Primeiro o núcleo lê botões, links e campos pela Acessibilidade do Mac e manda essa lista em texto ao modelo, sem foto e sem gastar tokens de imagem. Só quando a janela não expõe controles úteis (um canvas, um jogo, um app que não responde) ele tira a foto e volta ao caminho com visão.
3. **Quando o modelo entra, ele trabalha em lotes.** Uma chamada pode devolver até quatro ações que fazem sentido em sequência, como focar um campo, selecionar o texto existente e digitar o novo.
4. **O modelo propõe; o núcleo confere e o humano decide o que é arriscado.** O JSON do modelo é validado antes de virar evento de mouse ou teclado. Ações de risco param numa confirmação, inclusive quando o botão a ser pressionado tem nome de risco (“Finalizar compra”, “Enviar”, “Excluir”).

## Visão geral

```mermaid
flowchart TD
    A[Pedido: Terminal, painel ou HTTP] --> B{Atalho local?}
    B -->|sim| C[Plano instantâneo]
    B -->|não| AX[Lê botões e campos pela Acessibilidade do Mac]
    AX -->|tem controles úteis| T[Lista em texto vai ao modelo, sem foto]
    AX -->|não tem| D[Captura da tela principal]
    D --> E[Lista não vai: modelo recebe a foto]
    T --> F[Validação do plano: ids da lista atual]
    E --> F
    F --> G[Trava de confirmação: tarefa, atalho e rótulo do botão]
    G -->|risco sem ok| H[Pausa e pergunta]
    G -->|seguro ou aprovado| I[Executa lote de ações]
    C --> J[Trava de confirmação]
    J -->|seguro ou aprovado| I
    I --> K[Resultado, diário e tempos]
    I -->|modo ao vivo e ainda não terminou| L[Espera curta + detecta takeover]
    L --> AX
```

## Arquivos

| Arquivo | Responsabilidade |
| --- | --- |
| `src/bro/fastpath.py` | Reconhecer comandos instantâneos em português e inglês e descrevê-los em linguagem simples. |
| `src/bro/safety.py` | Validar o JSON do modelo, resolver ids de elementos, limitar coordenadas e ações, detectar risco por palavra da tarefa, por atalho e pelo rótulo real do botão pressionado. |
| `src/bro/models.py` | Tipos de dados (`Plan`, `Frame`, `AgentResult`). |
| `src/bro/config.py` | Configuração por variáveis de ambiente, padrões por provedor (`PROVIDER_SPECS`), modo de takeover (`BRO_TAKEOVER`) e controles do verificador (`BRO_VERIFIER*`). |
| `src/bro/verifier.py` | Verificador de resultado com modelos de decisão do OpenRouter (Jev 1.16, reserva Google Gemini Decision 2): perguntas `noul`, probabilidades e estado observado. |
| `src/bro/planner.py` | Prompt do sistema, adaptadores OpenRouter/OpenAI (chat completions) e Anthropic (Messages API), fábrica `build_planner`, fallback e planejadores de demonstração/teste. |
| `src/bro/screen.py` | Ajudante nativo do Mac, leitura e ações por Acessibilidade, captura de tela, conversão de coordenadas, `open`, e uma tela falsa para testes offline. |
| `src/bro/screen_factory.py` | Escolhe o backend pelo sistema operacional: macOS, Linux X11 ou Windows. |
| `src/bro/screen_portable.py` | Base comum dos backends Linux/Windows (conversão de ações, teclado, espera de app em primeiro plano). |
| `src/bro/screen_linux.py` | Backend Linux (X11): captura com ImageMagick e ações com xdotool/xclip; sem árvore de Acessibilidade (visão por foto). |
| `src/bro/screen_windows.py` | Backend Windows: PowerShell + System.Drawing para captura e user32.dll para mouse e teclado; sem árvore de Acessibilidade. |
| `src/bro/desktop.py` | Aplicativo de mesa Tkinter para Linux e Windows: motor local embutido, janela, confirmação e modo simular. |
| `src/bro/agent.py` | Laço observar → planejar → confirmar → agir → verificar; takeover; parada; eventos e tempos. |
| `src/bro/server.py` | API HTTP local, gerência de uma tarefa por vez, confirmação e parada. |
| `src/bro/ui.html` | Painel local em um único arquivo, sem recursos externos. |
| `src/bro/cli.py` | Comandos `run`, `serve`, `doctor`, `demo`, `version`. |
| `native/BroNative.swift` | Acessibilidade (`ax`, `ax_press`, `ax_focus`), captura com ScreenCaptureKit e eventos de mouse/teclado com CoreGraphics. |
| `tests/BroTestLab.swift` | Janela flutuante de teste que registra cliques, texto, Enter e rolagem em um arquivo temporário. |
| `app/Sources/*.swift` | Aplicativo nativo de Mac: painel flutuante, captura de voz em fluxo (`gpt-live-transcribe`), conversa, contexto limitado, fala e cliente do motor local. |
| `scripts/build_app.sh` | Compila `app/Sources/*.swift` em `app/Bro.app` (assinatura local ad-hoc, sem dependências). |
| `scripts/build_desktop.py` | Gera o executável de arquivo único do app de mesa com PyInstaller (Linux/Windows) para o workflow do GitHub Actions. |
| `tests/` | 252 testes automáticos com `pytest`, sem rede e sem chave; inclui `fixtures/loja.html` para ler uma página local no Chrome, testes dos backends Linux/Windows e um teste de abertura da janela Tkinter. |

## O laço do agente

1. **Recebe a tarefa** e emite o evento `start`.
2. **Tenta um atalho local.** Se `match_fast` reconhecer a tarefa inteira, não há captura nem chamada de modelo.
3. **Confere a trava de confirmação.** No modo ao vivo, tarefas com verbos de risco (enviar, pagar, apagar, publicar, instalar, senha etc.) ou o atalho `cmd+q` pedem um “sim” antes de qualquer efeito.
4. **Olha primeiro pela Acessibilidade** (quando `BRO_AX=auto`, o padrão). O ajudante varre a janela em foco do app que está na frente e devolve, em texto, os elementos visíveis: papel (botão, campo, link, texto), rótulo, valor atual de campos, se está habilitado, se aceita `ax_press` ou `ax_focus`. A varredura é limitada a 140 elementos, 2.600 nós e 16 níveis; campos de senha nunca têm o valor lido. Se houver pelo menos um controle habilitado e útil, este passo é **somente texto**: nenhuma foto é tirada e nenhum token de imagem é enviado.
5. **Sem controles úteis, captura uma moldura** da tela principal com ScreenCaptureKit, já reduzida para até 1280 px de largura e codificada em JPEG (qualidade 72). O arquivo temporário é apagado logo depois; a imagem fica só em memória.
6. **Chama o modelo** com o prompt do sistema, a tarefa original, o histórico resumido de ações e uma das duas observações: a lista `ACCESSIBLE ELEMENTS` (sem foto) ou a imagem atual (sem lista). O modelo deveria devolver apenas um objeto JSON:
   ```json
   {
     "say": "frase curta em português",
     "actions": [],
     "done": false,
     "need_confirmation": "",
     "question": ""
   }
   ```
7. **Valida e normaliza o plano.** O JSON pode vir em bloco de código; o parser aceita cercas e texto ao redor, mas o conteúdo precisa ser um objeto. Qualquer ação inválida rejeita o plano inteiro. Em passo de elementos, `ax_press` e `ax_focus` só aceitam ids da lista deste passo, com o papel certo (campo não aceita pressão; botão não aceita foco) e habilitado; `click`, `move` e `drag` são recusados porque não há foto para basear coordenadas. O agente dá uma segunda chance com uma mensagem de correção; se falhar de novo, termina com erro claro.
8. **No modo simular**, executa o primeiro lote como “simulado”, sem tocar em nada, e termina. Isso evita que o modelo ache que o clique falhou porque a tela não mudou.
9. **No modo ao vivo**, confere se o cursor continua onde o agente o deixou. Se a pessoa mexeu no mouse, a tarefa pausa com status `paused_takeover`. Se o plano pede confirmação, chama o callback de confirmação e espera.
10. **Executa as ações em sequência**, emitindo um evento por ação: atalhos e teclado viram eventos CoreGraphics no ajudante; `ax_press` e `ax_focus` viram `AXUIElementPerformAction` e foco pela Acessibilidade. Entre ações há uma pausa curta de 35 ms; depois do lote, espera 280 ms (900 ms se abriu um app ou site) e volta ao passo 4, relendo a árvore ou tirando nova foto.
11. **Repete** até `done=true`, pergunta, confirmação negada, parada, takeover ou limite de passos.

### Acessibilidade: o que o ajudante lê e faz

- **`ax`** devolve `app`, `window`, `ms`, `interactive` e `elements`. Cada elemento tem `id` (1..N, válido só até a próxima leitura), `role` (`Button`, `Link`, `TextField`, `TextArea`, `StaticText`...), `name`, `value`, `enabled`, `pressable`, e para campos `field` e `focused`. Coordenadas em pontos da tela vão junto quando o app informa.
- **`ax_press`** usa a ação nativa do elemento (`AXPress`, ou `AXConfirm`/`AXPick` quando é o que ele oferece). Antes de agir, confere que o mesmo app continua na frente e que o papel do elemento não mudou; id velho ou de outro app é recusado. Botões sem rótulo (os três botões da barra de título, por exemplo) não entram na lista, porque a trava não teria como julgar o que fazem.
- **`ax_focus`** só aceita campo de texto editável (`AXValue` que aceita escrita). Tenta `AXFocused`; se o app ignorar, clica no centro do campo como reserva e registra `fallback_click`.
- **Sem permissão de Acessibilidade** ou com app sem janela, `ax` responde com lista vazia ou erro e o passo segue pelo caminho da foto. `BRO_AX=vision` força sempre a foto (é o que o comparativo do A/B usa); `BRO_AX=off` desliga a leitura.

## Contrato de ações

Coordenadas são inteiros normalizados de 0 a 1000 em relação à tela principal (`0,0` canto superior esquerdo; `1000,1000` canto inferior direito). O agente converte para pontos da tela (no Mac de teste, 1512 × 982). O ajudante nativo converte os pontos para eventos CoreGraphics.

| Ação | Campos | Observações |
| --- | --- | --- |
| `click` | `x`, `y`, `button` (`left`, `right`, `middle`), `clicks` (1 a 3), `modifiers` | `modifiers`: `cmd`, `shift`, `alt`, `ctrl`. |
| `move` | `x`, `y` | Move o cursor. |
| `drag` | `x`, `y`, `x2`, `y2`, `button` | Trajeto em 12 passos. |
| `scroll` | `dx`, `dy` (−60 a 60), `x`, `y` opcionais | `dy` positivo rola para baixo; `dx` positivo para a direita. |
| `type` | `text` | Texto Unicode, inclusive acentos, quebrado em pedaços de até 18 unidades UTF-16. |
| `press` | `keys` (lista ou string `cmd+l`) | Modificadores e uma tecla final: letras, números, `return`, `tab`, `escape`, `space`, setas, `home`, `end`, `pageup`, `pagedown`, `delete`, `forwarddelete`, `f1`–`f12`, `[`, `]`, `-`, `=`, `/`, etc. |
| `wait` | `ms` (0 a 5000) | Pausa dentro do lote. |
| `open` | `target` | Nome de app (`Safari`) ou URL `http(s)`. Esquemas como `file:` e `javascript:` são rejeitados. |
| `ax_press` | `id` | Só em passo de elementos. Pressiona pelo id o botão, link, caixa de marcar ou aba listado como `pressionável`. O núcleo anexa `role` e `label` à ação para a trava de confirmação. |
| `ax_focus` | `id` | Só em passo de elementos. Foca o campo de texto listado; depois use `type` e/ou `press` no mesmo lote. |

O lote é limitado a `BRO_MAX_ACTIONS` (padrão 4). Se o modelo mandar mais que isso, as ações extras são cortadas e `done` vira `false` para o agente continuar no próximo passo. Em passo de elementos, `scroll` perde `x`/`y` (não há foto) e rola a área sob o foco; `type`, `press`, `wait` e `open` continuam iguais.

## Segurança

- **Validação estrutural** em `safety.py`: tipos, limites, teclas conhecidas, esquema de URL, alvo de `open` sem começar com `-`, sem caracteres de controle.
- **Risco por tarefa**: palavra de risco na tarefa + pelo menos uma ação no plano exige confirmação. Uma resposta só de texto não pede confirmação.
- **Risco pelo modelo**: `need_confirmation` pode ser preenchido mesmo com `actions` vazio. Nesse caso, depois do “sim”, o modelo é chamado de novo com a nota de aprovação e só então propõe as ações.
- **Risco por atalho**: `cmd+q` e `cmd+alt+escape` são bloqueados até confirmação.
- **Risco pelo rótulo do botão**: em `ax_press`, a trava também olha o nome real do elemento que será pressionado. Um botão “Finalizar compra”, “Pagar agora”, “Enviar mensagem”, “Excluir conta”, “Apagar tudo”, “Publicar”, “Instalar”, “Transferir”, “Seguir” etc. exige confirmação mesmo que a tarefa escrita não tenha palavra de risco (“clique no botão laranja”). Isso fecha o buraco de o modelo não ter percebido o que o botão faz. A checagem é por palavra no rótulo; nomes ambíguos (“OK”, “Continuar”, “Sim”) não disparam sozinhos.
- **IDs sempre do passo atual**: um id só existe para a leitura daquele passo. Reutilizar id de um passo anterior, mandar `ax_press` em campo ou `ax_focus` em botão, ou coordenadas num passo sem foto é rejeitado e o modelo recebe uma correção.
- **Campos de senha**: o ajudante nunca lê o valor de `AXSecureTextField`; a lista mostra só o rótulo, e o prompt continua proibindo digitar senhas.
- **Uma aprovação por tarefa**: depois de confirmada, a mesma tarefa não pergunta de novo a cada passo. Isso está documentado e é um ponto a endurecer no futuro (aprovação por ação ou por etapa).
- **Sem segredos**: o prompt proíbe digitar senhas, chaves, cartão e códigos; o modelo deve parar e explicar. Não há tecla de acesso ao Keychain nem leitura de campos de senha.
- **Parada**: o evento `stop_event` é verificado antes de começar, antes de cada passo, antes de cada ação, durante a espera de confirmação e durante a pausa entre passos (ela acorda na hora). Se o modelo estiver no meio de uma chamada HTTP, a parada acontece quando ela retorna (timeout padrão de 40 s).
- **Takeover**: no modo ao vivo, antes de cada passo após o primeiro, o núcleo compara a posição atual do cursor com a posição que o agente deixou. Diferença maior que 6 pontos pausa a tarefa.

O que a trava **não** resolve: interpretar o significado profundo de uma tarefa; reconhecer risco em botões sem rótulo, ícones ou nomes ambíguos (por isso botão sem nome não é oferecido para `ax_press`); perceber que uma sequência de passos aparentemente inocentes termina numa ação perigosa; nem substituir revisão humana numa tarefa de compra. O caminho por pixels continua sem leitura de rótulo: nele a trava segue dependendo da tarefa, dos atalhos e do pedido do modelo. A confirmação de ações críticas é uma rede de proteção, não uma prova formal.

## Desempenho: onde o tempo vai

- **Atalhos**: na medição final (30/12, 18h06), o CLI levou cerca de 150 ms para simular e 211 ms para executar `role para baixo` ao vivo, incluindo iniciar o Python. O núcleo ficou em 71 ms (simulado) e 123 ms (ao vivo). Antes de manter o ajudante ligado, com um processo novo por chamada, eram 168/266 ms no Terminal e 77/169 ms no núcleo. O atalho em si não usa rede.
- **Tela**: com o ajudante nativo já ligado, a captura ScreenCaptureKit ficou em **75 ms** de mediana (10 rodadas, 72,9 a 76,6 ms), contra 198 ms (180,1 a 286,3 ms) quando cada foto subia um processo Swift novo. O ajudante faz captura, redimensionamento e JPEG no mesmo processo.
- **Acessibilidade**: a leitura da janela de teste custou de **4,5 a 8,3 ms** já aquecida, contra 75 ms de uma foto; a primeira leitura de um app recém-aberto levou cerca de 55 ms. Na tarefa de escrever no campo, o caminho por elementos terminou em **1,92 s** de mediana contra **3,60 s** pelo caminho da foto, com o mesmo número de passos e chamadas (2). A maior parte da diferença veio do modelo: mediana de **1,32 s** por chamada só com texto contra **2,79 s** com imagem. Detalhes e ressalvas em [BENCHMARKS.md](BENCHMARKS.md).
- **Espera entre passos**: continua sendo uma pausa fixa (`settle_ms` após um lote, `launch_settle_ms` depois de abrir algo), mas agora acorda na hora com o pedido de parada. Tentamos trocar por observação da tela até ela ficar estável; numa comparação ao vivo, a foto reaproveitada às vezes chegava antes de a digitação aparecer, o modelo repetia ações e o resultado piorou. Ficou fora desta versão; ver [BENCHMARKS.md](BENCHMARKS.md).
- **Tempos por passo**: `timings` traz os totais `capture_ms`, `ax_ms` (leitura por Acessibilidade), `planner_ms`, `actions_ms`, `settle_ms`, `elements_steps` (quantos passos planejaram só com elementos) e `steps`, com `source` (`elements` ou `vision`), `capture_ms`, `ax_ms`, `planner_ms`, `actions_ms` e `settle_ms` de cada passo. Assim dá para ver se a demora está na tela, no modelo, nas ações ou na pausa.
- **Modelo**: domina o tempo de uma tarefa com visão. Na triagem, `qwen/qwen4-35b-a3b` com `reasoning=low` ficou em torno de 1,1 s por chamada. O cliente HTTP agora mantém a conexão aberta entre chamadas; numa sonda de 4 chamadas de texto ao OpenRouter, a mediana com conexão reaproveitada foi cerca de 50 ms menor que com conexão nova, com bastante ruído da rede.
- **Provedores**: o padrão continua OpenRouter/Qwen. `BRO_PROVIDER` (ou `--provider`) troca para OpenAI direto ou Anthropic (Claude) via `build_planner`, mantendo o mesmo contrato de plano e a reserva de modelo. Cada provedor tem seu adaptador e seus parâmetros: a OpenAI direta rejeita `max_tokens` e o campo `reasoning` do OpenRouter, então o adaptador envia `max_completion_tokens` e não manda temperatura; os Claude atuais rejeitam `temperature`, então o adaptador Anthropic a omite e usa `max_tokens` próprio. Em 31/12 os três responderam tarefas reais (texto e foto); o Qwen continuou o mais rápido na janela de teste. Medições e interrupções em [BENCHMARKS.md](BENCHMARKS.md).
- **Ajudante persistente**: `MacScreen` abre `bro-native serve` uma vez por tarefa, manda comandos em JSON por linha e fecha no fim (`Agent.close()`). Comandos de leitura podem ser repetidos uma vez se o processo cair enquanto ocioso; `run` nunca é repetido sozinho, para um clique não acontecer duas vezes. O ajudante cria uma fonte de eventos nova a cada ação: com a mesma fonte, digitar logo depois de `cmd+a` não substituía a seleção em campos de texto.
- **Próximas otimizações**: o caminho de Acessibilidade para janelas nativas já existe; falta validá-lo (e ajustar o que for preciso) em apps de terceiros, navegadores e apps Electron, e criar o caminho de página em texto via DOM/Playwright para compras e formulários. Streaming de ações só depois de colocar `need_confirmation` antes de `actions` e manter a trava fora do modelo. Antes de tentar de novo a pausa que observa a tela, é preciso um jeito confiável de saber que a última ação terminou de aparecer na tela.

## Extensões previstas

- **Outro provedor**: use `BRO_PROVIDER=openrouter|openai|anthropic` ou passe `--provider` no `run`/`serve`/`doctor`. Para um gateway compatível com OpenAI, ajuste `BRO_API_BASE`, `BRO_MODEL` e `BRO_API_KEY_ENV`. O código dos planejadores e a fábrica `build_planner` ficam isolados em `planner.py`; todos os provedores recebem o mesmo prompt (`build_user_prompt`) e o mesmo contrato de plano.
- **Outra tela**: `Agent` recebe qualquer objeto com `doctor`, `capture`, `cursor`, `run_native` e `open_target`. Opcionalmente, `accessibility()` (devolve `{"ok": True, "elements": [...], "app": ..., "window": ...}`) e `ax_act("press"|"focus", id)` ligam o caminho de elementos; sem esses dois métodos, ou com `BRO_AX=vision`, o agente usa só a foto. `FakeScreen` é o exemplo para testes offline.
- **Outro planejador**: `plan(task, frame, history, step, max_steps, confirmed_notes=None, last_error="", elements=None, app_name="", window="")`. Quando `elements` vem preenchido, `frame` é `None`; quando vem `None`, `frame` é a foto em JPEG. Planejadores antigos que não aceitem os três últimos parâmetros precisam ser ajustados em uma linha.
- **Outra solução**: a API HTTP já expõe o ciclo completo, incluindo a trava de confirmação pelo rótulo do botão. Um adaptador MCP fino pode envolver os mesmos endpoints.
- **Voz**: o painel usa a API de reconhecimento do navegador quando disponível. O próximo passo é captura local no Mac (por exemplo, Whisper ou Speech framework) dentro do próprio núcleo.

## Aplicativo nativo e conversa por voz

```mermaid
flowchart LR
    M[Microfone] --> V[VAD local: fala e silêncio de 420 ms]
    V --> W[WebSocket OpenAI Realtime: gpt-live-transcribe]
    W --> T[Texto parcial e final]
    T --> C[Contexto limitado: 8 mensagens + resumo]
    C --> E[Motor local POST /api/tasks]
    E --> L[Planejar, confirmar, agir]
    L --> U[Janela nativa: bolhas, ações, confirmação]
    U --> F[Voz do sistema, opcional]
```

- **Uma conexão de voz por sessão**: o `VoiceListener` mantém o motor de áudio e o WebSocket abertos. Enquanto o app pensa, age ou fala, ele fica pausado e descarta o som (inclusive a própria voz); ao voltar a ouvir, usa a mesma conexão. Um silêncio de 420 ms depois da fala encerra o turno (`BRO_VAD_SILENCE_MS` ajusta). O modelo `gpt-live-transcribe` não tem detecção de turno no servidor, então o commit é nosso.
- **Painel que não rouba o foco**: a janela é um `NSPanel` não ativante e flutuante, com ícone na barra de menu. O app é acessório (sem ícone no Dock). Quando você fala com a janela aberta, o app que está na frente continua sendo o alvo da Acessibilidade; o atalho global ⌥⌘Espaço usa `RegisterEventHotKey` (Carbon) e não exige permissão extra.
- **Contexto com teto**: o app mantém `dialogue` (só falas da pessoa e respostas do Bro; ações e erros ficam de fora). `buildContext` corta cada mensagem recente em 340 caracteres, limita as mensagens antigas a um resumo de 520 caracteres e o bloco inteiro a ~3400 caracteres. O motor valida `context` até 4000 caracteres. O planejador recebe `CONVERSA RECENTE` antes de `[NOVA MENSAGEM DA PESSOA]`; atalhos, histórico da tarefa e trava de risco continuam olhando só a mensagem nova.
- **Abrir aplicativos**: o atalho local entende frases naturais (“abre pra mim o chatGPT, o aplicativo”, “abre o chatgpt no meu computador”). O `open_target` espera o app aberto vir para a frente (até 2,6 s, conferindo por `lsappinfo`) antes de o planejador olhar a tela de novo. Se `open -a Nome` falha porque o pacote tem sufixo (`WhatsApp 2.app`), ele procura o `.app` por nome normalizado. O prompt também proíbe trocar o app por um site.
- **Takeover**: no motor puro, `BRO_TAKEOVER=active` (padrão) pausa só quando o ponteiro está em movimento na checagem; `move` restaura a regra antiga; `off` desliga. O app de voz abre o próprio motor com `off`, e a trava de confirmação continua igual.

## Verificação probabilística do resultado

```mermaid
flowchart LR
    A[Ação executada] --> O[Observação: app em primeiro plano, janela e controles]
    O --> V[API de Decisões do OpenRouter: Jev 1.16]
    V -->|falhou ou recusou| G[Google Gemini Decision 2]
    V --> P{Chance de cumprido >= 80%?}
    G --> P
    P -->|sim| D[done + confiança na resposta]
    P -->|não, e falta informação sua| U[needs_user com a pergunta]
    P -->|não, e dá para agir| N[Devolve evidência ao planejador e tenta de novo]
```

- **Três perguntas `noul` numa chamada**: `goal_achieved` (o pedido foi realmente cumprido, olhando a observação atual?), `needs_user_input` (alguma informação que só a pessoa tem é realmente necessária agora?) e `requires_action` (o pedido é para operar o computador ou é uma pergunta geral?). O verificador devolve probabilidades de 0 a 1, não texto; o limite padrão para aceitar é `BRO_VERIFY_THRESHOLD=0.80`.
- **O que vai no estado**: o pedido original, as ações que o agente diz ter executado e a observação lida agora (app em primeiro plano via `lsappinfo`, janela e controles pela Acessibilidade; uma foto atual só quando o passo não tem controles úteis). Os casos de sucesso e falha do teste de 31/12 mostraram que a observação é decisiva: com “ChatGPT em primeiro plano” o Jev deu 0,98 a 0,99; com o Chrome na frente e o mesmo relato de ação, 0,04 a 0,08.
- **Abrir um app**: o `open_target` agora devolve a evidência (qual app veio para a frente) e lança erro se o app não chegar à frente em 2,6 s. Para um lote que só abre apps ou sites, a conferência acontece imediatamente, sem esperar o planejador nem a pausa de 900 ms; se a probabilidade passar do limite, a tarefa termina com uma frase curta e a confiança. Se não passar, a evidência volta ao planejador em vez de ele perguntar “o app está instalado?”.
- **Perguntas**: quando o planejador devolve uma pergunta sem ações, o verificador decide. Se o objetivo já está confirmado, a pergunta é descartada e sai uma confirmação curta. Se o objetivo não está confirmado e não falta informação sua, o planejador é avisado de que não deve perguntar e tenta agir; se realmente falta uma informação que só você tem, a pergunta chega normalmente. Respostas de conversa sem ação só são aceitas sem essa checagem quando o verificador entende que não era um pedido de ação.
- **Acessibilidade atrasada após troca de app**: o ajudante lê o app em primeiro plano pelo `NSWorkspace`, que pode ficar alguns instantes (mais de 560 ms na medição local) com o app anterior logo depois de abrir um app. Por isso a observação usa o `lsappinfo` (ao vivo) como verdade para o app em primeiro plano e descarta a lista de controles quando ela ainda é do app antigo. Em tarefas que não são só abrir app, uma foto nova é capturada para o verificador julgar o resultado visual.
- **Custo e falha**: cada checagem custa cerca de US$ 0,000007 com Jev e US$ 0,000017 com Gemini Decision 2 (medição local de 31/12). Se o modelo principal falhar, recusar ou vier sem probabilidade, o reserva é consultado; se nenhum responder, a tarefa segue o fluxo antigo e fica sem `confidence`. O verificador não é uma trava de segurança: a confirmação de ações de risco continua no código e antes da execução.
- **Nomes de apps em português**: se `open -a` falha com um nome que o usuário fala em português (por exemplo “Calculadora”), o `open_target` procura o alias conhecido (`Calculator`) e depois um `.app` instalado pelo nome normalizado.

## Linux e Windows

- **App de mesa Tkinter**: `src/bro/desktop.py` sobe o mesmo `TaskManager` e a mesma API local dentro do próprio processo (porta efêmera em `127.0.0.1`) e conversa com ela por HTTP. A janela tem o logo do Bro, conversa, modos **Agir** e **Simular**, cartão de confirmação e botão de parar. Enquanto uma tarefa ao vivo roda, a janela sai da frente para os cliques chegarem ao app certo; volta quando a tarefa termina ou quando precisa de aprovação.
- **Linux (X11)**: `LinuxScreen` tira a foto com `import` do ImageMagick, reduz para JPEG com `convert`, move/clica/rola com `xdotool`, cola texto Unicode com `xclip` e abre apps por comando ou arquivo `.desktop`. O `bro doctor` avisa quais ferramentas faltam. Wayland nativo ainda não tem captura; a sessão precisa de X11 (ou XWayland).
- **Windows**: `WindowsScreen` executa pequenos scripts do Windows PowerShell com `System.Drawing` (captura e JPEG) e `user32.dll` (`SetCursorPos`, `mouse_event`, `keybd_event`), sem pacote Python extra. Texto com acentos vai pela área de transferência e Ctrl+V. Apps são abertos por `Start-Process`, com apelidos em português (por exemplo “Calculadora” → `calc`).
- **Sem árvore de Acessibilidade**: nesses dois sistemas `accessibility()` devolve uma lista vazia de propósito, então o agente segue pelo caminho de foto e coordenadas. A trava pelo rótulo real do botão é só do Mac; a lista de palavras de risco, o pedido de confirmação do modelo, a verificação probabilística e a parada continuam iguais.
- **Build e testes**: `.github/workflows/desktop.yml` roda os 252 testes no Ubuntu (com Xvfb) e no Windows, gera `Bro-linux-x86_64.tar.gz` e `Bro-windows-x64.zip` com PyInstaller em cada envio para a principal, faz um teste rápido abrindo e fechando o executável e anexa os dois arquivos quando uma tag `v*` é enviada.

## Estrutura de pastas

```text
bro/
├── README.md
├── LICENSE
├── Makefile
├── pyproject.toml
├── app/
│   ├── Resources/Info.plist
│   └── Sources/
│       ├── main.swift
│       ├── AppDelegate.swift
│       ├── AppModel.swift
│       ├── RootView.swift
│       ├── EngineClient.swift
│       ├── Transcriber.swift
│       ├── AudioCapture.swift
│       ├── VoiceListener.swift
│       ├── SpeechSpeaker.swift
│       ├── SelfTest.swift
│       └── Models.swift
├── native/BroNative.swift
├── scripts/bench_local.py
├── scripts/bench_live_ab.py
├── scripts/bench_live_ax.py
├── scripts/build_app.sh
├── src/bro/
│   ├── agent.py
│   ├── cli.py
│   ├── config.py
│   ├── fastpath.py
│   ├── models.py
│   ├── planner.py
│   ├── safety.py
│   ├── screen.py
│   ├── server.py
│   └── ui.html
├── tests/
│   ├── BroTestLab.swift
│   ├── conftest.py
│   ├── fixtures/loja.html
│   ├── test_agent.py
│   ├── test_cli.py
│   ├── test_config.py
│   ├── test_fastpath.py
│   ├── test_open_app.py
│   ├── test_planner.py
│   ├── test_verifier.py
│   ├── test_verifier_agent.py
│   ├── test_safety.py
│   └── test_server.py
└── docs/
    ├── API.md
    ├── ARCHITECTURE.md
    ├── BENCHMARKS.md
    ├── RESEARCH.md
    └── assets/painel.png
```
