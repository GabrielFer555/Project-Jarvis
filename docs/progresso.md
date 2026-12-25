# Progresso

Registro do que foi feito no Project Jarvis até agora.

## Objetivo

Construir um robô conversacional que anda e usa uma LLM como cérebro. A fala, a escuta, o raciocínio e a locomoção entram por etapas, cada uma validada sozinha antes de ir para o loop principal.

## 2026-08-13

### Etapa 1 — TTS offline

Prova de que o robô consegue falar sem internet, com o Raspberry Pi como alvo.

O primeiro `main.py` carregava a voz Piper `en_US-lessac-medium`, sintetizava uma frase de teste e reproduzia o WAV com `sounddevice`.

Dependências: `piper-tts`, `sounddevice`, `numpy`.

### Problemas dessa etapa

1. **Python errado.** `pip install` ia para o Python 3.11. `py` (sem versão) abre o 3.14, que não tinha os pacotes. Erro: `ModuleNotFoundError: No module named 'sounddevice'`. Correção: `py -3.11` para instalar e para rodar.

2. **API do Piper 1.6.** `voice.synthesize(text, wav_file)` não grava mais o arquivo. O WAV fechava sem canais, sample rate nem sample width. Erro: `wave.Error: # channels not specified`. Correção: `voice.synthesize_wav(text, wav_file)`.

3. **`requirements.txt` inválido.** Tinha a saída do `pip install`, não a lista de pacotes. Foi reduzido a `piper-tts`, `sounddevice` e `numpy`.

### Documentação inicial

O README passou a descrever a visão do robô, a tabela de etapas e como rodar o TTS.

### Reorganização do repositório

O código saiu do script único e foi para esta estrutura:

```
src/
├── main.py
├── agent/
├── voice/
├── hardware/
├── vision/
├── memory/
└── robot/
tests/
docs/
```

O TTS foi extraído para `src/voice/tts.py`:

| Função | Papel |
| --- | --- |
| `load_voice(model_path=None)` | Carrega o modelo Piper e guarda em cache |
| `speak(text, output_file=None, play=True)` | Sintetiza, grava WAV e opcionalmente toca |

`src/main.py` só chama `speak()` com a frase de teste.

Os modelos foram para `src/voice/models/`:

- `en_US-lessac-medium.onnx`
- `en_US-lessac-medium.onnx.json`

`agent`, `hardware`, `vision`, `memory` e `robot` existem como pacotes vazios, reservados para as próximas etapas. `tests/` e `docs/` também.

`output.wav` (arquivo gerado) entrou no `.gitignore`.

### Etapa 2 — Ouvir e repetir (Whisper + wake word)

O fluxo deixou de ser só TTS. O microfone espera a wake word **Jarvis**, transcreve o que vem depois com Whisper e repete com Piper.

Comportamento:

- `Jarvis olá, tudo bem?` — uma frase só; repete o que vem depois da wake word
- `Jarvis` + pausa + `olá, tudo bem?` — bip e escuta a segunda frase
- Idioma automático: Whisper detecta PT ou EN; Piper usa `pt_BR-faber-medium` ou `en_US-lessac-medium`

Arquivos novos em `src/voice/`:

| Arquivo | Papel |
| --- | --- |
| `mic.py` | Gravação com VAD por energia e bip de confirmação |
| `stt.py` | `faster-whisper` (`base`, CPU, int8) |
| `voices.py` | Catálogo EN/PT e download da voz PT |
| `listen_repeat.py` | Loop da wake word |

A voz PT é baixada do Hugging Face na primeira execução e não entra no git. O modelo Whisper `base` vai para o cache do Hugging Face.

`src/main.py` agora só chama `run_listen_repeat()`.

## 2026-08-30

### Spec — plano de execução de task

O repositório passou a ter um contrato de como uma solicitação vira etapa: plano com branch base e modo (`non stop` ou `parada por execução`), requisitos, implementação por etapas, Gherkin, testes só se necessário, fora de escopo, dúvidas impeditivas e documentação.

A skill do agente está em `.cursor/skills/spec/`. A documentação da funcionalidade, no formato padrão do projeto, está em `docs/spec/`:

| Arquivo | Papel |
| --- | --- |
| `regra-de-negocio.md` | Quando parar, o que entra e o que não entra |
| `arquitetura.md` | Onde a spec se encaixa no fluxo do robô e nos arquivos |
| `padroes-de-implementacao.md` | Formato do plano, stack e como atualizar README/progresso |

