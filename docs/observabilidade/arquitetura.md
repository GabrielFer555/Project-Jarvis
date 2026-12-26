# Arquitetura — Observabilidade Langfuse

## Contexto

Voz e `--text` passam pelo mesmo `generate_reply`. A memória continua dona da sessão; o Langfuse observa o turno sem alterar a resposta entregue à pessoa.

```text
microfone → STT → generate_reply → TTS
                      │
                      ├── Postgres Jarvis (sessão, messages, reasonings)
                      └── Langfuse (trace com o mesmo session_id)
```

## Componentes

| Componente | Módulo | Responsabilidade |
| --- | --- | --- |
| Stack self-hosted | `docker-compose.yml` | `langfuse-web`, `langfuse-worker`, Postgres próprio, ClickHouse, Redis e MinIO |
| Ambiente | `.env` / `.env.example` | Credenciais do SDK, headless init e segredos do Compose |
| Settings | `src/agent/settings.py` | Exigir chaves, conferir igualdade SDK/INIT e validar `ENCRYPTION_KEY` |
| Observabilidade | `src/agent/observability.py` | Cliente singleton, ping autenticado, trace por turno, callback LangChain, decisão e flush |
| Cérebro | `src/agent/brain.py` | Ping na subida; ligar o trace ao `invoke` e preservar o `Reply` em falha de envio |
| Memória | `src/memory/` | Fornecer UUID da sessão; não gravar traces |

## Fluxo

```text
docker compose up -d --wait
  ├── postgres (Jarvis) healthy
  └── langfuse-web /api/public/ready healthy → headless init

init_brain()
  ├── load_settings() + assert_schema_up_to_date()
  ├── init_observability() + ping_langfuse()
  └── ChatGroq(...)

generate_reply(texto, idioma)
  ├── resolve_session → append user → load_window
  ├── propagate_attributes(session_id=UUID)
  │     └── span jarvis.turn (input = fala crua)
  │           ├── invoke(..., callbacks=[CallbackHandler])
  │           ├── span decisao
  │           └── output = Reply.spoken
  ├── append assistant (spoken, reasoning)
  ├── flush()
  └── return Reply
```

O contexto de propagação é aberto antes do span raiz para que ele e os filhos recebam o mesmo `session_id`. Se `invoke` falhar, a exceção original é marcada no root e relançada mesmo quando a finalização do span também falha. Com `Reply` pronto, erro de observabilidade é impresso e não apaga a fala.

## Contratos

```python
def init_observability() -> None: ...
def ping_langfuse(settings: Settings | None = None) -> None: ...
def trace_turn(session_id: UUID, text: str) -> Iterator[TurnTrace]: ...
```

`ping_langfuse` faz GET com timeout de 5 segundos em `{LANGFUSE_BASE_URL}/api/public/ready` e GET autenticado com Basic em `/api/public/projects`; exige projeto no corpo `data`. Falha vira `RuntimeError("Langfuse inacessível")` sem a secret. `trace_turn` abre `jarvis.turn`, fornece `CallbackHandler` ao `invoke` via `config["callbacks"]` e faz `flush()` ao sair.

| Campo do output de `decisao` | Valor |
| --- | --- |
| `pensamento` | `reasoning_content` como `str` após `strip`, ou `null` |
| `tools_oferecidas` | Sempre `[]` |
| `tool_calls` | `[{"name": str, "args": ...}]` da `AIMessage.tool_calls`, ou `[]`; args não serializáveis viram `str` |
| `considerou_tools` | `true` somente se `tool_calls` não for vazio |
| `falado` | `Reply.spoken` |

| Variável | Papel |
| --- | --- |
| `LANGFUSE_BASE_URL` | Base do SDK e do ping; local: `http://127.0.0.1:3000` |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Par do SDK, igual ao par INIT do projeto |
| `LANGFUSE_INIT_ORG_ID`, `LANGFUSE_INIT_ORG_NAME` | Org criada no headless init |
| `LANGFUSE_INIT_PROJECT_ID`, `LANGFUSE_INIT_PROJECT_NAME` | Projeto criado no headless init |
| `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY` | Par de chaves criado no headless init |
| `LANGFUSE_INIT_USER_EMAIL`, `LANGFUSE_INIT_USER_NAME`, `LANGFUSE_INIT_USER_PASSWORD` | Usuário inicial da UI |
| `NEXTAUTH_SECRET`, `SALT`, `ENCRYPTION_KEY` | Segredos internos; `ENCRYPTION_KEY` exige 64 hex |
| `LANGFUSE_POSTGRES_USER`, `LANGFUSE_POSTGRES_PASSWORD`, `LANGFUSE_POSTGRES_DB` | Banco exclusivo do Langfuse |
| `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `REDIS_AUTH` | Credenciais dos serviços de apoio |
| `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` | Credenciais do armazenamento de eventos |

`NEXTAUTH_URL=http://localhost:3000`, `TELEMETRY_ENABLED=false` e `HOSTNAME=0.0.0.0` ficam nos contêineres. `HOSTNAME` permite que o healthcheck interno acesse `http://localhost:3000/api/public/ready`. Os valores `LANGFUSE_INIT_*` no Compose são interpolados sem aspas duplas.

## Dados

O Postgres `postgres` e o volume `jarvis-pgdata` continuam exclusivos da memória. O Langfuse usa `langfuse-postgres` com volume `langfuse-pgdata`, além de volumes próprios de ClickHouse, Redis e MinIO. Só a UI publica porta (`127.0.0.1:3000`); o Postgres Jarvis mantém a porta local já existente. Não há migração Alembic para os dados de observabilidade.

## Dependências

- Python 3.11, `langfuse>=3,<6` (SDK verificado na versão 5.3.0) e LangChain.
- Groq via `ChatGroq`; o callback observa a chamada existente.
- Docker Compose com imagens Langfuse v4, Postgres, ClickHouse, Redis e MinIO. A stack foi validada com Langfuse web 4.99.0.

## Decisões

| Decisão | Motivo |
| --- | --- |
| Langfuse self-hosted no Compose | A instância local sobe junto do banco de desenvolvimento |
| Postgres e volume próprios do Langfuse | O esquema de memória do Jarvis permanece sob suas migrações Alembic |
| `session_id` igual ao UUID da sessão Postgres | Voz e texto compartilham o mesmo agrupamento, e sessões distintas ficam separadas |
| Um root `jarvis.turn` por fala, com callback e span `decisao` | Expor geração, raciocínio e tool calls sem oferecer tools ao cérebro |
| `considerou_tools` derivado só de `tool_calls` | Não interpretar prosa do raciocínio como chamada de ferramenta |
| Langfuse obrigatório na subida; falha de envio tolerada após resposta | Garantir serviço configurado antes do loop e preservar a fala já produzida |
| UI ligada apenas a `127.0.0.1:3000` | Acesso local, como a API e o banco do Jarvis |
