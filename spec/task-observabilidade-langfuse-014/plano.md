# Spec: Observabilidade Langfuse por sessão

## Cabeçalho

- **Branch base:** feat/created-ci
- **Modo de execução:** non stop
- **Progresso:** 4/4 etapas

## Descrição breve da tarefa

Cada turno do Jarvis (voz ou `--text`) passa a gerar um trace no Langfuse, agrupado pela sessão já persistida no Postgres. O trace mostra o pedido da pessoa, a geração da Groq, o raciocínio (`reasoning_content`) e a decisão sobre tools (chamadas emitidas, ou a ausência delas). A stack do Langfuse sobe no `docker-compose.yml` existente, com banco próprio, sem reutilizar o Postgres da memória.

## Requisitos funcionais

- RF1: Langfuse self-hosted sobe pelo `docker-compose.yml` da raiz, junto com o Postgres do Jarvis. Serviços: `langfuse-web`, `langfuse-worker`, `langfuse-postgres`, `langfuse-clickhouse`, `langfuse-redis`, `langfuse-minio`. Imagens e variáveis internas copiadas do compose oficial do Langfuse na major 4 (`docker.langfuse.com/langfuse/langfuse:4` e `langfuse-worker:4`), conferidas na execução contra o arquivo oficial. Não usar Langfuse Cloud.
- RF2: O serviço `postgres` do Jarvis, o volume `jarvis-pgdata`, a porta `127.0.0.1:${POSTGRES_PORT:-5432}` e as variáveis `POSTGRES_*` permanecem como estão. O Postgres do Langfuse é outro serviço, outro volume e **não** publica porta no host. Redis, ClickHouse e MinIO também não publicam porta no host. Só a UI publica porta, em `127.0.0.1:3000`.
- RF3: `docker compose up -d --wait` só retorna quando `langfuse-web` responde pronto (`/api/public/ready`) e o Postgres do Jarvis continua healthy. Credencial ausente aborta o Compose com `${VAR:?mensagem}`, no mesmo estilo do Postgres do Jarvis. `TELEMETRY_ENABLED=false` nos contêineres do Langfuse.
- RF4: Headless init cria org, projeto, usuário e o par de chaves na subida do `langfuse-web`, sem cadastro manual na UI. `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY` (SDK) são o mesmo par de `LANGFUSE_INIT_PROJECT_PUBLIC_KEY` e `LANGFUSE_INIT_PROJECT_SECRET_KEY`. Valores `LANGFUSE_INIT_*` no Compose **sem aspas duplas**.
- RF5: Sem `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` ou sem o par INIT idêntico, `load_settings()` levanta `RuntimeError` antes do loop. `ENCRYPTION_KEY` ausente ou que não seja 64 caracteres hexadecimais também. Langfuse inacessível ou chave recusada na subida: `RuntimeError("Langfuse inacessível")`, sem imprimir a secret. O loop não começa.
- RF6: Cada chamada bem-sucedida de `generate_reply` envia **um** trace de nome `jarvis.turn`, com `session_id` igual ao UUID da sessão Postgres daquele turno. Voz e `--text` compartilham essa sessão, como já compartilham a memória. Sessão nova (expiração ou encerramento seguido de fala nova) gera `session_id` novo. Traces de sessões diferentes não se misturam.
- RF7: O trace de cada mensagem contém: a fala crua da pessoa como input do trace; a geração LangChain (mensagens enviadas e `AIMessage` devolvida, via `CallbackHandler`); um span filho `decisao` com `pensamento` (texto de `reasoning_content` ou `null`), `tools_oferecidas` (sempre lista vazia: o cérebro não oferece tools), `tool_calls` (lista `{name, args}` extraída de `AIMessage.tool_calls`, ou vazia) e `considerou_tools` (`true` só se `tool_calls` não for vazio). `considerou_tools` não é inferido lendo o texto do raciocínio. Output do trace é `Reply.spoken`.
- RF8: `flush()` ao fim de cada turno, para o lote sair do processo antes da próxima fala. A UI pode levar alguns segundos até o worker gravar no ClickHouse; isso não é falha do SDK.
- RF9: Se `invoke` falhar, o trace registra o erro, dá `flush` e a exceção segue para o chamador. Voz e `--text` continuam com o tratamento que já têm (terminal, rosto Sleeping na voz, nada falado).
- RF10: Se o envio ao Langfuse falhar **depois** de a Groq ter respondido, o erro vai para o terminal e `generate_reply` ainda devolve o `Reply`. Observabilidade não engole a fala.
- RF11: O que é falado, o bloco `Raciocínio:` do `--text`, o Postgres (`messages` / `reasonings`) e o `GET /health` não mudam de contrato.