Cada task nova grava plano e docs da feature em `spec/task-{slug}-{NNN}/` na raiz (número sequencial `001`, `002`, …). O diário do robô continua em `docs/progresso.md`.

Stack que toda task nova precisa respeitar: Python 3.11, LangChain, Postgres para vetores, modelos gratuitos do Hugging Face.

### Pasta de plano por task

O plano deixou de ser opcional em `docs/specs/`. Cada task cria na raiz `spec/task-{slug}-{NNN}/` (número sequencial `001`, `002`, …) com `plano.md`, progresso da execução nesse arquivo, e regra/arquitetura/padrões da feature.

Primeira pasta: `spec/task-pasta-de-planos-001/`. Docs antigas em `docs/cerebro-llm/` e `docs/rosto-do-robo/` não foram migradas.

A skill `rock-it` passou a ler o mesmo caminho.

### Spec só gera o plano

A skill spec deixou de implementar. Ela só cria `spec/task-{slug}-{NNN}/plano.md` e pede `/rock-it`. Código, testes, README, `docs/progresso.md` e os três arquivos de docs da feature ficam na skill rock-it.

Pasta desta mudança: `spec/task-spec-somente-plano-002/`.

### Etapa 3 — Cérebro LLM (sem tools)

O loop deixou de ecoar a frase. Depois da wake word, a transcrição vai para `generate_reply` (LangChain `HuggingFaceEndpoint` + Hugging Face Inference Providers) e o Piper fala a resposta.

Arquivos:

| Arquivo | Papel |
| --- | --- |
| `.env.example` / `.env` | `HF_TOKEN` e `HF_MODEL` |
| `src/agent/settings.py` | Carrega dotenv e valida as chaves |
| `src/agent/brain.py` | Um prompt, uma invocação, sem tools |
| `docs/cerebro-llm/` | Regra, arquitetura e padrões |

Sem token ou modelo o programa não sobe. Sem tools, RAG ou Postgres.

### Etapa 4 — Rosto e loop conversacional

O mesmo `run_listen_repeat()` orquestra o cérebro e o rosto:

Sleeping → Listening (wake word) → Thinking (LLM) → Answering (TTS) → Sleeping.

| Arquivo | Papel |
| --- | --- |
| `src/hardware/face/base.py` | `RobotFace` + `FaceState` |
| `src/hardware/face/terminal.py` | Mock ASCII no terminal Windows |
| `src/hardware/face/lcd.py` | TODO: LCD no Raspberry Pi |
| `src/voice/listen_repeat.py` | Transições + `generate_reply` + `speak` |
| `tests/test_face.py`, `tests/test_settings.py` | Contrato do rosto e do env |
| `docs/rosto-do-robo/` | Regra, arquitetura e padrões |

## 2026-08-31

### Instruções do cérebro em markdown

O prompt hardcoded saiu de `brain.py`. Identidade e guardrails vivem em `src/agent/instructions.md` (português; único placeholder `{language_name}`). `init_brain()` lê o arquivo, guarda em `_instructions` e monta o prompt por concatenação, com a fala entre `<<<` e `>>>`. A LLM é chamada com `_llm.invoke`, sem `PromptTemplate`.

Guardrails no markdown: identidade Jarvis, no máximo duas frases para TTS, idioma exclusivo, anti-injection, recusa de ilícito/crime/pornografia/ameaças, tools só com permissão (só no prompt; o pipeline continua sem tools), sem markdown/listas/emojis/ferramentas, sem código, perguntar na dúvida.

Arquivo ausente, vazio ou só whitespace: `RuntimeError` com o caminho; a LLM não é chamada.

Testes em `tests/test_brain.py` (7 novos; 14 no total do repositório). Docs da feature em `spec/task-cerebro-instrucoes-003/`. `docs/cerebro-llm/` não foi migrado.

## 2026-09-03

### Cérebro LLM via Groq

O cérebro deixou de chamar Hugging Face Inference (`HuggingFaceEndpoint`) e passou a usar Groq via LangChain (`ChatGroq`). Chave e modelo vêm do `.env`: `GROQ_API_KEY` e `GROQ_MODEL`. Sem chave ou sem modelo, `RuntimeError` na subida (fail-closed), com instrução de copiar `.env.example`. Token em https://console.groq.com/keys. Modelo padrão de produção: `openai/gpt-oss-20b`.

