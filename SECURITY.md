# Segurança

O Skydive Open Source controla o mouse e o teclado de um computador real. Ele foi feito para uso assistido e local. Leia isto antes de rodar no modo **Agir no computador**.

## Modelo de ameaça e proteções atuais

- **O modelo não executa comandos arbitrários.** Ele só pode devolver ações do contrato (clicar, mover, arrastar, rolar, digitar, teclar, esperar, abrir app ou URL http/https e, quando há lista de acessibilidade, pressionar ou focar um elemento por id). Tudo é validado antes de chegar ao ajudante nativo.
- **Sem terminal nem shell pelo modelo.** O agente não tem ferramenta de linha de comando, leitura de arquivos nem acesso a chaves.
- **Confirmação humana**: no modo ao vivo, tarefas com verbos de risco (enviar, publicar, comprar, pagar, transferir, apagar, instalar, senha, cartão etc.) param antes de qualquer ação. O modelo também pode pedir confirmação. `cmd+q` e `cmd+alt+escape` são tratados como atalhos de risco. Quando a ação é `ax_press`, o rótulo real do botão também é conferido: “Finalizar compra”, “Pagar agora”, “Enviar”, “Excluir”, “Publicar”, “Instalar” e afins pedem confirmação mesmo que a tarefa escrita não use palavra de risco. Botões sem rótulo não são oferecidos para pressão.
- **Uma confirmação por tarefa**: a aprovação vale para a tarefa inteira; não é uma aprovação por clique. Isso é uma decisão de usabilidade da versão 0.1 e um ponto a rever.
- **Sem senhas**: o prompt proíbe digitar senhas, chaves, cartões e códigos. Não há integração com Keychain, preenchimento automático de senha nem leitura do valor de campos de senha (o ajudante nunca lê `AXSecureTextField`). Ainda assim, o modelo pode clicar em um campo de senha por engano se a tarefa parecer inocente; por isso a supervisão humana importa.
- **Parada**: `stop` no painel/API, `Esc` na página do painel, `Ctrl+C` no Terminal, ou `SIGTERM` encerram o processo. Durante uma chamada de modelo, a parada acontece quando a chamada retorna, antes de qualquer ação.
- **Verificação não é autorização**: o verificador de resultado (TypeSafe Jev / Google Gemini Decision 2) mede a chance de o pedido ter sido cumprido; ele não decide se uma ação é segura nem substitui a trava de confirmação. Um número alto só encerra a tarefa e evita perguntas redundantes; um número baixo faz o agente tentar de novo ou dizer que não conseguiu. Se o verificador falhar, a tarefa segue o fluxo normal sem ele.
- **Takeover (opcional)**: no motor puro, `SKYDIVE_TAKEOVER=active` (padrão) pausa antes do próximo passo se o ponteiro está se movendo na checagem; `move` pausa com qualquer mexida; `off` desliga. O aplicativo de voz usa `off` para não interromper o pedido quando você mexe no mouse sem querer. A trava de confirmação continua valendo em qualquer modo. Não é uma interrupção instantânea: uma ação já em andamento pode terminar; use **Parar** ou o botão do microfone.
- **Privacidade**: a captura é feita sob demanda, fica em memória e é enviada só ao provedor configurado. No aplicativo nativo, o áudio do microfone vai em fluxo para a transcrição da OpenAI; o texto reconhecido e um resumo limitado da conversa (até ~3.400 caracteres) seguem para o provedor do modelo. O verificador de resultado envia à API de Decisões do OpenRouter o pedido, as ações executadas e a observação atual (app em primeiro plano, janela, elementos visíveis e, quando necessário, uma foto da tela) para receber probabilidades; esse texto e imagem podem conter dados da tela. O histórico fica só na memória do app e não é gravado em disco. O servidor escuta em `127.0.0.1` e não tem autenticação; qualquer processo local pode chamar a API enquanto ela estiver no ar. Feche o painel quando não estiver usando.
- **Chaves fora do repositório**: o app nativo lê as chaves de variáveis de ambiente ou de `~/.config/skydive/*_key` (arquivos com permissão `600`). Nenhuma chave é gravada no projeto, em capturas ou em logs. O motor local é iniciado pelo app com essas variáveis só no processo filho.
- **URLs**: só `http` e `https` são aceitos em `open`; `file:`, `javascript:` e outros esquemas são rejeitados.

## Limitações conhecidas

- O verificador de resultado é probabilístico e pode errar: 80% de confiança é o limite padrão, não uma garantia. Ele também depende do OpenRouter e de créditos; se não houver chave ou o serviço falhar, o agente fica sem a checagem probabilística.
- A detecção de risco por palavra pode dar falso positivo (“envie” num contexto inofensivo) ou falso negativo (uma tarefa que apaga algo sem usar verbo de risco).
- A checagem pelo rótulo só existe no caminho de Acessibilidade (`ax_press`) e depende de o nome do botão dizer o que ele faz. Ícones, botões sem nome, nomes ambíguos (“OK”, “Continuar”, “Sim”) e o caminho por foto continuam sem essa camada; a lista de palavras também não entende contexto nem sequências de passos.
- O julgamento do modelo não é uma barreira de segurança formal. Ele pode clicar no lugar errado ou ser convencido por texto na tela (prompt injection). Não use para operações bancárias, de saúde, jurídicas ou outras de alto impacto sem revisão humana.
- O modo `--yes` / `confirmed: true` pula a confirmação inicial. Use só quando uma pessoa já autorizou aquela ação específica.
- Não há assinatura de código com certificado da Apple (o app é assinado localmente de forma ad-hoc), atualização automática nem auditoria independente nesta versão 0.1.0. Ao recompilar o app, o macOS pode pedir para confirmar de novo as permissões de microfone e de tela.
- O servidor local não usa HTTPS nem token; não exponha a porta para a rede. `SKYDIVE_HOST=0.0.0.0` não é recomendado.

## Relatando uma vulnerabilidade

Não abra uma issue pública com detalhes exploráveis. Envie um relato privado ao mantenedor do repositório com: descrição, passos para reproduzir, versão do macOS e impacto. Se o repositório ainda não tiver um canal privado configurado, use a opção de contato do perfil de quem publicou e evite publicar a prova de conceito até a correção.

## Em inglês, em uma frase

This is an assistive, local-first agent with action-schema validation, keyword-based risk gating on both the task and the pressed button's Accessibility label, human confirmation, and an optional mouse-movement takeover (the native voice app turns the movement pause off but keeps confirmation). In the native app, microphone audio is streamed to OpenAI for transcription and a bounded summary of recent turns goes to the configured model provider. Model judgment is not a hard security boundary; supervise live runs and do not expose the local HTTP server to a network. Result verification with decision models on OpenRouter is probabilistic, reads the current observation (and sometimes a screenshot) and never replaces the risk gate.
