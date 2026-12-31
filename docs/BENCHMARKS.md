# Medições

Tudo aqui foi medido em **30/12/2026** numa única máquina: **Apple M4 Pro, 48 GB de RAM, macOS 26.7.3**, tela principal de **1512 × 982 pontos**, saída de vídeo em Retina (captura de 3024 × 1964 reduzida para 1280 × 831). As chamadas ao modelo usaram OpenRouter com `provider.sort = "throughput"`. Não controlamos a carga dos provedores nem a rede; os tempos variam.

Nota de nome: até 31/12/2026 o projeto se chamou Skydive e, por algumas horas, Vigia. As medições antigas mantêm o texto que foi digitado nos testes e as referências ao produto da OpenAI. São medições do nosso protótipo, não um ranking contra o Skydive da OpenAI nem contra Freefall, Opensky ou DeskDive. Não rodamos a mesma bateria nesses projetos.

## Atalhos locais e captura

### Captura de tela

10 capturas consecutivas depois de uma captura de aquecimento, com ScreenCaptureKit pelo ajudante nativo:

| | ms |
| --- | ---: |
| Mínimo | 174,0 |
| Mediana | **177,7** |
| Máximo | 230,7 |
| Todas as rodadas | 177,4 · 175,0 · 174,7 · 230,7 · 214,2 · 178,0 · 184,6 · 190,5 · 174,0 · 174,8 |

Inclui acordar o processo Swift, pedir a lista de telas ao ScreenCaptureKit, capturar, redimensionar e codificar em JPEG. A primeira captura depois de iniciar o ajudante costuma ser mais lenta.

### `role para baixo` pelo Terminal

6 execuções de cada, medindo o processo inteiro (`bro run ... --json`) e o tempo interno do agente:

| Modo | Núcleo, mediana | Terminal completo, mediana | Núcleo, todas | Terminal, todas |
| --- | ---: | ---: | --- | --- |
| Simulado (padrão) | **74,6 ms** | **156 ms** | 76,7 · 75,0 · 76,0 · 74,2 · 71,7 · 73,0 | 178 · 160 · 156 · 156 · 155 · 155 |
| Ao vivo (`--live`) | **161,9 ms** | **246 ms** | 161,1 · 161,5 · 163,0 · 161,4 · 165,5 · 162,4 | 244 · 246 · 246 · 250 · 251 · 244 |

O tempo do Terminal inclui iniciar o Python, importar o pacote e ler a configuração. O núcleo inclui ler o estado da tela e, no modo ao vivo, enviar o evento de rolagem. Nenhum modelo ou chamada de rede é usado.

### Atalhos pelo servidor já ligado

Requisições HTTP contra `bro serve` em `127.0.0.1`, medidas com `POST /api/tasks` e consultas a cada 20 ms até o estado final:

| Tarefa | Modo | Núcleo | Parede até detectar o fim |
| --- | --- | ---: | ---: |
| `role para baixo` | simulado | 74,7 ms | 111 ms |
| `nova aba` | simulado | 76,4 ms | 79 ms |
| `pressione esc` | ao vivo | 207,0 ms | 216 ms |

O tempo de parede inclui o intervalo de consulta e a latência do HTTP local. Não é possível comparar diretamente com o Terminal porque o servidor já está iniciado.

## Triagem de modelos de visão

O objetivo era escolher o modelo padrão. A tela usada foi a mesma (macOS com uma janela de código ao fundo), reduzida para 1280 × 831, com o prompt do sistema deste projeto (cerca de 2 mil tokens de entrada por chamada) e `temperature=0.1`, `max_tokens=520`, `response_format=json_object`.

É uma **triagem pequena**, feita para descartar opções lentas ou que não devolvem o formato pedido, não um estudo estatístico.

### Primeira rodada: uma tarefa, duas chamadas por configuração

Tarefa: “Clique no botão *New chat* no topo esquerdo da janela.”

| Modelo | Raciocínio enviado | Mediana | JSON válido | Observação |
| --- | --- | ---: | ---: | --- |
| `qwen/qwen4-35b-a3b` | `effort: low` | 1.345 ms | 2/2 | Cliques plausíveis no botão. |
| `qwen/qwen4-35b-a3b` | omitido | 1.169 ms | 2/2 | Também plausível; sem ganho claro. |
| `qwen/qwen4-35b-a3b` | `enabled: false` | 826 ms | 2/2 JSON | 0/2 ações utilizáveis: `x` e `y` vieram como listas em vez de números. |
| `deepseek/deepseek-v4.1-flash-1214` | omitido | 1.156 ms | 2/2 | Resposta curta e plausível nessa tarefa. |
| `openai/gpt-6-luna` | `effort: low` | 2.181 ms | 2/2 | Mais lento nesta medição. |
| `moonshotai/kimi-k3.2-flash` | omitido | 2.515 ms | 2/2 | Mais lento nesta medição. |
| `qwen/qwen3.7-flash` | `effort: low` | 3.825 ms | 2/2 | Mais lento nesta medição. |
| `google/gemini-4-neon` | `effort: low` | 8.178 ms | 1/2 | A outra resposta estourou os 520 tokens antes de fechar o JSON. |

### Segunda rodada: só o Qwen4, duas tarefas e quatro chamadas por configuração

Tarefas: clicar no ícone de controles no canto superior direito e clicar no campo de texto do rodapé.