`generate_reply(text, language)` e `init_brain()` mantêm o contrato. O prompt continua sendo `instructions.md` + fala entre `<<<` e `>>>`. A resposta falada é só o `.content` da mensagem (`AIMessage.content`), sem `reasoning_content` nem a representação crua do objeto LangChain. Sem tools, RAG ou agentes.

`requirements.txt` troca `langchain-huggingface` por `langchain-groq`. `langchain-core` permanece. Testes em `tests/test_settings.py` e `tests/test_brain.py` (mock de `ChatGroq`, sem rede). 17 testes no repositório.

A stack das skills spec/rock-it e de `docs/spec/` deixa de exigir Hugging Face como provedor da LLM. Groq é o cérebro. Whisper e vozes Piper podem continuar vindo do Hub; isso não é o cérebro.

Docs da feature em `spec/task-cerebro-groq-004/`. `docs/cerebro-llm/` não foi migrado. `.env` e a chave real não entram no git.

## 2026-09-06

### Docs vivas e documentação no planejamento

A documentação da feature deixou de ser um subproduto do fim da execução. A skill spec agora grava três arquivos na pasta da task — `plano.md`, `regra-de-negocio.md` e `arquitetura.md` — porque regra e arquitetura são o que o plano decide. O que a spec continua sem fazer é mexer em `docs/`: ela **planeja** essas mudanças, com caminho e conteúdo, e o rock-it as escreve.

`docs/` passou a ser a fonte viva e canônica de cada funcionalidade; a pasta da task é o registro daquela decisão, congelado no tempo. Divergindo, vale `docs/`.

Antes de escrever, a spec inventaria `docs/` (índice, docs afetadas, padrões) e classifica o impacto:

| Situação | Decisão |
| --- | --- |
| Toca funcionalidade já mapeada | Atualizar a pasta existente, por profunda que seja a mudança |
| Capacidade nova | Criar `docs/<nova>/` e registrar no índice |
| Não relacionada | Não tocar; listar como não impactada |

Trocar a tecnologia não cria funcionalidade nova: o cérebro saiu do Hugging Face para a Groq e continua sendo `docs/cerebro-llm/`. O checklist de documentação do plano passou a ter caminho concreto e o que muda em cada arquivo, em vez de "atualizar a documentação".

O `padroes-de-implementacao.md` por feature acabou: repetia `py -3.11` e a mesma stack em toda task. Os três foram consolidados em `docs/padroes-de-implementacao.md`, arquivo único do projeto. O que era contrato da feature (assinaturas, variáveis de ambiente) foi para a nova seção `## Contratos` do `arquitetura.md` de cada funcionalidade, e as decisões locais para `## Decisões`.

| Arquivo | Mudança |
| --- | --- |
| `.cursor/skills/spec/SKILL.md` | Fase de inventário e impacto; grava três arquivos; proíbe editar `docs/` |
| `.cursor/skills/spec/reference.md` | Sai o template de padrões; entram Impacto, Contratos, Decisões e o índice |
| `.cursor/skills/rock-it/SKILL.md` | Fase 0 lê o padrões global; Fase 5 segue o checklist e não recria a decisão da task |
| `docs/padroes-de-implementacao.md` | Novo: padrões, stack, comandos e decisões do projeto |
| `docs/README.md` | Novo: índice funcionalidade → documentação → código |
| `docs/spec/`, `docs/cerebro-llm/`, `docs/rosto-do-robo/` | Atualizados; `padroes-de-implementacao.md` removido das três |

### Problemas encontrados

1. **Doc canônica desatualizada.** `docs/cerebro-llm/` ainda descrevia `HuggingFaceEndpoint`, `HF_TOKEN` e `HF_MODEL`, embora o cérebro tenha ido para a Groq na task 004. Como `docs/` passou a ser canônico, a próxima feature do cérebro partiria de premissa errada. Regra e arquitetura foram reconciliadas com o código real (Groq, `instructions.md`, fala entre `<<<` e `>>>`).

2. **Gate com a ferramenta errada.** O rock-it mandava rodar `py -3.11 -m pytest -q`, mas `pytest` não está no `requirements.txt` e os testes são `unittest`. O gate passou a ser `py -3.11 -m compileall src` + `py -3.11 -m unittest discover -s tests -v`, igual ao README.

Docs desta mudança em `spec/task-spec-docs-vivas-006/`. O plano da task 005, ainda não executado, teve o checklist alinhado ao contrato novo.

### Chat por texto e debug no Cursor

