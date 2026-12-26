# Regra de negócio — Observabilidade Langfuse

## Objetivo

Cada turno de voz ou texto do Jarvis deixa um trace consultável no Langfuse, agrupado pelo UUID da sessão conversacional do Postgres. O trace mostra a fala da pessoa, a geração da Groq, o raciocínio recebido, a decisão sobre tools e a resposta falada.

## Comportamento

- A stack self-hosted sobe no `docker-compose.yml` da raiz junto com o Postgres do Jarvis. A UI fica em `http://127.0.0.1:3000`. O programa não sobe o Compose.
- Org, projeto, usuário e chaves são criados por headless init; a primeira execução não exige cadastro manual na UI. O Langfuse usa banco, volume e credenciais próprios.
- Na subida, são obrigatórios `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`, o par `LANGFUSE_INIT_PROJECT_*` idêntico ao par do SDK e `ENCRYPTION_KEY` com 64 caracteres hexadecimais. O processo também exige que o serviço esteja pronto e aceite as chaves antes de iniciar o loop.
- Cada chamada bem-sucedida de `generate_reply` emite um trace `jarvis.turn` com a fala crua como input e `Reply.spoken` como output. O `session_id` é o UUID da sessão Postgres. Voz e `--text` compartilham esse agrupamento; uma sessão nova recebe outro UUID.
- O callback LangChain registra as mensagens enviadas à Groq e a `AIMessage` recebida. O span filho `decisao` registra `pensamento` (`reasoning_content` ou `null`), `tools_oferecidas` (sempre `[]`), `tool_calls` (itens `{name, args}` da `AIMessage`, ou `[]`), `considerou_tools` (verdadeiro só com chamadas emitidas) e `falado` (`Reply.spoken`). O texto do raciocínio não é usado para inferir tool call.
- O cliente faz `flush()` no fim de cada turno. A UI pode demorar alguns segundos para mostrar o trace enquanto o worker grava no ClickHouse.
- Se a Groq falhar, o trace registra o erro, faz `flush()` e a exceção segue para o chamador. Voz e `--text` mantêm o tratamento atual, sem fala.
- Se a gravação, finalização ou envio do trace falhar depois de a Groq responder, o erro aparece no terminal e o `Reply` ainda é entregue. Se Groq e finalização falharem juntas, a exceção original da Groq segue para o chamador.
- O texto falado, o bloco `Raciocínio:` do `--text`, as tabelas `messages` e `reasonings` e o `GET /health` mantêm seus contratos.

## Entradas e saídas

| Entrada | Origem | Saída | Destino |
| --- | --- | --- | --- |
| UUID da sessão ativa | `resolve_session` | `session_id` | Trace Langfuse |
| Fala crua | STT ou stdin | Input de `jarvis.turn` | Langfuse |
| Lista de mensagens e `AIMessage` | `ChatGroq.invoke` | Geração aninhada | Callback LangChain / Langfuse |
| `reasoning_content` e `tool_calls` | `AIMessage` | Span `decisao` | Langfuse |
| `Reply.spoken` | Cérebro | Output de `jarvis.turn` | Langfuse |

## Exceções

- Env obrigatória ausente, par SDK/INIT divergente ou `ENCRYPTION_KEY` inválida: `RuntimeError` na subida, antes do loop.
- Ready ou projeto autenticado indisponível, ou chaves recusadas: `RuntimeError("Langfuse inacessível")`, sem expor a secret na mensagem.
- `invoke` falha: erro registrado no trace, `flush()` executado e exceção original propagada.
- Observabilidade falha depois da resposta da Groq: erro impresso no terminal, resposta preservada.

## Fora de escopo

- Langfuse Cloud, Kubernetes, backup, alta disponibilidade e rotação de logs do daemon Docker.
- Oferecer tools, `bind_tools`, RAG, agente em loop ou mudança em `instructions.md`.
- Adicionar Langfuse ao `GET /health`, scores, evals, datasets, prompt management ou mascaramento de PII.
- Subir o Compose pelo programa ou empacotar o Jarvis em contêiner.