| Raciocínio | Mediana | JSON e coordenadas utilizáveis | Alvo certo por inspeção visual | Tempos (ms) |
| --- | ---: | ---: | ---: | --- |
| `effort: low` | **1.132 ms** | 4/4 | 4/4 | 1.163 · 1.100 · 1.192 · 949 |
| `effort: minimal` | 952 ms | 4/4 | 3/4 | 988 · 851 · 916 · 1.065 |
| `effort: none` | 1.032 ms | 2/4 | 2/4 | 1.063 · 1.011 · 777 · 1.052 |
| omitido | 1.119 ms | 4/4 | não avaliado a fundo | 1.228 · 1.006 · 1.009 · 1.774 |

Juntando as duas rodadas, `qwen/qwen4-35b-a3b` com `reasoning=low` teve **6 chamadas, mediana de 1.135 ms**, mínimo de 949 ms e máximo de 1.584 ms. O `minimal` foi cerca de 16% mais rápido, mas errou um dos quatro alvos (clicou a 751, 71 em vez de perto de 960, 57 no ícone de controles). Como um clique errado custa mais do que 180 ms, o padrão ficou `low`.

### Qwen4 contra DeepSeek na mesma tela: três tarefas de clique

Pontos em coordenadas normalizadas de 0 a 1000; “certo” é uma inspeção visual da captura, não um gabarito medido.

| Tarefa | Qwen4 `low` | DeepSeek V4.1 Flash | Qwen4 | DeepSeek |
| --- | --- | --- | --- | --- |
| Clicar no campo de texto “Work with Codex” | (500, 910) | (800, 920) | ✅ dentro da caixa de texto | ✅ dentro da caixa (mais à direita) |
| Clicar no ícone de controles no topo direito | (961, 57) | (752, 60) | ✅ | ❌ |
| Clicar no microfone da caixa de texto | (833, 861) | (833, 988) | ❌ ponto acima do botão | ❌ ponto abaixo da caixa |

Tempos de modelo nessas três chamadas: Qwen4 899 · 1.142 · 1.020 ms (mediana 1.020 ms); DeepSeek 1.181 · 843 · 1.048 ms (mediana 1.048 ms). O DeepSeek é mais barato por token, mas foi menos preciso nas tarefas de localização; o Qwen4 ficou como padrão e o `openai/gpt-6.1-terra` como reserva para falhas de rede ou provedor.

## Tarefas completas com o modelo real

### Teste ao vivo pelo Terminal

Tarefa: “Clique no botão laranja ‘Clique aqui’ e depois digite ‘Skydive funcionou’ no campo de texto.”

- Ambiente: janela de teste flutuante `Bro Test Lab`, com registro em arquivo do que realmente recebeu eventos.
- Resultado: `done`, texto final `Pronto: o botão laranja foi clicado e o campo de texto já contém 'Skydive funcionou'.`
- Tempo total: **5,83 s**; modelo **4,08 s** em 3 chamadas; tela **0,576 s**; 3 ações executadas em 2 lotes (clicar no botão, clicar no campo, digitar).
- Verificação independente: o registro da janela mostrou `click 1` e `text=Skydive funcionou`.

### Simulação pelo painel

Tarefa: mesma ideia, “Clique no botão laranja ‘Clique aqui’ e depois digite ‘Skydive funcionou’ no campo de texto.”

- Estado final: `done`, 1 passo, 1 chamada ao modelo, 4 ações simuladas (clicar no botão, clicar no campo, `cmd+a`, digitar).
- Tempos registrados pelo servidor: **2,15 s** no total; **1,857 s** de modelo; **0,221 s** de captura; nenhuma ação real.
- A captura de 1280 × 831 apareceu na prévia do painel. O registro da janela de teste não ganhou nenhum evento novo.

### Tarefa ao vivo pelo painel

Tarefa: “Clique no campo de texto e digite ‘Servidor ao vivo’.”

- Estado final: `done`, 3 passos, 3 chamadas ao modelo, 7 ações executadas.
- O campo tinha o texto antigo `XY`. O modelo clicou no campo, digitou, viu que o texto antigo continuava, então clicou de novo, usou `cmd+a`, `delete` e digitou de novo.
- Tempos do servidor: **5,28 s** no total; **3,224 s** de modelo; **0,592 s** de captura; **0,269 s** de ações; **0,560 s** de espera entre passos.
- Resposta final: “O campo de texto já contém exatamente 'Servidor ao vivo', tarefa concluída.”
- Verificação independente: o registro da janela mostrou `selection location=0 length=18`, depois `text=` e `text=Servidor ao vivo`.

### Atalhos ao vivo na mesma janela

- `pressione cmd+a` → seleção de 3 caracteres registrada; `digite: XY` substituiu `abc` por `XY`; `pressione enter` registrou `submit=XY`.
- `digite: ação, coração! café` digitou os acentos corretamente (o registro mostrou `caf` e depois `café`).
- `role para baixo 2` e `role para cima 1` moveram a área de rolagem para `y=686` e depois `y=314`. A rolagem acontece onde o ponteiro está; se ele estiver fora da área rolável, o app em foco pode não rolar nada.

## Atualização: ajudante ligado, conexão reaproveitada e uma tentativa que não ficou

As medições das seções anteriores são da primeira versão. Depois delas, em 30/12/2026, o ajudante Swift passou a ficar ligado durante a tarefa (`bro-native serve`), o cliente HTTP passou a reaproveitar a conexão com o provedor e o agente ganhou tempos separados por passo. A pausa depois de cada lote continua fixa, mas agora acorda na hora quando a pessoa pede para parar. A máquina estava compartilhada com outros trabalhos durante estas medições, então os números variam.

### Atalhos e captura, antes e depois

Medido com `scripts/bench_local.py --live --runs 3`. O "antes" foi às 17h49 e o "depois" às 18h06, na mesma máquina e sessão. Cada lado tem 3 execuções do Terminal; a captura tem 10 rodadas depois de uma de aquecimento.