Canal `--text` no terminal para conversar com o mesmo `generate_reply` e os mesmos guardrails, sem microfone, Whisper, Piper nem rosto. Idioma por `--lang pt|en` (padrão `pt`). Encerrar com `sair` / `quit` / `exit` ou Ctrl+C. Linha vazia não chama a LLM. Falha da Groq imprime o erro e o loop continua.

`src/main.py` roteia com `argparse`. No modo `--text`, `voice` é import preguiçoso: só entra no ramo sem `--text`, para o chat não carregar áudio. `.vscode/launch.json` tem `Jarvis: chat texto` e `Jarvis: voz` (`debugpy`, terminal integrado). Testes em `tests/test_text_chat.py` (25 no repositório).

Docs vivas em `docs/chat-texto/`. Cérebro atualizado: a entrada também pode ser texto digitado; no modo texto a saída não vai ao Piper. A pasta vazia `spec/task-chat-texto-debug-005/` não foi preenchida; esta execução é a 007.

### Memória conversacional por sessão

O cérebro deixou de tratar cada fala como turno isolado. Fala da pessoa e resposta do Jarvis são gravadas em Postgres (`sessions`, `messages`), agrupadas por sessão. Existe no máximo uma sessão ativa; ela nasce na primeira fala e expira por inatividade (`SESSION_IDLE_MINUTES`, default 10 minutos), com encerramento preguiçoso. O prompt passou a ser lista de mensagens LangChain: `SystemMessage` com `instructions.md` inteiro, depois o histórico da sessão (janela de 40 mensagens / ~8.000 caracteres, alinhada em fala do usuário), com envelope `<<<` `>>>` em cada mensagem de `user`.

`src/memory/` deixou de ser pacote vazio: modelos SQLAlchemy 2.0, `db.py` (URL com `URL.create`, `assert_schema_up_to_date`) e `conversation.py` (`resolve_session`, `get_active_session`, `append_message`, `load_window`, `close_session`, `build_window`). Esquema versionado com Alembic; o programa verifica a revisão na subida e aborta se divergir — não migra sozinho. Postgres de desenvolvimento sobe por `docker-compose.yml` (volume nomeado, porta em `127.0.0.1`, credenciais interpoladas do mesmo `.env`).

`sair` / `quit` / `exit` no `--text` localizam a sessão com `get_active_session()` sem criar; se existir, encerram; senão, no-op. Ctrl+C e EOF não encerram. Voz e texto compartilham a sessão. Falha de persistência no turno tem o mesmo tratamento da falha da Groq. `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB` continuam obrigatórias na subida mesmo com `DATABASE_URL`; a URL só vence na montagem. `assert_schema_up_to_date` captura `OperationalError` e relança `RuntimeError("Postgres inacessível: …")`.

Docs vivas em `docs/memoria-conversacional/`. Cérebro, chat texto e padrões atualizados. Decisão da task em `spec/task-memoria-conversacional-008/`.

## 2026-09-07

### Etapa 5 — API HTTP e healthcheck

O Jarvis passou a expor `GET /health` em `127.0.0.1:API_PORT` (default 8080), no mesmo processo dos loops de voz e texto. O endpoint executa os pings de Postgres e Groq, responde 200 somente quando ambos estão disponíveis e responde 503 com o estado independente de cada dependência em caso de falha.

O novo domínio `src/api/` usa `ThreadingHTTPServer` da stdlib, com registro explícito de rotas. A criação, o bind e a ativação acontecem sincronamente antes do despacho do loop; somente `serve_forever()` roda em thread daemon. A API chama `ping()` na fronteira da memória e `ping_groq()` na fronteira do cérebro, sem importar SQLAlchemy, montar `ChatGroq`, validar Alembic no healthcheck ou executar completion.

Documentação viva criada em `docs/api/` e contratos relacionados atualizados em memória, cérebro e fluxo de inicialização do chat texto. Decisão da task em `spec/task-api-healthcheck-010/`.

Gate da etapa: `compileall` concluído e 49 testes `unittest` aprovados.

### Raciocínio da Groq visível no `--text` e persistido

O cérebro passou a pedir o raciocínio interno à Groq (`include_reasoning=True`, `max_tokens=1024`) e a devolver `Reply(spoken, reasoning)` em vez de `str`. O modo `--text` imprime o bloco `Raciocínio:` antes da linha `Jarvis [lang]:` quando a Groq mandar o campo; o Piper e a linha do terminal de voz usam só `spoken`.

