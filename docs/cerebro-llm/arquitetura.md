# Arquitetura — Cérebro LLM

## Contexto

A peça entra no lugar da repetição:

```
microfone → STT → LLM (cérebro) → TTS → alto-falante
                      ↕
                  memória (Postgres)
                      ↓
                 locomoção / sensores (ainda fora)
```

A wake word e o VAD permanecem em `src/voice/`. Só o trecho "o que falar" muda: em vez de `speak(command)`, o loop chama `generate_reply` e depois `speak(reply.spoken)`. O modo `--text` é um segundo chamador do mesmo `generate_reply` (`src/agent/text_chat.py`); o retorno é `Reply`, não `str`.

## Componentes

| Componente | Módulo | Responsabilidade |
| --- | --- | --- |
| Variáveis de ambiente | `.env` / `.env.example` | Chave da Groq, modelo, `POSTGRES_*` e `SESSION_IDLE_MINUTES` |
| Settings | `src/agent/settings.py` | Carregar dotenv, validar obrigatórias e defaults |
| Instruções | `src/agent/instructions.md` | Identidade e guardrails, em português, fora do Python |
| Memória | `src/memory/` | Sessão ativa, gravação e janela do histórico |
| Cérebro | `src/agent/brain.py` | Ler instruções, montar a lista de mensagens, invocar `ChatGroq` com `include_reasoning`, devolver `Reply` e expor `ping_groq()` para o healthcheck |
| Observabilidade | `src/agent/observability.py` | Ping autenticado do Langfuse, trace `jarvis.turn`, callback LangChain, span `decisao` e `flush()` por turno |
| Loop de voz | `src/voice/listen.py` | Acordar → ouvir → pensar → falar → janela pós-TTS |
| Loop de texto | `src/agent/text_chat.py` | Segundo chamador: stdin → `generate_reply` → stdout |
| Testes | `tests/test_settings.py`, `tests/test_brain.py`, `tests/test_memory.py` | Env, prompt como lista e recorte da janela, com `ChatGroq` e memória mockados |

## Fluxo

```
.env (GROQ_API_KEY, GROQ_MODEL, POSTGRES_*)
        │
        ▼
init_brain()  →  instructions.md + assert_schema_up_to_date()
                + init_observability() + ping_langfuse() + ChatGroq
        │
wake word "Jarvis" + frase  (inicia); follow-up na janela sem wake word
        │
        ▼
generate_reply(texto, idioma)     # voz: listen.py; texto: text_chat
        │
        ├── resolve_session → append user (commit, sem reasoning) → load_window
        ├── trace jarvis.turn (session_id = UUID da sessão; input = fala crua)
        │     ├── invoke([SystemMessage(instruções), *janela], callbacks=[CallbackHandler])
        │     │     envelope <<< >>> em cada mensagem de user
        │     ├── spoken = AIMessage.content.strip()
        │     ├── reasoning = additional_kwargs["reasoning_content"]  # ou None
        │     ├── append assistant(spoken, reasoning=reasoning)
        │     ├── span decisao (pensamento, tools_oferecidas=[], tool_calls, considerou_tools, falado)
        │     ├── output = Reply.spoken
        │     └── flush()
        └── return Reply(spoken, reasoning)
        │
        ├── voz   → Piper speak(reply.spoken, language)
        │           └── ramo pós-TTS: janela em listen.py (sem wake word)
        └── texto → [se reasoning] bloco Raciocínio: ; depois Jarvis [lang]: spoken

GET /health → ping_groq()
                  └── GET /openai/v1/models com Bearer, User-Agent Jarvis/1.0, timeout 5s
                      (sem ChatGroq.invoke e sem conferir GROQ_MODEL)
```

## Contratos

```python
@dataclass(frozen=True)
class Reply:
    spoken: str
    reasoning: str | None = None

def load_settings() -> Settings    # Groq, Postgres e Langfuse; RuntimeError se faltar env
def init_brain() -> Settings       # lê instructions.md, verifica esquema e Langfuse, monta ChatGroq uma vez
                                   # ChatGroq(..., max_tokens=1024, model_kwargs={"include_reasoning": True})
def ping_groq() -> None             # conexão/auth via GET models; não invoca a LLM
def generate_reply(text: str, language: str = "") -> Reply
```

| Chave | Papel |
| --- | --- |
| `GROQ_API_KEY` | Chave da Groq ([console.groq.com/keys](https://console.groq.com/keys)) |
| `GROQ_MODEL` | Id do modelo, ex. `openai/gpt-oss-20b` |
| `LANGFUSE_BASE_URL` | URL base obrigatória do SDK e do ping de subida |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Chaves obrigatórias do SDK, iguais às chaves INIT do projeto |
| `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY` | Par criado no headless init; deve coincidir com o par do SDK |
| `ENCRYPTION_KEY` | Obrigatória, com 64 caracteres hexadecimais |

O prompt é uma lista de mensagens LangChain, sem `PromptTemplate`: `SystemMessage` com as instruções de `instructions.md` (com `{language_name}` resolvido para "português", "inglês" ou "o mesmo idioma da pessoa"), seguidas do histórico da sessão como `HumanMessage` / `AIMessage`. Cada fala de usuário — atual ou reidratada — entra entre `<<<` e `>>>`. `Reply.spoken` é `AIMessage.content` com `strip()`. `Reply.reasoning` vem de `additional_kwargs["reasoning_content"]` somente se for `str` não vazia após `strip()`; senão `None`. `include_reasoning` vai em `model_kwargs`; não se envia `reasoning_format`. O append da assistant usa `append_message(..., reasoning=reasoning)`.

## Dados

Postgres via `src/memory/`: tabelas `sessions`, `messages` e `reasonings`. O cérebro não monta SQL; chama `resolve_session`, `append_message` (a assistant leva `reasoning=`) e `load_window` (só `messages`). A inferência continua remota na Groq.

## Dependências

- Python 3.11
- LangChain (`langchain-core`, `langchain-groq`) — só invocação, sem tools
- Groq (modelo: valor de `GROQ_MODEL`; exemplo em `.env.example`: `openai/gpt-oss-20b`)
- stdlib `urllib.request` para o ping autenticado da Groq
- `src/memory/` — sessão, persistência e janela
- Postgres, via SQLAlchemy e Alembic
- `python-dotenv`
- `langfuse` (SDK, callback LangChain e trace por sessão)

## Decisões

| Decisão | Motivo |
| --- | --- |
| `ChatGroq` no lugar de `HuggingFaceEndpoint` | Inferência estável e rápida para conversa por voz |
| Instruções em markdown | Tom, limites e recusas mudam sem tocar Python |
| Prompt como lista de mensagens | SystemMessage (instruções) + histórico da sessão; envelope `<<<` `>>>` em cada fala de usuário |
| Falar só `AIMessage.content` (`Reply.spoken`) | Evita mandar raciocínio interno ou objeto LangChain para o TTS |
| `temperature=0.7`, `max_tokens=1024` | Orçamento extra cobre tokens de raciocínio; a fala continua limitada a duas frases por `instructions.md` |
| `include_reasoning` em `model_kwargs` | O modelo vigente devolve raciocínio separado; sem `reasoning_format` |
| `Reply` no lugar de `str` | Dois valores (falado e raciocínio) sem global nem segundo `generate_*` |
| `ping_groq()` separado de `generate_reply()` | O healthcheck mede conexão e autenticação sem gastar completion nem alterar o turno |
| Sem tools nem RAG | Pedido explícito: nenhum processamento extra no caminho da conversa |