| Medição | Antes: um processo novo por chamada | Depois: ajudante ligado |
| --- | ---: | ---: |
| Captura de tela, mediana | 197,6 ms (180,1 a 286,3) | **75,0 ms (72,9 a 76,6)** |
| `role para baixo` ao vivo, só o núcleo, mediana | 169,4 ms | **122,7 ms** |
| Todas as rodadas do núcleo ao vivo | 169,4 · 173,9 · 164,9 ms | 122,7 · 129,2 · 121,7 ms |
| `role para baixo` ao vivo pelo Terminal, mediana | 266,2 ms (pior 272,8) | **211,4 ms (pior 223,8)** |
| `role para baixo` simulado pelo Terminal, mediana | 168,0 ms | 150,2 ms |
| Acertos nas 3 rodadas ao vivo | 3/3 | 3/3 |

O simulado quase não muda, como esperado: ele só faz uma chamada ao ajudante. A captura caiu cerca de 62% (de 197,6 ms para 75,0 ms). O ganho vem de não carregar ScreenCaptureKit e os frameworks do sistema a cada foto; o custo de criar um processo novo foi de cerca de 40 ms por chamada só para um comando mínimo. A rolagem de verdade foi conferida em `scripts/live_sandbox_test.sh`, pelo registro da janela de teste; o `bench_local.py` mede o tempo, não se a janela rolou.

Durante esta rodada apareceu um problema que só existia com o ajudante ligado: logo depois de `cmd+a`, o texto digitado não substituía a seleção. A causa era reaproveitar a mesma fonte de eventos sintéticos dentro do processo. O ajudante agora cria uma fonte nova por ação. Depois da correção, uma bateria direta de 36 sequências de clicar, selecionar tudo e digitar (12 com 35 ms, 12 com 60 ms e 12 com 90 ms entre ações) teve 36/36 textos corretos no campo, e o teste ao vivo completo passou.

### Mesma tarefa com o modelo real, 3 rodadas de cada lado

Tarefa, alternando os modos para a carga da máquina e a rede afetarem os dois lados:

> Clique no campo de texto, pressione cmd+a e digite exatamente: skydive N

Cada rodada foi conferida no registro da própria janela de teste, não na resposta do modelo. Os dois lados usam o mesmo modelo `qwen/qwen4-35b-a3b`, a mesma pausa de 280 ms depois de cada lote e o mesmo número de passos (3) e chamadas ao modelo (3) em todas as rodadas. Rode com `scripts/bench_live_ab.py`.

| Rodada | Antes (processo e conexão novos) | Depois (ajudante e conexão reaproveitados) |
| --- | ---: | ---: |
| 1 | 5,13 s · acertou | 5,45 s · acertou |
| 2 | 5,61 s · acertou | 4,17 s · acertou |
| 3 | 6,97 s · acertou | 4,76 s · acertou |
| **Mediana** | 5,62 s | **4,76 s** |
| **Pior rodada** | 6,97 s | **5,45 s** |
| **Melhor rodada** | 5,13 s | 4,17 s |
| **Acertos** | 3/3 | 3/3 |

A mediana caiu 0,85 s (cerca de 15%) e a pior rodada caiu 1,52 s. Separando por etapa, as medianas foram: tela 0,66 s → 0,34 s, ações 0,29 s → 0,17 s, modelo 3,39 s → 3,19 s (variação de rede, não do código) e pausa 0,57 s nos dois. O total do modelo domina a diferença entre rodadas, então três rodadas de cada lado são uma indicação, não uma prova de velocidade. Numa série anterior, uma rodada do modo novo não recebeu o texto no campo e o modelo disse “concluído” (2/3); repetimos a série do zero e ela deu 3/3 dos dois lados, como na tabela. Isso mostra que a conferência precisa ser pela janela, não pelo que o modelo diz.

### O que foi tentado e não ficou

- **Espera que observa a tela até parar:** foi implementada e comparada ao vivo, mas a foto reaproveitada podia chegar antes de a digitação aparecer; o modelo repetia a ação e fazia mais chamadas. A comparação mostrou o modo novo mais lento na primeira tentativa (mediana de 6,73 s contra 4,30 s), e depois o ajudante persistente ainda tinha o problema de digitação após `cmd+a` descrito acima. Voltamos à pausa fixa antes de isolar a espera. Ainda não há uma medição limpa só dela; antes de tentar de novo é preciso confirmar que a ação terminou de aparecer na tela, não só que dois quadros ficaram iguais.
- **Conexão reaproveitada, medida isolada:** numa sonda de texto curto, 4 chamadas com conexão nova tiveram mediana de 541,8 ms; com conexão reaproveitada, 493,1 ms de mediana nas chamadas já aquecidas (uma delas levou 1.251 ms). É ruído demais para prometer um ganho fixo; por isso a tabela acima mede a tarefa inteira.
- **Caminho de compra no navegador com Playwright e um modelo só de texto:** não foi adotado nesta versão. O teste que originou a sugestão é de outra equipe e de outro agente (16,0 s de mediana na loja local, com INTELLECT-4); não temos aqui esse adaptador nem uma comparação nossa. O nosso caminho atual é a tela do Mac com o Qwen4.

## Leitura por Acessibilidade antes da foto (30/12, cerca das 18h21 às 18h23)

Depois do levantamento do agente X, o Bro passou a ler botões, links e campos pela árvore de Acessibilidade do Mac e, quando essa lista tem controles úteis, mandar **só texto** ao modelo, sem foto. Quando não tem, tira a foto e segue como antes. As medições abaixo usam a janela `Bro Test Lab` (um app AppKit com um campo de texto, um botão “Clique aqui”, um texto “Cliques: N” e uma área de rolagem), o mesmo modelo `qwen/qwen4-35b-a3b` com `reasoning=low`, a mesma pausa de 280 ms e o máximo de 6 passos. A carga da máquina e da rede não foi controlada.