A mensagem `assistant` em `messages.content` continua sendo só o texto falável. O raciocínio vai para a tabela `reasonings` (migração `20260907_0002`), 1:1 opcional com essa mensagem. `load_window` não lê `reasonings`. A fala `user` nunca gera linha nessa tabela.

Documentação viva atualizada em `docs/cerebro-llm/`, `docs/chat-texto/` e `docs/memoria-conversacional/`. Decisão da task em `spec/task-raciocinio-groq-011/`.

Gate da etapa: `compileall` concluído e 56 testes `unittest` aprovados.

### Problemas e correções

1. **Gate da Etapa 1 vermelho por `--lang`.** Um teste pré-existente esperava o default `pt` do chat texto. O argparse do `main.py` já estava com default `en` (decisão do usuário, fora do RF desta task). O teste foi alinhado ao default `en`; o default documentado do `run_text_chat(language="pt")` e das docs de chat texto não mudou.

## 2026-09-14

### Janela de conversa por voz

Depois do Piper, o loop de voz abre uma janela de escuta. `CONVERSATION_WINDOW_SECONDS` (default 15) conta **somente silêncio contínuo**: se a pessoa começar a falar, o timeout não corta a frase. Fala útil na janela vai à LLM **sem** nova wake word. Só o silêncio pelo valor da env (ou transcrição vazia) fecha a janela e volta a exigir **Jarvis**.

O módulo do loop passou de `listen_repeat.py` / `run_listen_repeat()` para `listen.py` / `run_listen()`. Sem alias do nome antigo.

Durante a janela o rosto fica **Listening**; Sleeping quando a janela fecha ou a LLM falha. Fechar a janela **não** encerra a sessão em Postgres.

Take curta demais descartada pelo VAD zera `waited_chunks` **somente na janela**, via `reset_start_timeout_on_short=True` em `record_utterance` (default `False`). O caminho **Pode falar.** (`start_timeout=6.0`) não passa o flag: o prazo conta desde o início; take curta não devolve tempo. O plano da etapa 2 falava em zerar o relógio no VAD de forma global — isso não entrou no código.

Documentação viva criada em `docs/voz/` (wake word, STT, TTS e o loop com a janela). Cérebro, rosto, memória, chat texto e API atualizados. Decisão da task em `spec/task-conversacao-bidimensional-012/`.

### Pipeline básico no GitHub Actions

Pull request cujo base é `main` ou `develop` dispara o workflow `.github/workflows/ci.yml`: um job Ubuntu com Python 3.11 instala as dependências, faz o build (`compileall` em `src/`), roda todos os testes `unittest` via `xmlrunner` e publica o artifact `test-results` com o XML JUnit — inclusive quando os testes falham. `unittest-xml-reporting` entra só no pip do runner; `requirements.txt` não muda. pytest continua fora da stack. `test-results/` está no `.gitignore`. A branch remota `develop` ainda não existe; o YAML já a lista.

O mesmo gate compileall + unittest passa a valer no GitHub, não só na máquina.

Documentação viva em `docs/ci/`. Decisão da task em `spec/task-pipeline-github-actions-013/`.

### Problemas e correções

1. **Install dependencies vermelho no GitHub.** `requirements.txt` estava em UTF-16 LE (bytes nulos entre as letras). O pip do Ubuntu lê UTF-8 e falhou com `Invalid requirement: 'p\x00i\x00p\x00e\x00r\x00-\x00t\x00t\x00s\x00'`. No Windows o pip aceita o arquivo; o CI não. O conteúdo dos pacotes não mudou: o arquivo foi regravado em UTF-8.

## 2026-12-16

### Observabilidade Langfuse por sessão

O Compose da raiz passou a subir o Langfuse self-hosted com web, worker, Postgres próprio, ClickHouse, Redis e MinIO, além do Postgres do Jarvis. A UI publica somente `127.0.0.1:3000`; os serviços de apoio não publicam portas no host. O headless init cria organização, projeto, usuário e chaves. O `langfuse-web` usa `HOSTNAME=0.0.0.0` para o healthcheck interno em `/api/public/ready` responder. A subida real com `.env.example` passou em `docker compose up -d --wait`, incluindo o Postgres Jarvis saudável, e o endpoint de projetos autenticado respondeu HTTP 200.

