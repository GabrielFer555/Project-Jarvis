# Arquitetura — Observabilidade Langfuse

## Contexto

O trace entra ao lado da chamada que já existe. A pessoa não vê o Langfuse; a fala continua saindo pelo Piper ou pelo terminal.

```
microfone → STT → generate_reply → TTS
                      │
                      ├── Postgres (sessão, messages, reasonings)
                      └── Langfuse (trace da mesma sessão)
```

O modo `--text` usa o mesmo `generate_reply`. Não há instrumentação separada por canal.

## Componentes

| Componente | Módulo | Responsabilidade |
| --- | --- | --- |
| Stack Langfuse | `docker-compose.yml` | `langfuse-web`, `langfuse-worker`, `langfuse-postgres`, `langfuse-clickhouse`, `langfuse-redis`, `langfuse-minio` |
| Contrato de ambiente | `.env` / `.env.example` | Chaves do SDK, segredos do Compose e headless init |
| Settings | `src/agent/settings.py` | Exigir as chaves e o par INIT idêntico ao SDK; validar `ENCRYPTION_KEY` |
| Observabilidade | `src/agent/observability.py` | Cliente, `ping_langfuse`, span do turno, callback LangChain, `flush` |
| Cérebro | `src/agent/brain.py` | Chamar o ping na subida e abrir o trace dentro de `generate_reply` |
| Memória | `src/memory/` | Continua dona do UUID de sessão; não grava trace |

O serviço `postgres` e o volume `jarvis-pgdata` não entram nessa tabela. Eles seguem só na memória.

## Fluxo

```
docker compose up -d --wait
        │
        ├── postgres (Jarvis) healthy
        └── langfuse-web /api/public/ready
              └── headless init (org, projeto, usuário, chaves)

init_brain()
        │
        ├── assert_schema_up_to_date()
        ├── init_observability() + ping_langfuse()
        └── ChatGroq(...)

generate_reply(texto, idioma)
        │
        ├── resolve_session → append user → load_window
        ├── span jarvis.turn
        │     session_id = UUID da sessão
        │     input = fala crua
        │     invoke(..., config={"callbacks": [CallbackHandler]})
        │     span decisao
        │           pensamento, tools_oferecidas, tool_calls, considerou_tools, falado
        │     output = spoken
        │     flush()
        └── return Reply
```

Falha do `invoke`: o span marca o erro, `flush`, a exceção sobe. Falha do `flush` com `Reply` já montado: imprime no terminal e devolve o `Reply`.

## Contratos

```python
def init_observability() -> None
def ping_langfuse() -> None  # ready + GET autenticado do projeto; RuntimeError("Langfuse inacessível")

# Uso interno de generate_reply. O handler vai em config["callbacks"] do invoke.
# Na saída: span decisao e flush.
```

Span `decisao`, output:

| Campo | Valor |
| --- | --- |
| `pensamento` | `str` do `reasoning_content` depois de `strip`, ou `null` |
| `tools_oferecidas` | sempre `[]` |
| `tool_calls` | `[{"name": str, "args": ...}]` a partir de `AIMessage.tool_calls`, ou `[]` |
| `considerou_tools` | `true` só quando `tool_calls` não é vazio |
| `falado` | `Reply.spoken` |

`considerou_tools` não é lido do texto de `pensamento`.

| Chave | Papel |
| --- | --- |
| `LANGFUSE_BASE_URL` | Base do SDK. Desenvolvimento: `http://127.0.0.1:3000` |
| `LANGFUSE_PUBLIC_KEY` | Chave pública do SDK. Igual a `LANGFUSE_INIT_PROJECT_PUBLIC_KEY` |
| `LANGFUSE_SECRET_KEY` | Chave secreta do SDK. Igual a `LANGFUSE_INIT_PROJECT_SECRET_KEY` |
| `LANGFUSE_INIT_ORG_ID` | Id da org criada na subida |
| `LANGFUSE_INIT_ORG_NAME` | Nome da org |
| `LANGFUSE_INIT_PROJECT_ID` | Id do projeto |
| `LANGFUSE_INIT_PROJECT_NAME` | Nome do projeto |
| `LANGFUSE_INIT_PROJECT_PUBLIC_KEY` | Par criado pelo headless init |
| `LANGFUSE_INIT_PROJECT_SECRET_KEY` | Par criado pelo headless init |
| `LANGFUSE_INIT_USER_EMAIL` | Login inicial da UI |
| `LANGFUSE_INIT_USER_NAME` | Nome do usuário inicial |
| `LANGFUSE_INIT_USER_PASSWORD` | Senha do usuário inicial |
| `NEXTAUTH_URL` | `http://localhost:3000` |
| `NEXTAUTH_SECRET` | Segredo do auth da UI |
| `SALT` | Salt do Langfuse |
| `ENCRYPTION_KEY` | 64 caracteres hexadecimais (`openssl rand -hex 32`) |
| `LANGFUSE_POSTGRES_USER` | Usuário do Postgres do Langfuse |
| `LANGFUSE_POSTGRES_PASSWORD` | Senha desse Postgres |
| `LANGFUSE_POSTGRES_DB` | Banco `langfuse` |
| `CLICKHOUSE_USER` | Usuário do ClickHouse |
| `CLICKHOUSE_PASSWORD` | Senha do ClickHouse |
| `REDIS_AUTH` | Senha do Redis |
| `MINIO_ROOT_USER` | Usuário do MinIO |
| `MINIO_ROOT_PASSWORD` | Senha do MinIO |