### Quanto custa cada leitura

| Leitura | Tempo observado |
| --- | ---: |
| Árvore de Acessibilidade, app recém-aberto (3 leituras em processos novos) | 55,4 · 57,1 · 57,3 ms |
| Árvore de Acessibilidade, já aquecida no mesmo ajudante | 4,5 · 5,8 · 8,3 ms |
| Foto de tela pelo ajudante já ligado (medição das 18h06) | mediana 75,0 ms (72,9 a 76,6 ms) |
| `ax_press` no botão “Clique aqui” | 102,6 ms na primeira vez; o registro da janela mostrou `click 1` |
| `ax_focus` no campo de texto | 11,4 ms; sem clique de reserva |

Dentro de uma tarefa real, cada rodada nova abre um ajudante, então a primeira leitura paga os cerca de 40 a 55 ms de abrir a comunicação com o app; as seguintes ficam perto de 3 a 10 ms. Somando as leituras de uma tarefa de dois passos, `timings.ax_ms` ficou entre 33 e 120 ms nas rodadas abaixo.

### Tarefa com botão e campo: 3 rodadas de cada lado

Tarefa: “Clique no botão ‘Clique aqui’, depois clique no campo de texto, pressione cmd+a e digite exatamente: skydive ax N”. Cada rodada foi conferida no registro da própria janela de teste: exatamente um clique no botão e o texto final igual ao pedido. Rode com `scripts/bench_live_ax.py`.

| Rodada | Foto (como antes) | Elementos (Acessibilidade) |
| --- | ---: | ---: |
| 1 | 12,27 s · 6 passos · 6 chamadas · acertou | 2,98 s · 2 passos · 2 chamadas · acertou |
| 2 | 4,17 s · 2 passos · 2 chamadas · **falhou** (0 cliques) | 2,46 s · 2 passos · 2 chamadas · acertou |
| 3 | 4,15 s · 2 passos · 2 chamadas · **falhou** (0 cliques) | 3,36 s · 2 passos · 2 chamadas · acertou |
| **Mediana** | 4,17 s | **2,98 s** |
| **Pior rodada** | 12,27 s | **3,36 s** |
| **Acertos** | 1/3 | **3/3** |

Nessa série, todas as rodadas de elementos foram resolvidas em 2 passos e 2 chamadas, sem nenhuma foto: `capture_ms = 0`. As falhas do modo foto foram de posição: o texto entrou certo, mas o clique no botão caiu alguns pontos acima ou abaixo; numa rodada o modelo passou por posições erradas até acertar. O medidor só aceita o clique registrado pela janela, não o “concluído” do modelo.

### Tarefa só de campo: 3 rodadas de cada lado

Tarefa: “Clique no campo de texto, pressione cmd+a e digite exatamente: skydive ax N”. É a mesma tarefa da comparação anterior, agora usada para comparar os dois modos de observação quando a foto dá conta.

| Rodada | Foto (como antes) | Elementos (Acessibilidade) |
| --- | ---: | ---: |
| 1 | 3,60 s · acertou | 1,92 s · acertou |
| 2 | 3,55 s · acertou | 1,83 s · acertou |
| 3 | 3,74 s · acertou | 2,89 s · acertou |
| **Mediana** | 3,60 s | **1,92 s** |
| **Pior rodada** | 3,74 s | **2,89 s** |
| **Acertos** | 3/3 | **3/3** |

Os dois lados fizeram 2 passos e 2 chamadas em todas as rodadas. Separando por etapa, com os acertos das duas séries:

| Etapa (mediana por chamada ou por leitura) | Foto | Elementos |
| --- | ---: | ---: |
| Modelo, no total da tarefa de campo | 2,79 s | **1,32 s** |
| Foto de tela, total da tarefa de campo | 0,23 s | não usada |
| Acessibilidade, total da tarefa de campo | não usada | 0,04 s |
| Ações, total da tarefa de campo | 0,10 s | 0,08 s |
| Pausa, total da tarefa de campo | 0,29 s | 0,28 s |

A diferença veio principalmente do modelo: texto puro gera menos tokens de entrada e a resposta chega antes. Não registramos a contagem exata de tokens nem o custo em dólar nesta comparação.

### O que ficou de fora e o que isso não prova

- **Séries antes do ajuste no prompt.** Foram três séries de 3 rodadas cada na tarefa com botão e campo. Somando as 9 rodadas de cada lado, elementos acertou 8/9 (mediana 3,06 s, pior 4,72 s) e foto acertou 3/9 (mediana 4,17 s, pior 12,27 s). A diferença entre as séries é que, depois da segunda, o prompt ganhou uma regra explícita para não repetir um lote que já funcionou: numa rodada de elementos o modelo tinha pressionado o botão duas vezes. Como o texto do prompt mudou no meio, o número agregado serve de indicação, não de medição controlada; a tabela de 3 rodadas acima é a da versão final do prompt.
- **Só a janela de teste.** Não medimos Acessibilidade em Safari, Chrome, Electron ou apps nativos de terceiros. Uns expõem uma árvore rica; outros, nenhuma. Se a lista vier vazia ou sem controles úteis, o Bro tira a foto e segue como antes; isso não foi testado ao vivo aqui além do caso de teste unitário.
- **Não é DOM de navegador.** A página em texto via DOM/Playwright, que o X Content sugeriu para compras, continua fora desta versão. O caminho novo lê a Acessibilidade do sistema, que em navegadores depende do próprio navegador expor a página.
- **Rótulo é dado, não instrução.** A lista de elementos entra no prompt como dados da tela. Um rótulo malicioso poderia tentar desviar o modelo; o prompt manda ignorar texto da tela que tente mudar as regras, e a trava de confirmação olha o rótulo do botão antes de pressionar.