## Impacto nas funcionalidades mapeadas

| Funcionalidade | Doc | Regra vigente | Passa a valer |
| --- | --- | --- | --- |
| Cérebro LLM | `docs/cerebro-llm/regra-de-negocio.md` | `generate_reply` invoca a Groq e devolve `Reply`; subida exige Groq, Postgres e `instructions.md`; sem tools | O turno continua igual para a pessoa. Cada turno também emite o trace do RF6–RF10. A subida também exige Langfuse alcançável e chaves válidas. Tools continuam não oferecidas |
| Cérebro LLM | `docs/cerebro-llm/arquitetura.md` | Fluxo termina em `Reply`; sem cliente de observabilidade | Entra `src/agent/observability.py` no `init_brain` e no `generate_reply` |
| Memória conversacional | `docs/memoria-conversacional/arquitetura.md` | `docker-compose.yml` sobe o Postgres do Jarvis | O mesmo arquivo também declara a stack Langfuse, com Postgres, volume e credenciais próprios. O serviço `postgres` do Jarvis não é o banco do Langfuse. Regra de sessão, mensagem e janela não muda |
| Padrões do projeto | `docs/padroes-de-implementacao.md` | Compose é o Postgres de desenvolvimento; stack não cita Langfuse | Compose passa a subir também o Langfuse self-hosted. Stack ganha a linha de observabilidade. Dependência `langfuse` entra em `requirements.txt` |

Nova funcionalidade: **sim**, criar `docs/observabilidade/` e registrar no índice `docs/README.md`.
Não impactadas: `docs/api/`, `docs/chat-texto/`, `docs/ci/`, `docs/rosto-do-robo/`, `docs/spec/`, `docs/voz/`.

A regra de negócio de `docs/memoria-conversacional/regra-de-negocio.md` não muda (sessão, janela, `reasonings`). Só a arquitetura do Compose é atualizada, para o arquivo não descrever o Compose como se fosse só o Postgres do Jarvis.

## Implementação técnica

### Etapa 1 — Compose e contrato de ambiente [Concluído]

Estender `docker-compose.yml`. Não criar um segundo arquivo de Compose.

Ajustes obrigatórios em relação ao compose oficial:

- Renomear o Postgres do Langfuse para `langfuse-postgres`. `DATABASE_URL` de `langfuse-web` e `langfuse-worker` aponta para esse host, banco `langfuse`, usuário e senha próprios (`LANGFUSE_POSTGRES_*`). Volume `langfuse-pgdata`. Sem `ports` nesse serviço.
- Serviços de apoio: `langfuse-clickhouse`, `langfuse-redis`, `langfuse-minio`, com volumes nomeados próprios. Sem publicação de porta no host.
- `langfuse-web`: `127.0.0.1:3000:3000`, `NEXTAUTH_URL=http://localhost:3000`, healthcheck em `http://localhost:3000/api/public/ready`. Headless init com as `LANGFUSE_INIT_*` listadas nos contratos da arquitetura desta task.
- `langfuse-worker`: sem porta no host. Mesmas dependências de backing que o compose oficial (postgres do Langfuse, clickhouse, redis, minio), com `condition: service_healthy`.
- Segredos via `${VAR:?mensagem}`: `NEXTAUTH_SECRET`, `SALT`, `ENCRYPTION_KEY`, `LANGFUSE_POSTGRES_PASSWORD`, `CLICKHOUSE_PASSWORD`, `REDIS_AUTH`, `MINIO_ROOT_PASSWORD`, `LANGFUSE_INIT_USER_PASSWORD`, `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY`.
- Não interpolar o `DATABASE_URL` do Jarvis dentro dos serviços Langfuse.