`src/agent/observability.py` inicializa o SDK, valida o serviço e cria um trace `jarvis.turn` por turno com `session_id` igual ao UUID da sessão Postgres. O callback LangChain registra a geração da Groq; o span `decisao` mostra pensamento, tools oferecidas (sempre vazio), `tool_calls`, `considerou_tools` e fala. Há `flush()` após cada turno. Falha de Groq marca o trace e preserva a exceção original; falha de envio ou finalização após uma resposta pronta aparece no terminal e preserva o `Reply`. O `GET /health`, a memória e a fala não mudaram de contrato.

O review técnico identificou e corrigiu a propagação do `session_id` antes da criação do root e dois casos de finalização de trace: preservar a resposta pronta e preservar a exceção da Groq sob falhas simultâneas. QA aprovou RF1–RF11 e os seis cenários Gherkin. Gate final: `compileall` concluído e 79 testes `unittest` aprovados. Documentação viva criada em `docs/observabilidade/` e atualizada para cérebro, memória e padrões; decisão registrada em `spec/task-observabilidade-langfuse-014/`.

## 2026-12-24

### Captura sob demanda ESP32-S3 / OV3660

Firmware C++ configurável com interfaces e RAII, cliente Python explícito e job C++ no CI com cobertura mínima 90%/90%. Agente C++ e padrões registrados; documentação de visão criada e CI/README atualizados. Sem LLM ou persistência automática.

Review sem achados bloqueantes/relevantes; QA aprovou software. Compileall e 84 unittest passaram; CTest 1/1 e GCovr 100% linhas (12/12) e ramos (8/8), apenas do núcleo, em Ubuntu 24.04/GCC 13.3. Build ESP-IDF, pinout real, flash e ensaio físico pendentes.

## 2026-12-25

### Ambiente ESP-IDF e instruções de gravação

README, guia do firmware, documentação de visão e padrões passaram a explicitar ESP-IDF >=5.1 e <6.0, esp32-camera 2.2.0 e ferramentas necessárias (Git, Python do ESP-IDF, compilador Xtensa, CMake e Ninja). Registrados ativação PowerShell por sessão, diretório correto, menuconfig, build incremental, flash por USB-UART, identificação da COM, monitor e solução dos erros de ambiente/versão/cache encontrados.

Incluída referência de pinout LAFVIN ESP32-S3-WROOM, com fontes da fabricante. Ambiente 5.5.7 e menuconfig abertos, compilação iniciada; não há confirmação de build concluído, flash ou captura física. Esta atualização altera somente documentação.

### Orientação da câmera

Usuário confirmou recepção de imagens da placa, com orientação invertida. Adicionadas opções locais `JARVIS_CAMERA_VFLIP` e `JARVIS_CAMERA_HMIRROR` no menuconfig; o adaptador aplica a transformação no sensor antes de disponibilizar HTTP. As opções são desabilitadas por padrão e podem ser combinadas para rotação de 180 graus. Guia do firmware e arquitetura atualizados. A correção visual depende de habilitar a opção, recompilar, gravar e conferir uma nova captura.

## Estado atual

Feito: TTS offline (EN/PT), STT com Whisper, wake word "Jarvis", janela de conversa por voz após o TTS (`CONVERSATION_WINDOW_SECONDS`, timeout só de silêncio; take curta zera o relógio só na janela), LLM via LangChain/Groq (`ChatGroq`, sem tools), credenciais `GROQ_API_KEY` / `GROQ_MODEL`, instruções e guardrails do cérebro em `src/agent/instructions.md` (não no Python), loop ouvir → pensar → falar → janela, rosto mock no terminal (Listening durante a janela), chat por texto (`--text`) e debug no Cursor (Python 3.11 + F5), memória conversacional por sessão em Postgres (SQLAlchemy + Alembic; `docker-compose.yml` para o banco de desenvolvimento), observabilidade Langfuse self-hosted com trace por turno e `session_id` da memória, API HTTP local com healthcheck agregado de Postgres e Groq, raciocínio da Groq visível no `--text` e gravado em `reasonings`, e pipeline CI no GitHub Actions (PR para `main`/`develop`: build + unittest + artifact XML). Processo de task com documentação viva em `docs/` e decisão registrada por task em `spec/`.

Captura de visão implementada e validada em host; integração física pendente.

Pendente: locomoção, LCD no Raspberry Pi, memória vetorial (RAG).

## Próximo passo

Validar ESP-IDF e placa com pinout real; depois planejar tool de captura e envio à LLM. Locomoção e LCD seguem pendentes.