## Provedores diretos e comparação de modelos (31/12)

Em 31/12 o Bro passou a falar também com a **OpenAI** e a **Anthropic (Claude)** direto, além do OpenRouter. As chamadas abaixo usaram as contas e as chaves reais do dono do projeto, guardadas fora do repositório; nenhuma chave aparece em log ou documento. O objetivo foi escolher os padrões de cada provedor sem confiar só no nome do modelo.

### Antes de medir: cada API tem suas regras

Três chamadas curtas de teste mostraram que o formato do OpenRouter não é aceito igual nas outras APIs:

- **OpenAI direto** recusa `reasoning` (“Unknown parameter”) e `max_tokens` (pede `max_completion_tokens`); o adaptador também deixou de mandar `temperature`, que não é necessária. Ele envia `model`, `messages`, `max_completion_tokens` e `response_format` JSON, sem os campos exclusivos do OpenRouter.
- **Anthropic** recusa `temperature` nos modelos atuais (“deprecated for this model”). O adaptador manda `system`, `messages`, `max_tokens` próprio e imagens em bloco `image` com JPEG em base64; para o texto da Acessibilidade vai uma única mensagem de texto.
- **OpenRouter** continua com o pedido original (`qwen/qwen4-35b-a3b`, `reasoning=low`, `provider.sort=throughput`).

Os adaptadores foram cobertos por testes automáticos antes de qualquer chamada real. O modo foto usa o mesmo payload de visão; o modo elementos não manda imagem.

### Tarefa de campo só com texto da Acessibilidade: 3 rodadas por modelo

Tarefa: “Clique no campo de texto, pressione cmd+a e digite exatamente: skydive ax N”. Mesma janela `Bro Test Lab`, mesma pausa de 280 ms, `BRO_AX=auto`; todas as rodadas abaixo foram conferidas pelo registro da janela. A coluna “rodadas” mostra só as rodadas válidas: as interrompidas pelo movimento do mouse ficaram de fora e estão explicadas mais abaixo.

| Provedor | Modelo | Mediana | Pior | Chamadas por rodada | Acertos | Rodadas válidas |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| OpenRouter | `qwen/qwen4-35b-a3b` | **1,82 s** | **2,20 s** | 2 | 3/3 | 3 |
| Anthropic | `claude-sonnet-5-5` | 2,58 s | 2,67 s | 2 | 3/3 | 3 |
| OpenAI | `gpt-5.4-mini` | 2,91 s | 3,38 s | 2 em duas; 3 em uma | 3/3 | 3 |
| OpenAI | `gpt-5.4-nano` | 3,25 s | 3,31 s | 2 | 3/3 | 3 |
| Anthropic | `claude-haiku-5-5` | 3,33 s | 3,52 s | 2 | 3/3 | 3 |
| Anthropic | `claude-fable-5-2` | 3,34 s | 3,96 s | 2 | 3/3 | 3 |
| Anthropic | `claude-sonnet-5-6` | 3,53 s | 3,65 s | 2 | 3/3 | 3 |
| OpenAI | `gpt-6.3-astra` | 4,78 s | 4,81 s | 2 | 3/3 | 3 |
| OpenAI | `gpt-6.1-terra` | 4,31 s | — | 2 | 1/1 | 1 (duas interrompidas) |
| OpenAI | `gpt-6.2-astra` | — | 7,87 s | 1 nas falhas | **1/3** | 3 |

Sobre os casos fora do padrão:

- **`gpt-5.4-mini`** completou as três rodadas, mas numa delas o agente precisou de uma terceira chamada para corrigir um plano rejeitado antes de concluir. A mediana boa veio junto com esse custo extra ocasional.
- **`gpt-6.2-astra`** falhou em duas rodadas porque devolveu `needs_confirmation` sozinho para uma tarefa inofensiva (“digite exatamente…”), sem executar ação. Tecnicamente é o modelo pedindo confirmação humana; por isso não foi escolhido como padrão.
- **`gpt-6.1-terra`** acertou a primeira rodada em 4,31 s com 2 chamadas; nas outras duas o mouse físico se moveu durante o teste e o Bro pausou por segurança, então elas não contam como acerto nem como erro do modelo.
- **`claude-opus-5-6`** e modelos de imagem/raciocínio não entraram nesta tabela; só foram verificados os modelos acima.

### Botão e campo juntos, e o caminho da foto

Em outra série curta na mesma janela, a tarefa pedia clicar no botão “Clique aqui”, depois preencher o campo. Só houve uma rodada válida por modelo antes das interrupções pelo mouse:

| Provedor e modelo | Modo | Resultado válido | Observação |
| --- | --- | --- | --- |
| OpenRouter `qwen/qwen4-35b-a3b` | elementos | **2,86 s**, 2 passos, 2 chamadas, 1 clique e texto certo | Outras 2 rodadas foram interrompidas por movimento do mouse depois de o clique já ter sido registrado. |
| Anthropic `claude-sonnet-5-5` | elementos | **2,85 s**, 2 passos, 2 chamadas, 1 clique e texto certo | Outras 2 rodadas interrompidas pelo mouse já com clique e texto registrados. |
| OpenAI `gpt-5.4-mini` | elementos | não medido | A janela de teste perdeu a frente antes da rodada; o medidor abortou sem gastar chamada. |

Antes dessas séries, uma rodada de cada caminho por provedor serviu para confirmar que **texto e foto funcionam nos três adaptadores**:

| Provedor e modelo | Foto | Elementos |
| --- | --- | --- |
| OpenRouter `qwen/qwen4-35b-a3b` | **4,61 s**, 2 passos, acertou | **1,87 s**, 2 passos, acertou |
| OpenAI `gpt-6.1-terra` | **6,57 s**, 2 passos, acertou | **4,42 s**, 2 passos, acertou |
| Anthropic `claude-sonnet-5-6` | 2,79 s, clicou, selecionou e digitou certo; pausou por movimento do mouse antes de confirmar | **3,49 s**, 2 passos, acertou |

### Interrupções e uma correção no laboratório de teste

Durante a sessão de 31/12, o mouse físico foi movido por outras atividades na máquina e o Bro pausou com `paused_takeover` em várias rodadas. Elas foram excluídas das tabelas: em várias, o clique e o texto já tinham chegado certo à janela de teste. Isso mostra a pausa de segurança funcionando, mas atrapalha uma comparação longa se a máquina estiver sendo usada ao mesmo tempo.

Numa primeira série sem proteção de foco, a janela de teste perdeu a frente no meio do teste e o modelo seguiu as instruções na janela que estava ativa, digitando no campo de busca de outro app. O laboratório ganhou a variável `BRO_TEST_STAY_FRONT=1` (usada só nos testes) para continuar na frente, e o medidor confere pela Acessibilidade se a janela em foco é a `Bro Test Lab` antes de iniciar; se não for, aborta sem chamar o modelo nem tocar em nada. A série do OpenRouter no campo foi repetida depois disso e teve 2/2 rodadas válidas (1,89 s e 2,05 s), uma interrompida pelo mouse.

### Escolha dos padrões

- **OpenRouter continua o padrão geral** e `qwen/qwen4-35b-a3b` o modelo principal: foi o mais rápido nas duas séries de texto (mediana 1,82 s no campo e 2,86 s com botão e campo na única rodada limpa) e já estava validado em foto e texto.
- **Anthropic**: `claude-sonnet-5-5` como principal (2,58 s, 3/3) e `claude-sonnet-5-6` como reserva (3,53 s, 3/3). `claude-haiku-5-5` ficou perto em acerto e é mais leve, mas foi mais lento nesta medição (3,33 s).
- **OpenAI**: `gpt-5.4-mini` como principal (2,91 s, 3/3, às vezes uma chamada extra) e `gpt-6.1-terra` como reserva (4,31 s na rodada limpa; mais forte em tarefas difíceis, sem substituir o modelo rápido no dia a dia). `gpt-6.2-astra` ficou de fora por pedir confirmação em tarefa inocente.
- Nenhum nome de modelo é obrigatório: `--model` ou `BRO_MODEL` trocam o principal, e a reserva vai junto ou pode ser desligada com `BRO_FALLBACK_MODEL=""`.

Essas medições têm 3 rodadas por modelo, uma janela de teste e uma máquina compartilhada; servem para escolher padrões razoáveis, não para coroar um modelo. A latência de rede variou bastante entre rodadas, e os tokens e o custo em dólar não foram anotados nesta comparação.

## Aplicativo nativo, voz e contexto (31/12)

Depois de o app de Mac existir, medimos a voz com o mesmo critério das outras tabelas: chamadas reais às contas do dono do projeto, sem gravar chaves. As frases de teste foram geradas com a voz Luciana do Mac (`say`) em português, para cinco comandos diferentes, e converteram-se para PCM 16 bits, mono, 24 kHz.

### Qual modelo de transcrição usar

O endpoint `/v1/audio/transcriptions` aceitou `gpt-4o-mini-transcribe`, `gpt-4o-transcribe`, `gpt-transcribe` e `whisper-1`; `gpt-live-transcribe` só existe no endpoint de tempo real (`wss://api.openai.com/v1/realtime?intent=transcription`). Cada modelo recebeu as 5 frases em duas séries de 10 chamadas, conexão HTTPS reaproveitada. A mediana da segunda série:

| Modelo | Como devolve o texto | Mediana por chamada | Pior | Observação |
| --- | --- | ---: | ---: | --- |
| `gpt-4o-mini-transcribe` | lote | **0,54 s** | 1,08 s | Mais rápido no lote; erra nomes raros (“Skydive voz teste” virou “skdivvosteste”) |
| `gpt-transcribe` | lote | 0,64 s | 1,29 s | Também rápido; variou mais entre frases |
| `gpt-4o-transcribe` | lote | 0,67 s | 1,99 s | Melhor em algumas frases, mas com cauda longa |
| `whisper-1` | lote | 1,59 s | 2,31 s | Mais lento e ainda acrescentou “O” no meio de uma frase |
| `gpt-live-transcribe` | fluxo (WebSocket) | final 0,64 a 0,84 s após o commit | — | Parciais já chegam **1,15 a 1,25 s** depois de o áudio começar, enquanto a pessoa fala |

Escolhemos o **`gpt-live-transcribe`** para o app: além de o texto final chegar na mesma faixa do melhor modelo em lote, ele mostra o texto aparecendo durante a fala e precisa de um único commit no fim. Como esse modelo não aceita `turn_detection` (“Turn detection is not supported for this transcription model”), a detecção de fim de fala é local: o app mede o volume, guarda ~280 ms de pré-roll e encerra o turno após 420 ms de silêncio. Testamos também `gpt-4o-transcribe` no mesmo WebSocket com `server_vad`; o texto parcial só começava por volta de 1,3 s e o final chegava ~1,6 s depois, então ficou de fora.

