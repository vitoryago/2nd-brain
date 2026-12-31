# Pesquisa: o que existe no X e no GitHub (30/12/2026)

Esta nota registra o que foi pesquisado antes e durante a primeira versão do Skydive Open Source. Números de estrelas mudam rápido; os valores abaixo são uma foto do dia 30/12/2026, por volta das 17h25 no horário de Brasília, lidos na API pública do GitHub. Trechos de posts do X foram vistos por busca pública, não são a íntegra das conversas.

## O que é o “Skydive” da OpenAI

Em 14/12/2026 a OpenAI anunciou o Skydive dentro do app de desktop do ChatGPT para macOS (depois, em 18/12, para Windows). A proposta é controlar o computador por voz ou texto, com o modelo vendo um fluxo contínuo da tela, agindo enquanto a pessoa ainda fala, desenhando anotações por cima dos apps e parando com botão, `Esc` duas vezes ou movimento do mouse. A empresa divulgou ganhos de velocidade (17× na configuração padrão, até 26× na mais rápida, e cerca de 2 minutos contra 11 em tarefas do OSWorld 2.1), sempre comparando com o próprio recurso anterior de computer use. **Esses números são alegações da OpenAI e não foram reproduzidos por nós.**

Fontes: [Meet Skydive (OpenAI)](https://openai.com/index/meet-skydive), [TechCrunch](https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use), [9to5Mac](https://9to5mac.com/2026/12/14/openai-launches-skydive-a-new-way-to-control-your-mac-by-voice-with-chatgpt), [MarkTechPost](https://marktechpost.com/2026/12/15/openai-skydive-brings-real-time-voice-computer-use-to-chatgpt-on-mac).

Em poucos dias surgiram dezenas de alternativas abertas. O que se via no X era um misto de projetos funcionais, listas de links e repositórios só com um README prometendo novidades. O desconforto que motivou este projeto veio de relatos de uso real: as opções abertas testadas pareciam **lentas**, e a sugestão foi montar uma própria que fosse rápida e reaproveitável em outras soluções.

## Panorama dos projetos abertos

| Projeto | Estrelas em 30/12 | Stack | O que se destaca | Ideia que inspirou este projeto |
| --- | ---: | --- | --- | --- |
| [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) | 47.657 | Python + Swift + Rust, MIT | App de barra de menu no macOS, voz e tela, qualquer modelo, modos Drive/Background/Dry-run/Guide, comandos instantâneos, Whisper local, servidor MCP e muitas medições. É o mais popular disparado. | Comandos que não chamam o modelo; comandos em streaming; dry-run como primeira experiência; pausa quando o mouse físico se mexe; benchmark de cada etapa. |
| [saadkamal/opensky](https://github.com/saadkamal/opensky) | 9.931 | JavaScript / Node | App para macOS, Windows e Linux, comandos locais em várias línguas, modelos locais e de nuvem, fluxos salvos, muitas traduções e downloads assinados. | Gramática de comandos naturais em português; modo “decidir depois” sem chave; separar o modo de fala do modelo. |
| [lymvista/DeskDive](https://github.com/lymvista/DeskDive) | 7.265 | Rust + Obj-C, Apache-2.0 | Binário CLI/TUI/MCP funcional com menos de 25 MiB, OCR com Vision, pausa por input físico, confirmação local e benchmarks em quatro ambientes. | Confirmação local fora do alcance do modelo; foco em ser “olhos e mãos” para outras ferramentas, não só um app final. |
| [web-casa/divemakeup](https://github.com/web-casa/divemakeup) | 1.606 | Go | Alternativa leve para macOS, Windows e Linux, com anotações na tela e foco em somente leitura por padrão. | Ser leve e ter um modo seguro por padrão. |
| [starixs/StarDive](https://github.com/starixs/StarDive) | 1.518 | Python | Alternativa para macOS e Windows. | Mostra que Python é uma escolha viável para iterar rápido em protótipos. |
| [Valen-Team/open-skydive](https://github.com/Valen-Team/open-skydive) | 892 | JavaScript/Electron, Apache-2.0 | Alternativa multiplataforma com OCR, ASR local, aprovação de cliques e app v0.7.0 notarizado pela Apple. | Aprovação de cliques como parte do produto. |
| [EschatiaLabs/localdive](https://github.com/EschatiaLabs/localdive) | 725 | Python, Apache-2.0 | Foco em rodar tudo localmente, com fala e visão no próprio computador; pacote v0.3.0 via PyPI, npm e Homebrew. | Prioridade a privacidade e opção local. |
| [Steelman-Labs/open-skydive](https://github.com/Steelman-Labs/open-skydive) | 233 | Python/QML, Apache-2.0 | Controle por voz para Mac com STT local em MLX e o modelo Dexter-1; roda via `uv`, sem binário pronto. O próprio README avisa de pelo menos 700 ms de latência e erros em alguns gestos. | Ser um núcleo pequeno o suficiente para outras pessoas estudarem e combinarem. |
| [vibheksoni/skydive-sdk](https://github.com/vibheksoni/skydive-sdk) | 53 | Python | Prova de conceito que roda o cliente Skydive da OpenAI contra um servidor local, com SDK e MCP. | Interessante como engenharia reversa, mas não foi usado: depende de patchear um app proprietário e é uma prova de conceito, não um motor aberto. |
| [openskydive/skydive](https://github.com/openskydive/skydive) | 3 | — | README dizendo “em trabalho, atualizações em breve”, sem código ou licença. | Exemplo do motivo de não confiar só em listas de links. |

Outros projetos encontrados na busca do GitHub, sem avaliação técnica profunda: `ThinkFlowLab/openSkydive` (536 estrelas, Python + TypeScript + Rust/Tauri, Apache-2.0, app v0.3.4), `Mars-CRM-Agent/OpenSkydive` (406, JavaScript + C# + Swift + Rust, MIT, servidor MCP em segundo plano), `anycua/kalino` (339, Rust + Swift, Apache-2.0), `manurueda/dardo` (220, Rust), `nafisfaysal/OpenSkydive` (201, Swift), `elreco/opendive` (201, JavaScript), `zicojiao/opendive` (192, Swift). A lista muda a cada dia.

### Segunda leitura: radar de 30/12

Pedimos ao radar de tendências uma conferência à parte, na API do GitHub e na busca do X entre 23 e 30/12. Nada foi publicado nem houve interação. O radar confirmou os números da tabela com diferenças pequenas (por exemplo, Freefall com 47.659 estrelas e OpenSky com 9.931) e trouxe outros projetos que cresceram rápido na semana:

| Projeto | Estrelas | Stack | O que chamou atenção |
| --- | ---: | --- | --- |
| [MiG-NJU/MiniSkydive](https://github.com/MiG-NJU/MiniSkydive) | 1.777 | Python + Swift, Apache-2.0 | Agente full-duplex com artigo acadêmico e um conjunto de testes próprio, o Skydive-Arena. |
| [web-casa/divemakeup](https://github.com/web-casa/divemakeup) | 1.606 | Go, Apache-2.0 | Nativo, leve (o autor fala em cerca de 30 MB de memória) e com anotações que deixam o clique passar. |
| [AliSharjeell/BUADive](https://github.com/AliSharjeell/BUADive) | 1.275 | Rust, MIT | Começa a agir antes de a pessoa terminar a frase e aceita mudar de rumo no meio. |
| [kenveroworks/benson](https://github.com/kenveroworks/benson) | 426 | Swift + C#, MIT | Voz local e ações em streaming; ficou conhecido no X em 29 e 30/12. |
| [loperdev/wingsuit](https://github.com/loperdev/wingsuit) | 585 | Swift, MIT | Agente nativo em Swift para Mac com Claude, OpenAI, OpenRouter ou modelo local. |
| [Grasel-Labs/Versailles](https://github.com/Grasel-Labs/Versailles) | 203 | Swift 6, licença não conferida | Separou o modelo rápido de decisão do modelo que escreve; circulou no X em português no dia 26/12. |

O radar também notou dois cuidados: o `colonelpanic8/freefall`, de 457 estrelas, não é o Freefall do macOS, e sim um cliente para usar o Skydive oficial da OpenAI em Linux, Windows e Android; e o StarDive aparece com licença “NOASSERTION” na API, então não é seguro assumir que é MIT sem ler o arquivo de licença.

### O que aparecia no X

- **@WalidBou07** ([post](https://x.com/WalidBou07/status/2132636600739778992)) contou que montou o Freefall em cerca de 30 minutos com modelos Astra 6.3 e Fable 5.2, e que usou o próprio Skydive para guiar os modelos. É divulgação do autor; não verificamos o tempo de construção.
- **@AgentSparko** ([post](https://x.com/AgentSparko/status/2132814418312380491)) destacou que surgiram várias versões abertas em menos de um dia, citando o Freefall para macOS e o Opensky para mais sistemas.
- **@theresanaiforit** ([post](https://x.com/theresanaiforit/status/2135873673446007018)) publicou uma lista de alternativas ordenadas por estrelas; os números já eram diferentes dos nossos um dia depois, o que mostra como o ranking é escorregadio.
- **@LoopOpss\_** ([post](https://x.com/LoopOpss_/status/2133630974193701318)) comparou três opções e destacou o DeskDive para quem programa com Claude Code, Codex ou Cursor.
- Em posts sobre modelos, o **Qwen4-35B** apareceu como opção rápida para controlar o computador; um post de **@leo114119** ([link](https://x.com/leo114119/status/2136031636735070318)) citava 219 ms contra 504 ms em algum teste. Não conferimos o teste original, mas o Qwen4 foi incluído na nossa triagem de modelos e foi o que teve melhor combinação de latência e acerto de alvo no nosso teste pequeno.
- A queixa mais repetida na semana, segundo o radar, foi **velocidade e custo**: os primeiros clones, sobretudo os feitos com Electron ou Python e os que usam o Gemini Live, ainda parecem lentos e às vezes clicam no lugar errado. Os números de latência desses projetos são declarados pelos autores; não instalamos nem medimos nenhum deles nesta máquina. Isso reforça a escolha de atalhos sem modelo, lotes de ações e um núcleo pequeno.

### Ideias do radar que aproveitamos ou deixamos para depois

| Ideia | De onde veio | Situação no Skydive Open Source |
| --- | --- | --- |
| Atalhos que não chamam o modelo | Freefall, OpenSky | **Já está** em `fastpath.py`, com comandos em português e inglês. |
| Parar quando o mouse físico se mexe | Freefall, DeskDive | **Já está**: o laço pausa antes do próximo passo. |
| Confirmação fora do modelo | DeskDive, Freefall | **Já está**: a lista de risco e o pedido de confirmação ficam no núcleo, não só no prompt. |
| Parar durante a espera entre passos | Radar desta rodada | **Já está**: a espera depois de uma ação acorda na hora quando você pede para parar. |
| Ajudante nativo sempre ligado | X Content (testes de 23 e 30/12) | **Já está**: um processo por tarefa atende captura e ações; a captura caiu para cerca de 80 ms (mediana de 10 rodadas) numa medição com a máquina calma. |
| Espera que segue quando a tela para de mudar | X Content, Steelman-Labs | **Suspensa por enquanto**: na comparação ao vivo o modo novo fez mais passos e o modelo repetiu ações; junto com isso, descobrimos um problema separado de digitação após `cmd+a` no ajudante ligado, que foi corrigido. Não isolamos quanto foi da espera e quanto foi do resto. A pausa fixa continua, agora acordando na hora se você pedir para parar. Detalhes em [BENCHMARKS.md](BENCHMARKS.md). |
| Conexão reaproveitada com o provedor | X Content | **Já está**: o cliente HTTP mantém a conexão aberta entre chamadas do mesmo planejador. Numa sonda curta de texto, a mediana caiu cerca de 50 ms, com bastante ruído. |
| Usar as contas e créditos de modelo da própria pessoa | Pedido do dono do projeto (31/12) | **Já está**: OpenRouter continua o padrão; OpenAI e Anthropic (Claude) direto entram com `SKYDIVE_PROVIDER` ou `--provider`, cada um com principal, reserva e chave próprios. Modelos escolhidos por medição local em 31/12; veja [BENCHMARKS.md](BENCHMARKS.md). |
| App nativo com voz em tempo real e abertura de apps de verdade | Pedido do dono do projeto (31/12) | **Já está**: app Swift/SwiftUI com janela flutuante e barra de menu, escuta automática com `gpt-live-transcribe` em uma conexão reaproveitada, atalho global ⌥⌘Espaço, confirmação por botões e abertura de `ChatGPT.app`/`WhatsApp 2.app` por nome. |
| Dois caminhos, um rápido e um planejador | Freefall, DeskDive | **Parcial**: já existem atalho instantâneo e planejador; falta um modelo rápido separado para triar tarefas. |
| STT local em streaming e ação antes de a frase terminar | Benson, BUA Dive, Steelman-Labs | **A fazer**: hoje a entrada é por texto e o botão de microfone do painel usa o reconhecimento do navegador, ainda não validado com fala real. |
| Memória curta da conversa sem estourar o contexto | Pedido do dono do projeto (31/12) | **Parcial**: o app envia até 8 mensagens recentes + resumo curto (limite ~3.400 caracteres; servidor recusa acima de 4.000), então correções como “não, o aplicativo” são entendidas. Fica só na sessão; ainda não há memória de longo prazo nem resumo gerado por modelo. |
| Verificação probabilística do resultado com modelo de decisão | Pedido do dono do projeto (31/12) | **Já está**: depois de agir, o motor consulta TypeSafe Jev 1.16 (reserva Google Gemini Decision 2) pela API de Decisões do OpenRouter e recebe probabilidades de “pedido cumprido”, “precisa de informação sua” e “é pedido de ação”. Acima de 80%, conclui e mostra a confiança; abaixo, devolve a evidência ao planejador em vez de aceitar um “pronto” ou fazer pergunta redundante. Este é o “Jav” (J-E-V) da TypeSafe e a opção do Google que o dono citou; os dois ficam selecionáveis por variável de ambiente. Medições em [BENCHMARKS.md](BENCHMARKS.md). |
| Árvore de Acessibilidade e OCR local antes da imagem | DeskDive, BUA Dive | **Parcial (31/12)**: a Acessibilidade do Mac já entrega botões, links, campos e textos da janela em foco, e o modelo planeja só com esse texto, sem foto, quando há controles úteis. OCR local ainda não existe. Validado na janela de teste; uma leitura local no Chrome (página própria, perfil isolado) trouxe 37 elementos em 43,5 ms com rótulos e botões, mas ainda não foi usada para concluir tarefa em site real. |
| Sessão de modelo já aquecida e resumo do histórico em paralelo | BUA Dive, Freefall | **Parcial**: a conexão com o provedor e o ajudante nativo já são reaproveitados; falta separar um modelo rápido de triagem e resumir histórico em paralelo. |
| Página do navegador em texto para um modelo só de texto | X Content (teste da loja local) | **A fazer**: é o caminho comprovado nos testes deles (16,0 s de mediana para comprar), mas pede um adaptador de navegador (DOM/Playwright) e um modelo que não aceita imagem, como o INTELLECT-4. O caminho de Acessibilidade do Mac é outro: ele só vê a página se o navegador expuser os elementos; isso ainda não foi medido. |
| Ler botões pela Acessibilidade do Mac antes da foto | X Content, DeskDive | **Já está (30/12, noite)**: o ajudante lista botões, links, campos e textos da janela em foco (`ax`), pressiona e foca por id (`ax_press`, `ax_focus`) e o planejador recebe só texto, sem imagem, quando há controles úteis. A trava de confirmação também olha o rótulo real do botão. Resultado na janela de teste: escrever no campo caiu de 3,60 s para 1,92 s de mediana (3/3 dos dois lados), e a tarefa de botão mais campo acertou 3/3 contra 1/3 da foto. Falta validar em Safari, Chrome, Electron e apps de terceiros, e o DOM continua pendente. Veja [BENCHMARKS.md](BENCHMARKS.md). |

## Decisão: começar um núcleo próprio em vez de forkar um app grande

As alternativas mais populares já resolvem muita coisa, mas têm pesos diferentes:

- **Freefall** é completo e maduro, porém grande: app Swift, cérebro Python, clientes Rust, muitos módulos e um repositório de dezenas de MB. Forkar traria velocidade inicial, mas também todo o custo de entender e manter uma base enorme para quem quer só reaproveitar o motor em outra solução.
- **Opensky** é JavaScript/Node com Electron e um repositório de mais de 100 MB. Excelente para usuário final, pesado para embutir em qualquer coisa.
- **DeskDive** é Rust nativo e muito bem posicionado para MCP, mas exige toolchain Rust e uma configuração maior para começar. É um candidato natural a parceiro ou adaptador no futuro.
- **Projetos menores** são ótimos para aprender, mas muitos ainda são protótipos de poucos dias.

Optamos por um **núcleo original, MIT, sem dependências Python obrigatórias**, com uma fronteira clara entre o cérebro (plano), os olhos/mãos (ajudante Swift) e as entradas (CLI, HTTP, Python). A primeira versão prioriza:

1. caminho instantâneo para comandos comuns, sem rede;
2. um modelo de visão só quando necessário, com lotes de ações;
3. confirmação humana e pausa por movimento do mouse;
4. API local para outras soluções usarem.

Nenhum código dos projetos acima foi copiado para o repositório. As ideias são creditadas aqui e a licença do nosso código é MIT.

## O que ainda falta pesquisar

- **Comparação justa**: rodar a mesma bateria de tarefas (por exemplo, abrir um app, preencher um formulário, editar texto, comprar numa loja de teste) no Skydive Open Source, Freefall, Opensky e DeskDive, medindo acerto, tempo e custo. Só temos números do nosso próprio protótipo.
- **O que exatamente estava lento** nas alternativas testadas: qual tarefa, qual etapa (início, fala, primeiro clique, modelo) e em qual máquina. Vale perguntar a quem testou antes de otimizar no escuro.
- **Modelos e roteamento**: testar mais modelos de visão e rotas de baixa latência com um conjunto maior de telas, incluindo sites reais e apps nativos.
- **Voz local**: comparar Whisper local, Speech framework e os modelos de áudio do provedor para entrada contínua em português.
- **MCP**: estudar a adoção do padrão do DeskDive ou expor um servidor MCP próprio para agentes de programação.
- **Acessibilidade em apps reais**: a janela de teste é um app AppKit simples. Uma leitura inicial no Chrome (página local) mostrou botões e campos bem rotulados, e um app Electron do dia a dia expôs 102 elementos em cerca de 230 ms; ainda faltam Safari, apps nativos de terceiros e tarefas completas nesses apps, além de decidir quando a lista está grande demais para confiar nela. Falta também entender elementos ocultos que aparecem na árvore de um app (por exemplo, painéis internos não visíveis) para não oferecer ao modelo um controle que a pessoa não vê.

## Segunda verificação: retrato do ecossistema às 20h27 UTC de 30/12

O agente **X** do OpenBot consultou a API do GitHub e cruzou com fontes secundárias (ele não abre o X e não executou nenhum app). Números da API, arredondados para baixo; estrelas medem atenção, não qualidade, e as descrições são o que cada projeto diz de si, não validação independente.

| Projeto | Estrelas | Forks | Licença na API | O que diz ser |
| --- | ---: | ---: | --- | --- |
| walidboulanouar/freefall | 47.663 | 7.786 | MIT | Voz e tela para macOS, com builds para Windows e Linux, gate de segurança e MCP |
| saadkamal/opensky | 9.931 | 1.498 | MIT | App desktop por voz ou texto, modelos de nuvem ou locais |
| lymvista/DeskDive | 7.266 | 820 | Apache-2.0 | Binário Rust pequeno de captura, controle, voz e MCP para agentes de código |
| MiG-NJU/MiniSkydive | 1.777 | 252 | Apache-2.0 | Pesquisa full-duplex com artigo e o benchmark Skydive-Arena |
| web-casa/divemakeup | 1.607 | 124 | Apache-2.0 | Alternativa em Go, com anotações que deixam o clique passar |
| starixs/StarDive | 1.518 | 193 | não identificada | Derivação do Freefall para macOS e Windows |
| AliSharjeell/BUADive | 1.275 | 193 | MIT | Ouve enquanto age e aceita mudar de direção no meio |
| Valen-Team/open-skydive | 892 | 218 | Apache-2.0 | Barra estilo Spotlight, OCR e fala locais, aprovação de cliques |
| EschatiaLabs/localdive | 725 | 190 | Apache-2.0 | Alternativa com modelos locais e MCP |
| kenveroworks/benson | 426 | 71 | MIT | App nativo com voz local, ações antes do fim da fala, skills e tarefas agendadas |
| manurueda/dardo | 220 | 16 | MIT | Reescrita em Rust que usa Claude Code, ChatGPT ou modelo próprio |
| Grasel-Labs/Versailles | 203 | 24 | Apache-2.0 | App Swift em português e inglês, com confirmação falada |

Cuidados que o relatório levanta:

- **Nomes repetidos enganam.** `Anil-matcha/open-skydive` tem milhares de estrelas, mas o repositório é de 2023 e carrega estrelas de outro momento. Existem dois `freefall` e vários `OpenSkydive`; o mapa em [Which OpenSkydive is which](https://openskydive.ai/which-openskydive/) separa um do outro.
- **Números de terceiros são reportados, não conferidos por nós.** Os benchmarks do Skydive da OpenAI, do MiniSkydive, do OpenSkydive-9B e dos apps de voz são publicados pelos próprios autores. Não temos comparação nossa contra eles; os nossos números estão em [BENCHMARKS.md](BENCHMARKS.md).
- **O consenso técnico descrito no relatório** é que a camada de “foto, modelo, clique” já foi copiada por muitos. A diferença percebida como “Skydive de verdade” vem de controle contínuo, memória e segurança fora do modelo. O relatório recomenda priorizar, nesta ordem: régua de medição antes de trocar de modelo; ler a tela por Acessibilidade ou página em texto antes de depender só de pixels; trava de segurança fora do modelo; memória e skills reutilizáveis.

Essas três primeiras recomendações já aparecem nas linhas “A fazer” e “Parcial” da tabela acima. As duas primeiras são a próxima aposta para compras e formulários; a trava de confirmação e a lista de risco já existem no núcleo e não dependem do que o modelo responde.

## Fontes consultadas em 30/12/2026

- [OpenAI — Meet Skydive](https://openai.com/index/meet-skydive)
- [API do GitHub](https://api.github.com/repos/walidboulanouar/freefall) e repositórios citados na tabela
- [Freefall — README](https://github.com/walidboulanouar/freefall)
- [Opensky — README](https://github.com/saadkamal/opensky)
- [DeskDive — README e arquitetura](https://github.com/lymvista/DeskDive)
- [Valen-Team/open-skydive](https://github.com/Valen-Team/open-skydive), [EschatiaLabs/localdive](https://github.com/EschatiaLabs/localdive), [openskydive/skydive](https://github.com/openskydive/skydive)
- Posts do X ligados ao longo do texto, vistos por busca pública.
