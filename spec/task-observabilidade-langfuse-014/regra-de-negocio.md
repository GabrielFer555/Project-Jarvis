# Regra de negócio — Observabilidade Langfuse

## Objetivo

Cada sessão de conversa com o Jarvis deixa um rastro consultável no Langfuse. O rastro de uma sessão não se mistura com o de outra. Em cada mensagem, dá para ver o que a pessoa pediu, o que a modelo pensou, se ela emitiu tool call e qual foi o texto falado.

## Comportamento

- A stack do Langfuse sobe no `docker-compose.yml` da raiz, no mesmo passo `docker compose up -d --wait` do Postgres do Jarvis. A UI fica em `http://127.0.0.1:3000`. O programa não sobe o Compose.
- Org, projeto, usuário e chaves de API nascem por headless init. Não há cadastro manual obrigatório antes do primeiro trace.
- O banco, o volume e as credenciais do Langfuse são outros. O Postgres da memória do robô não guarda trace.
- Sem as chaves do SDK, com par de chaves diferente do headless init, com `ENCRYPTION_KEY` inválida ou com o Langfuse fora do ar, o Jarvis não inicia o loop.
- A sessão do trace é a sessão Postgres já existente. Voz e chat texto que compartilham essa sessão compartilham o mesmo agrupamento no Langfuse. Sessão nova, `session_id` novo.
- Cada fala da pessoa produz um trace `jarvis.turn`: pedido, geração da Groq, pensamento (`reasoning_content` ou ausência) e decisão de tools.
- O cérebro não oferece tools. `tools_oferecidas` é sempre vazio. `considerou_tools` é verdadeiro só quando a `AIMessage` traz `tool_calls`. Texto de raciocínio que mencione tools não conta como tool call.
- Falha da Groq registra o erro no trace e segue o tratamento que voz e chat já têm: nada é falado.
- Falha ao enviar o trace, com a resposta da Groq já em mãos, não descarta a fala. O erro aparece no terminal.
- O que o Piper fala, o bloco `Raciocínio:` do terminal e as tabelas `messages` / `reasonings` continuam iguais. O `GET /health` não passa a reportar o Langfuse.

## Impacto nas regras existentes

| Doc afetada | Regra vigente | Passa a valer |
| --- | --- | --- |
| `docs/cerebro-llm/regra-de-negocio.md` | Subida exige Groq, Postgres e instruções. O turno devolve `Reply` sem emitir trace. Sem tools. | A subida também exige Langfuse. Cada turno emite um trace. O `Reply` e a ausência de tools no prompt continuam. |
| `docs/memoria-conversacional/arquitetura.md` | O Compose sobe o Postgres da memória. | O mesmo Compose sobe a stack Langfuse com banco próprio. Sessão, mensagem e janela não mudam. |
| `docs/padroes-de-implementacao.md` | Compose é o Postgres de desenvolvimento. Stack sem observabilidade. | O Compose inclui Langfuse self-hosted. A stack ganha essa camada. |

## Entradas e saídas

| Entrada | Origem | Saída | Destino |
| --- | --- | --- | --- |
| UUID da sessão ativa | `resolve_session` | `session_id` do trace | Langfuse |
| Fala da pessoa | STT ou stdin | Input do trace `jarvis.turn` | Langfuse |
| Mensagens do prompt e `AIMessage` | `ChatGroq.invoke` | Geração aninhada (callback LangChain) | Langfuse |
| `reasoning_content` | Groq | Campo `pensamento` do span `decisao` | Langfuse |
| `AIMessage.tool_calls` | Groq | `tool_calls` e `considerou_tools` | Langfuse |
| `Reply.spoken` | Cérebro | Output do trace | Langfuse |
| Chaves e `LANGFUSE_BASE_URL` | `.env` | Cliente do SDK e headless init | Langfuse em `127.0.0.1:3000` |

## Exceções

- Variável obrigatória do Langfuse ausente no `.env`: `RuntimeError` na subida, com o nome da variável.
- `ENCRYPTION_KEY` que não seja 64 caracteres hexadecimais: `RuntimeError` na subida, citando a variável e o valor recebido.
- `LANGFUSE_PUBLIC_KEY` ou `LANGFUSE_SECRET_KEY` diferente do par `LANGFUSE_INIT_PROJECT_*`: `RuntimeError` na subida.
- `GET /api/public/ready` ou a checagem autenticada do projeto falha: `RuntimeError("Langfuse inacessível")`. A secret não aparece na mensagem.
- `invoke` falha: trace com o erro, `flush`, exceção relançada. Sem `Reply`.
- `flush` ou a gravação do span falha depois da resposta da Groq: erro no terminal, `Reply` devolvido.
- Atraso de segundos até o trace aparecer na UI, depois do `flush` aceito pelo `langfuse-web`, é o caminho normal do worker até o ClickHouse. Não é erro do turno.

## Fora de escopo

- Langfuse Cloud e deploy que não seja o Compose local.
- Criar tools ou um agente que as chame.
- Tratar menção a tools dentro do texto de raciocínio como decisão de tool.
- Incluir Langfuse no `GET /health`.
- Scores, evals, datasets e máscara de dados.
- Subir o Compose de dentro do processo Python.