Sobre a precisão: as quatro primeiras frases saíram certas; só a frase que continha o nome inventado “Skydive voz teste” foi escrita de formas diferentes pelos modelos, mesmo com a palavra “Skydive” numa lista de vocabulário no `prompt`. Isso é limitação do teste sintético e do nome fora do comum, não uma promessa de erro zero.

### Do microfone ao texto final, reutilizando a mesma sessão

O teste `--selftest-sim` injeta WAVs no mesmo caminho de escuta automática do app (VAD + `VoiceListener` + `RealtimeTranscriber`), sem microfone. Dois clipes seguidos na mesma sessão: “Role a página para baixo.” (1,8 s) e “Abra o Spotify e toque a minha playlist favorita.” (3,2 s).

| Medição | Resultado |
| --- | --- |
| Conexão da sessão de transcrição | **~1,0 s** para a primeira fala (aberta enquanto o app está ouvindo) |
| Final da 1ª fala depois do commit | **777 ms** (fim da fala detectado 420 ms após o silêncio) |
| Final da 2ª fala depois do commit | **773 ms**, sem nova conexão nem novo “session.updated” |
| Parciais observados | 5 parciais na 1ª frase, 8 na 2ª, começando ~1,2 s após o começo do áudio |

Antes dessas medições, a primeira versão do app abria uma conexão nova a cada fala e só voltava a ouvir depois da resposta falada; isso somava mais de um segundo por pedido. A versão final mantém a conexão aberta e pausa a captura enquanto pensa, age ou fala. A escuta também é pausada quando não há som para economizar bateria: o medidor de nível só atualiza a janela quando o volume passa de um piso (~0,02 em RMS).

### Atalho de voz para abrir o aplicativo

O pedido “Abre pra mim o chatGPT, o aplicativo.” foi enviado ao motor local em modo ao vivo, com a janela do motor já ligada. O resultado pelo `GET /api/tasks/{id}`:

- **status `done` em 780 ms**, `fast_path: true`, **nenhuma chamada ao modelo**;
- ação `Abrir o app ChatGPT`; o `open_target` esperou o app vir para a frente e o `lsappinfo front` confirmou `ChatGPT` como app ativo;
- no mesmo teste, `open_target("Calculator")` levou **0,66 s** até o Calculator estar na frente.

Antes do ajuste, essa frase caía no modelo: o plano abria o app, mas a observação seguinte ainda via a janela antiga (o app aberto demorava mais de 900 ms para ficar na frente) e o modelo pedia desculpas ou fazia uma pergunta extra. Agora o atalho resolve casos naturais (“abre pra mim …, o aplicativo”, “abre … no meu computador”) e o `open_target` só devolve o controle quando o app chega à frente (ou depois de 2,6 s).

### Contexto e memória

O app passou a mandar, junto de cada fala, um bloco de contexto com as últimas 8 mensagens (cada uma cortada em 340 caracteres) e um resumo das mais antigas limitado a 520 caracteres; o bloco todo fica em torno de 3.400 caracteres e o servidor recusa acima de 4.000. O motor coloca esse bloco antes da mensagem nova apenas no prompt do planejador; atalhos e a trava de risco olham só o texto novo. A memória fica na sessão atual e é apagada em “Nova conversa” ou ao fechar o app. Cobertura automática: `test_context_goes_only_to_the_planner_and_not_to_safety_or_fastpath`, `test_open_a_shortcut_with_context_never_adds_risk_from_old_turns` e o teste de API para `context` inválido ou longo demais.

### O que ainda não foi medido na voz

- **Latência percebida com fala real** de ponta a ponta (microfone físico → ação → resposta): os testes com o microfone confirmaram que o app ouve e transcreve a sua voz em tarefas reais, mas os números de latência acima são do caminho simulado com WAV.
- **Ruído ambiente alto, vozes distantes e sotaques**: o limiar do VAD foi ajustado para uma sala silenciosa. Ainda não há cancelamento de eco; por isso o app para de ouvir enquanto fala.
- **Palavra de ativação e memória persistente**: não existem nesta versão. O app só ouve com a janela aberta ou enquanto o atalho ⌥⌘Espaço estiver pressionado.

## Verificação probabilística do resultado (31/12)

Depois de perceber que o modelo abria o `ChatGPT.app` e ainda perguntava se o app estava instalado, o motor passou a pedir a um **modelo de decisão** a probabilidade de o pedido estar cumprido, olhando a observação do computador. A API de Decisões da OpenRouter (`POST https://openrouter.ai/api/v1/decisions`) recebe um estado em texto e perguntas `noul` (sim/não com probabilidade) e devolve números, não texto. Testamos o TypeSafe **Jev** (o “Jav”, J-E-V, que o dono citou), o **Gemini Decision 2** do Google e o Cloudflare Clef 2, todos selecionáveis por `BRO_VERIFIER_MODEL` e `BRO_VERIFIER_FALLBACK`.

### Modelos de decisão em 8 casos (texto)

Os mesmos 8 estados foram enviados aos modelos em 31/12, com três perguntas por chamada (pedido cumprido? precisa de informação sua? é pedido de ação no computador?). A máquina e as contas são as mesmas das outras tabelas; latência é ida e volta completa, sem reaproveitar conexão entre modelos. Custos vêm de `usage.cost` da própria resposta.

| Modelo | Mediana (8 chamadas) | Faixa | Custo por checagem | Probabilidade nos casos de sucesso | Nos casos de falha |
| --- | ---: | ---: | ---: | --- | --- |
| **TypeSafe Jev 1.16** (`typesafe/jev-1.16`) | **237 ms** | 206 a 441 ms | ~US$ 0,0000074 | 0,95 a 0,99 | 0,02 a 0,08 |
| TypeSafe Jev 1.14 | 238 ms | 213 a 387 ms | ~US$ 0,000015 | 0,90 a 0,98 | 0,03 a 0,08 |
| **Google Gemini Decision 2** (`google/gemini-decision-2`) | **304 ms** | 276 a 629 ms | ~US$ 0,000017 | 0,98 a 0,99 | 0,006 a 0,02 |
| Cloudflare Clef 2 (`cloudflare/clef-2`) | 276 ms | 157 a 496 ms | ~US$ 0,000071 | 0,97 a 0,99 | 0,008 a 0,03 |