`.env.example` documenta todas as chaves novas com valores de desenvolvimento (o mesmo espírito de `POSTGRES_PASSWORD=jarvis`). `ENCRYPTION_KEY` de exemplo tem 64 hex. O par `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` repete o par INIT. Comentário de que a UI fica em `http://127.0.0.1:3000`. Se a imagem pinada recusar o formato curto das chaves de exemplo, alongar até o headless init aceitar e registrar o formato que funcionou na `arquitetura.md` desta pasta.

`src/agent/settings.py`: `load_settings()` exige as chaves do RF5. `ENCRYPTION_KEY` inválida cita a variável e o valor recebido, no estilo de `POSTGRES_PORT`. Public key do SDK diferente da INIT (ou secret diferente) levanta `RuntimeError` citando as duas variáveis. `LANGFUSE_BASE_URL` default não existe: ausente é erro. Os campos novos entram em `Settings` sem default que esconda ausência.

Testes que chamam `load_settings()` com `clear=True` (`tests/test_settings.py`) e construtores `Settings(...)` (`tests/test_brain.py`, helper de `tests/test_memory.py`) passam a incluir as chaves Langfuse válidas, para a suíte existente continuar verde. Ainda não há teste de comportamento de trace nesta etapa.

Se o contêiner do ClickHouse não sobe no Docker Desktop por causa da diretiva `user:` do compose oficial, remover só essa diretiva, manter o resto, e anotar o desvio na `arquitetura.md` desta pasta.

### Etapa 2 — Trace por turno [Concluído]

Novo módulo `src/agent/observability.py`:

- `init_observability()` configura o cliente singleton pelas variáveis de ambiente que o SDK v3 lê (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`).
- `ping_langfuse()` na subida: GET `{LANGFUSE_BASE_URL}/api/public/ready` com timeout de 5 segundos; em seguida GET autenticado com Basic (public key como usuário, secret como senha) no path que a imagem pinada documenta para validar o projeto — o path vigente é `/api/public/projects`. Falha de rede, timeout, HTTP não-2xx ou corpo que não autentica vira `RuntimeError("Langfuse inacessível")`. A secret não entra na mensagem.
- Context manager usado por `generate_reply`: abre um span `jarvis.turn`, propaga `session_id` com `propagate_attributes`, entrega um `CallbackHandler` de `langfuse.langchain` para o `invoke`, grava o span `decisao` (RF7) e chama `flush()` na saída. `fail(exc)` marca o trace com o erro antes de relançar.

`src/agent/brain.py`:

- `init_brain()` chama `init_observability()` e `ping_langfuse()` depois de `assert_schema_up_to_date()` e antes de montar o `ChatGroq`.
- `generate_reply` não muda a ordem memória → invoke → `Reply`. O `invoke` passa `config={"callbacks": [handler]}` do turno. Extração de `spoken` e `reasoning` permanece. `tool_calls` lidos de `AIMessage.tool_calls` (lista vazia se o atributo não existir ou estiver vazio). Args não serializáveis viram `str`.
- Exceção do `invoke`: `fail` + re-raise. Exceção do `flush` ou da gravação do span, com `Reply` já calculado: imprimir o erro no terminal e devolver o `Reply`.

`requirements.txt` ganha `langfuse` (SDK que expõe `langfuse.langchain.CallbackHandler`, `get_client` e `propagate_attributes`; piso `langfuse>=3`). Sem pacote OpenTelemetry declarado à parte.

Não criar tools, não chamar `bind_tools`, não alterar `instructions.md`.

### Etapa 3 — Testes [Concluído]

Sem rede e sem Docker. Cliente Langfuse e HTTP de `ping_langfuse` mockados.

Estender `tests/test_settings.py`:

- chave Langfuse ausente → `RuntimeError` citando o nome da variável;
- `ENCRYPTION_KEY` que não tem 64 hex → `RuntimeError`;
- public ou secret do SDK diferente do par INIT → `RuntimeError`.

Novo `tests/test_observability.py` (ou casos em `tests/test_brain.py` se o mock ficar mais simples no mesmo arquivo — um arquivo novo é preferível):

- turno com raciocínio grava `session_id` igual ao UUID devolvido por `resolve_session`, `pensamento` igual ao texto, `tool_calls` vazio, `considerou_tools` false, `tools_oferecidas` vazio, output falado igual a `Reply.spoken`, e chama `flush`;
- dois `resolve_session` com UUIDs diferentes produzem dois `session_id` diferentes;
- `AIMessage.tool_calls` com um item grava esse `{name, args}` e `considerou_tools` true;
- `invoke` que levanta: o trace recebe o erro, `flush` roda, a exceção sai de `generate_reply`;
- `flush` que levanta, com invoke bem-sucedido: `generate_reply` devolve o `Reply` mesmo assim.

O `CallbackHandler` entra no `invoke` via `config["callbacks"]`. Assert nisso, não só no span manual.

### Etapa 4 — documentação [Concluído]

- `docs/observabilidade/regra-de-negocio.md`: criar com o comportamento dos RF1–RF11 (sessão, trace, decisão de tools, fail-closed na subida, fala preservada se o envio falhar).
- `docs/observabilidade/arquitetura.md`: criar com componentes, fluxo, contratos (env e o formato do span `decisao`) e a decisão de stack separada do Postgres do Jarvis.
- `docs/README.md`: uma linha no índice para Observabilidade, código `src/agent/observability.py`.
- `docs/cerebro-llm/regra-de-negocio.md`: no comportamento e nas exceções, a subida também exige Langfuse; cada turno emite trace; tools continuam fora do prompt. Não reescrever o resto.
- `docs/cerebro-llm/arquitetura.md`: linha do módulo de observabilidade na tabela de componentes; o fluxo de `generate_reply` ganha o trace e o `ping_langfuse` no `init_brain`; contratos das env novas que o cérebro passa a exigir.
- `docs/memoria-conversacional/arquitetura.md`: no trecho do Compose, a stack Langfuse mora no mesmo arquivo com banco e volume próprios; o serviço `postgres` segue exclusivo da memória.
- `docs/padroes-de-implementacao.md`: tabela da stack ganha observabilidade (Langfuse self-hosted, SDK + Compose); a convenção do Compose deixa de dizer que o arquivo só sobe o Postgres; decisão nova de self-host em vez de Cloud; `langfuse` como dependência permitida.
- `README.md`: na estrutura, `src/agent/observability.py`; em Como rodar, a UI `http://127.0.0.1:3000` depois do `docker compose up -d --wait` e as variáveis novas; "O que já funciona", tabela de Progresso, Decisões e Próximo passo.
- `docs/progresso.md`: seção datada com o que entrou; atualizar Estado atual e Próximo passo. Não apagar histórico.

## Casos de teste (Gherkin)

Feature: Observabilidade Langfuse por sessão

  Scenario: Cada fala vira um trace na sessão ativa
    Given uma sessão Postgres ativa
    And a Groq devolve fala e raciocínio, sem tool call
    When a pessoa envia uma mensagem por voz ou por texto
    Then o Langfuse recebe um trace jarvis.turn com o session_id dessa sessão
    And o span decisao mostra o pensamento, tool_calls vazio e considerou_tools false
    And o output do trace é o texto falado

  Scenario: Sessões diferentes não misturam traces
    Given duas sessões Postgres com UUIDs distintos
    When cada uma recebe uma mensagem
    Then os traces usam session_id diferentes

  Scenario: Tool call emitida pela modelo fica na decisão
    Given o cérebro não oferece tools
    And a AIMessage traz uma tool call
    When generate_reply conclui o turno
    Then o span decisao lista essa chamada e considerou_tools true
    And tools_oferecidas continua vazio

  Scenario: Langfuse obrigatório na subida
    Given a chave do Langfuse ausente, o par INIT divergente do SDK, ou o serviço fora do ar
    When o processo inicia
    Then a subida levanta RuntimeError e o loop não começa

  Scenario: Falha da Groq não muda o tratamento do turno
    Given o invoke da Groq falha
    When generate_reply roda
    Then o trace registra o erro
    And a exceção segue para o chamador, sem Reply falado

  Scenario: Falha de envio não apaga a resposta
    Given a Groq já devolveu a resposta
    And o flush do Langfuse falha
    When generate_reply termina
    Then o caller recebe o Reply
    And o erro do envio aparece no terminal

## Cobertura com testes unitários e integração

Necessária. A lógica ramifica em credencial, formato de `ENCRYPTION_KEY`, par de chaves, sessão, tool call presente ou ausente, erro da Groq e erro de flush. Tudo com mock, sem rede. Não há teste de integração contra o Compose: a suíte não sobe Docker.

## Fora de escopo / não coberto

- Langfuse Cloud, Kubernetes, alta disponibilidade, backup e rotação de log do daemon Docker.
- Oferecer tools, `bind_tools`, agente em loop, RAG ou mudança em `instructions.md`.
- Inferir "considerou tools" lendo o texto do raciocínio.
- Campo Langfuse no `GET /health`.
- Scores, evals, datasets, prompt management e mascaramento de PII no Langfuse.
- Empacotar o processo do Jarvis em contêiner.
- Subir o Compose pelo programa. Continua passo manual.
- Job de CI que sobe a stack do Langfuse.
- Sessão Langfuse diferente da sessão Postgres, ou sessão separada por canal (voz vs texto).

## Dúvidas impeditivas

Nenhuma.

## Documentação

- [x] README.md — estrutura com `src/agent/observability.py`; Como rodar com a UI em `http://127.0.0.1:3000` e as variáveis novas; "O que já funciona"; tabela de Progresso; Decisões; Próximo passo
- [x] docs/progresso.md — seção datada; Estado atual e Próximo passo
- [x] docs/observabilidade/regra-de-negocio.md — criar: trace por turno, sessão Postgres como `session_id`, decisão de tools, fail-closed na subida, fala preservada se o envio falhar
- [x] docs/observabilidade/arquitetura.md — criar: serviços no Compose, módulo `src/agent/observability.py`, contratos de env e do span `decisao`
- [x] docs/README.md — linha Observabilidade no índice, código `src/agent/observability.py`
- [x] docs/cerebro-llm/regra-de-negocio.md — atualizar: subida exige Langfuse; cada turno emite trace; tools continuam de fora
- [x] docs/cerebro-llm/arquitetura.md — atualizar: componente de observabilidade, fluxo do trace e do `ping_langfuse`
- [x] docs/memoria-conversacional/arquitetura.md — atualizar: Compose também hospeda Langfuse com banco e volume próprios; serviço `postgres` segue só da memória
- [x] docs/padroes-de-implementacao.md — atualizar: stack ganha Langfuse self-hosted; Compose deixa de ser só o Postgres; decisão de não usar Cloud
- [x] spec/task-observabilidade-langfuse-014/regra-de-negocio.md — gravado pela spec
- [x] spec/task-observabilidade-langfuse-014/arquitetura.md — gravado pela spec

Docs não impactadas (não tocar): docs/api/, docs/chat-texto/, docs/ci/, docs/rosto-do-robo/, docs/spec/, docs/voz/, docs/memoria-conversacional/regra-de-negocio.md