`TELEMETRY_ENABLED=false` fica no Compose, não é chave do processo Python.

Checagem de subida: GET `{LANGFUSE_BASE_URL}/api/public/ready` (timeout 5s) e GET com Basic auth em `/api/public/projects`. Se a imagem pinada documentar outro path autenticado, usar esse path e atualizar esta seção.

Imagens: `docker.langfuse.com/langfuse/langfuse:4` e `docker.langfuse.com/langfuse/langfuse-worker:4`, mais as imagens de Postgres, ClickHouse, Redis e MinIO do compose oficial da mesma linha. O rock-it confere o arquivo oficial na execução e não inventa variável.

Portas no host: só `127.0.0.1:3000` para o `langfuse-web`, além da porta que o Postgres do Jarvis já publica. `LANGFUSE_INIT_*` no Compose sem aspas duplas.

Desvio identificado na validação real: o `langfuse-web` precisou de `HOSTNAME: 0.0.0.0` no ambiente. Sem essa variável, a imagem 4.99.0 escutava apenas no hostname do contêiner; o endpoint público respondia no host, mas o healthcheck interno em `http://localhost:3000/api/public/ready` recebia `ECONNREFUSED`. Com o bind corrigido, `docker compose up -d --wait` terminou com o web e o Postgres do Jarvis saudáveis.

## Dados

Traces, observações e a UI ficam na stack do Langfuse (Postgres próprio para o OLTP, ClickHouse para os traces, Redis para fila, MinIO para eventos). Nada disso entra nas tabelas `sessions`, `messages` ou `reasonings`. Não há migração Alembic nesta task.

Volumes nomeados novos: `langfuse-pgdata` e os volumes de ClickHouse, Redis e MinIO. `docker compose down` não apaga esses volumes; `down -v` apaga.

## Dependências

- Python 3.11
- `langfuse` >= 3 e < 6 (`get_client`, `propagate_attributes`, `langfuse.langchain.CallbackHandler`); execução validada com SDK 5.3.0 e servidor 4.99.0
- LangChain (`langchain-core`, `langchain-groq`) — o callback observa o `invoke` que já existe
- Groq (cérebro: `GROQ_MODEL`)
- Postgres do Jarvis, inalterado, para o UUID da sessão
- Docker Compose com a stack Langfuse descrita acima

## Decisões

| Decisão | Motivo |
| --- | --- |
| Self-host no Compose, não Langfuse Cloud | O pedido é hospedar o serviço no Compose quando houver serviço para hospedar |
| Postgres do Langfuse separado do `postgres` do Jarvis | O banco da memória tem esquema Alembic próprio; o Langfuse migra o dele sozinho |
| `session_id` = UUID da sessão Postgres | A separação por sessão já existe; a UI do Langfuse agrupa por esse id |
| Um trace `jarvis.turn` por fala | Cada mensagem e cada pedido ficam na linha do tempo da sessão |
| Span `decisao` além do callback | O callback cobre a geração. `reasoning_content` e a pergunta "houve tool call?" precisam de um campo explícito |
| `tools_oferecidas` sempre vazio | O cérebro não oferece tools. O trace mostra isso em vez de inventar um agente |
| `considerou_tools` só por `tool_calls` | Evita interpretar prosa do raciocínio como decisão |
| Fail-closed na subida | Sem Langfuse o processo não finge que o log existe |
| Falha de `flush` não descarta o `Reply` | A resposta da Groq já existe; observabilidade não silencia o robô |
| UI só em `127.0.0.1:3000` | Mesmo limite de rede local da API e do Postgres |
| `TELEMETRY_ENABLED=false` | A instância local não envia telemetria para o Langfuse |