Exemplos de como o Jev 1.16 separou os casos (probabilidade de “cumprido”):

| Situação descrita no estado | Probabilidade de cumprido | Probabilidade de precisar de informação sua |
| --- | ---: | ---: |
| Pedido “Abre pra mim o chatGPT, o aplicativo”, app ChatGPT em primeiro plano | 0,99 | 0,01 |
| Mesmo pedido e mesma ação relatada, mas Google Chrome na frente | 0,04 | 0,08 |
| App aberto e o modelo ia perguntar “O aplicativo ChatGPT está instalado no seu Mac?” | 0,99 | 0,02 |
| Pedido “abra o arquivo”, nenhuma ação, Finder sem arquivo escolhido (pergunta genuína) | 0,02 | 0,96 |
| Campo de busca com o valor pedido | 0,98 | 0,02 |
| Campo de busca vazio depois de tentar digitar | 0,02 | 0,03 |

Escolhemos **Jev 1.16 como principal** (mais rápido e barato, com boa separação) e **Gemini Decision 2 como reserva** (outro fornecedor, também calibrado e barato). O limite adotado é **0,80**: acima dele o motor aceita que o objetivo foi cumprido ou que a pergunta é necessária; no meio, continua agindo. Se os dois falharem ou recusarem, a tarefa segue sem verificação e sem `confidence`.

### Do anúncio à tela: o que os testes ao vivo mostraram

- **Texto ganha de foto para checar abertura de app.** Para “pode abrir a calculadora pra mim?” com a Calculadora em primeiro plano, o Jev deu **0,98** só com o texto “Aplicativo em primeiro plano: Calculator”, mas **0,75 a 0,85** quando a mesma checagem incluía uma foto da tela (a janela da Calculadora aparecia sobre o Chrome). Por isso a conferência de “só abrir app” usa o app em primeiro plano lido ao vivo e não gasta foto; a foto fica para passos sem controles úteis, onde o texto não basta.
- **Acessibilidade atrasada enganava o verificador.** O ajudante lia o app em primeiro plano pelo `NSWorkspace`, que continuou dizendo “Google Chrome” por mais de 560 ms depois de o ChatGPT já estar na frente pelo `lsappinfo`; com isso, o estado misturava “em primeiro plano: ChatGPT” com controles do Chrome e o Jev dava 0,05 a 0,09. O motor agora usa o `lsappinfo` como verdade e descarta a lista de controles quando os dois discordam. Antes do ajuste, uma tarefa de abrir app pelo modelo chegou a 12 passos e 36 s; depois, terminou em 1,7 s.
- **Jev 1.16 em produção local (OpenRouter, já aquecido):** “Abre pra mim o chatGPT, o aplicativo.” pelo app nativo terminou em **0,99 a 1,08 s** (primeira checagem fria: 2,5 s), **0 chamadas ao planejador**, ChatGPT na frente, **97 a 98% de confiança**, sem pergunta extra; texto final “Pronto, abri o ChatGPT (97% de confiança).”.
- **Caminho pelo modelo, fora do atalho:** “pode abrir a calculadora pra mim?” terminou em **1,66 s**, **1 chamada ao planejador**, Calculadora na frente, **98% de confiança**, texto “Pronto, abri o Calculator (98% de confiança).”. O planejador escreveu “Calculadora”; o `open_target` traduziu para o nome real do pacote (`Calculator`).
- **Pergunta de conversa:** “me explica em uma frase o que é fotossíntese” levou **1,19 s**, o verificador devolveu **0% de pedido de ação no computador** e a resposta normal foi mantida, sem confiança de execução.
- **Antes do ajuste, falhas viraram novas tentativas:** quando a observação não confirmava o objetivo, o motor não aceitava o “pronto” do planejador e devolvia a evidência; nos testes unitários, um “já está aberto no Chrome” sem ação foi recusado e o planejador tentou de novo. Uma resposta de conversa comum, sem ação, é aceita quando o verificador diz que não era pedido de ação.

### O que ainda não foi medido na verificação

- Calibração em dezenas de tarefas reais e variadas; os testes acima são oito estados escritos à mão e quatro tarefas ao vivo.
- Falsos positivos em telas parecidas (por exemplo, outro app com nome parecido aberto) e o comportamento quando o planejador e o verificador discordam várias vezes seguidas.
- Latência em rede lenta: cada checagem tem teto de 4 s e, se falhar, a tarefa continua sem esperar além disso.

## O que não foi medido

- Comparação com o Skydive da OpenAI, Freefall, Opensky ou DeskDive nas mesmas tarefas.
- Consumo de memória, uso de bateria, custo em dólar por tarefa e tempo de inicialização a frio.
- Confiabilidade em dezenas ou centenas de tarefas reais; os testes ao vivo com modelo foram poucos e em ambiente controlado.
- Desempenho em Windows e Linux no uso real: os dois passam nos 252 testes e o executável de cada sistema só é conferido por um teste de abertura e fechamento da janela no build automático; ainda não medimos tempos de captura, cliques ou tarefas reais nessas máquinas. Também faltam telas menores, múltiplos monitores e redes lentas.
- Acurácia de reconhecimento de fala; o microfone do painel não foi validado com áudio real nesta versão.
