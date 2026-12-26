# Padrões de implementação — Project Jarvis

Arquivo único do projeto. Vale para toda task e **não** é reescrito por feature: o que é específico de uma funcionalidade mora no `arquitetura.md` dela, em `## Contratos`.

A skill `spec` respeita estes padrões ao montar o plano. A skill `rock-it` lê este arquivo antes do primeiro despacho. Só uma task que mude padrão do projeto altera este documento.

## Convenções

- Interpretador: `py -3.11`. Neste Windows, `py` sem versão abre o 3.14, que não tem as dependências.
- Escopo fechado: só o que está nos requisitos funcionais do plano. Sem refactor, extra ou "melhoria" não pedida.
- Código novo em `src/`, no pacote da etapa (`voice`, `agent`, `api`, `memory`, `hardware`, `vision`, `robot`).
- `src/main.py` permanece um ponto de entrada fino: roteia para o loop, não contém regra.
- Sem dependência fora da stack obrigatória; nada de substituto equivalente por conveniência.
- Segredos no `.env`; `.env.example` documenta as chaves. A chave real não entra no git.
- Fail-closed na subida: credencial ou arquivo obrigatório ausente levanta `RuntimeError` antes do loop começar.
- Identidade e guardrails da LLM ficam em markdown (`src/agent/instructions.md`), não em string no Python.
- Backend de hardware em classe separada; o loop conhece só a abstração (ex.: `RobotFace` / `create_face()`).
- O `docker-compose.yml` da raiz sobe o Postgres de desenvolvimento e a stack Langfuse self-hosted; o banco da memória não é instalado na máquina e não é reutilizado pelo Langfuse.

## Stack obrigatória

| Camada | Tecnologia |
| --- | --- |
| Linguagem | Python 3.11 |
| Firmware de câmera | C++17, ESP-IDF >=5.1 e <6.0, alvo ESP32-S3; `espressif/esp32-camera` 2.2.0 |
| Cérebro (LLM) | Groq via LangChain (`ChatGroq`) |
| Orquestração de LLM | LangChain (`langchain-core`, `langchain-groq`) |
| STT | `faster-whisper` |
| TTS | Piper |
| Artefatos de voz | Hugging Face Hub (modelos Whisper e vozes Piper) |
| Acesso a dados | SQLAlchemy 2.0 ORM + Alembic |
| Banco | Postgres (sessões e mensagens; vetores na task do RAG) |
| HTTP local | stdlib `http.server` para a API atual; sem framework web |
| Observabilidade | Langfuse self-hosted (`langfuse` SDK, callback LangChain e stack no Docker Compose) |

O Hugging Face Hub é fonte de artefatos STT/TTS, **não** provedor do cérebro.

## Comandos

Localmente:

```powershell
py -3.11 -m pip install -r requirements.txt
docker compose up -d --wait
alembic upgrade head
alembic revision --autogenerate -m "descricao"
py -3.11 src/main.py
py -3.11 src/main.py --text
py -3.11 -m compileall src
py -3.11 -m unittest discover -s tests -v
```

No GitHub Actions (PR para `main` ou `develop`; Python 3.11 no runner Ubuntu):

```
python -m compileall src
python -m xmlrunner discover -s tests -v -o test-results
```

O gate `compileall` + `unittest` vale na máquina e no GitHub. `compileall` é o build da parte Python (sem empacotamento): erro de sintaxe ou bytecode impede os testes. Os testes Python são `unittest`; `pytest` não é dependência do projeto. O relatório JUnit XML é gerado só no runner (`unittest-xml-reporting` / `xmlrunner`), instalado no job — não entra em `requirements.txt`. `test-results/` está no `.gitignore`.

## C++ e ESP-IDF

- Aplicar SOLID e Clean Code: responsabilidades pequenas, nomes claros e dependências por interfaces nas fronteiras de hardware e transporte.
- O núcleo de captura usa Model (`Frame`/`ICamera`), Controller (`CaptureController`) e View (`IImageResponse`). Adaptadores ESP-IDF ficam separados; bootstrap apenas configura e conecta os componentes. Essa organização não impõe MVC ao Python existente.
- O núcleo compila sem headers ESP-IDF. Posse do framebuffer é explícita e protegida por RAII: recurso adquirido retorna exatamente uma vez, inclusive quando o envio falha. Não persistir ou copiar o frame sem necessidade.
- GPIOs e PSRAM dependem da placa real. Não presumir pinout. Credenciais do firmware ficam no `sdkconfig` local ignorado; nunca em defaults versionados, logs ou artefatos publicados.
- Componente de câmera tem versão fixada no manifesto. Mudanças de integração exigem build ESP-IDF e validação na placa; testes de host não substituem esses gates. Registrar indisponibilidades sem declarar validação física.
- Checklist de implementação C++: [.agents/agents/cpp-implementer.md](../.agents/agents/cpp-implementer.md).

Gate de host, da raiz do repositório (Linux, GCC/GCov, CMake/CTest e GCovr):

```sh
cmake -S tests/cpp/camera_capture -B build/camera -DENABLE_COVERAGE=ON
cmake --build build/camera
ctest --test-dir build/camera --output-on-failure
gcovr --root . --filter 'src/hardware/camera/esp32/components/capture_core/' --fail-under-line 90 --fail-under-branch 90 --print-summary build/camera
```

O job `camera-cpp` mantém mínimo de 90% de linhas e 90% de ramos no `capture_core`, com fakes de câmera e resposta HTTP. Adaptadores ESP-IDF ficam fora da cobertura de host. O job Python permanece obrigatório e independente. Cobertura não justifica testes redundantes: verificar decisões, falhas e ciclo de vida do recurso.

Instalar ESP-IDF 5.x com Git, Python do ESP-IDF, compilador Xtensa, CMake e Ninja. O ambiente Python do firmware é independente do `py -3.11` usado pela aplicação. Ativar a versão correta em cada terminal e conferir `idf.py --version`; a instalação local usada é 5.5.7. ESP-IDF 6.x não atende ao manifesto atual.

Em terminal ESP-IDF ativado, dentro de `src/hardware/camera/esp32/`:

```text
idf.py set-target esp32s3
idf.py menuconfig
idf.py build
idf.py -p COM5 flash monitor
```

Usar `set-target` na configuração inicial, pois reinicializa a configuração; nas alterações seguintes, `idf.py build` faz compilação incremental. COM5 é exemplo: selecionar a porta USB-UART real. Flash substitui o firmware da placa; sair do monitor com Ctrl+]. Configure câmera e Wi-Fi localmente antes da integração/flash; ativação PowerShell, pinout e solução de problemas em [README do firmware](../src/hardware/camera/esp32/README.md).

## Formato do plano

Cabeçalho: branch base, modo de execução (`non stop` ou `parada por execução`) e progresso `N/M etapas` (a spec inicializa em `0/N`; o rock-it atualiza).

Corpo: descrição breve, requisitos funcionais, implementação técnica por etapas e casos de teste em Gherkin. Snapshot de código só em caso importante (contrato, API frágil, algoritmo); o resto descreve arquivos e responsabilidades.

Seções obrigatórias no fim do plano: cobertura de testes (ou o motivo de não haver), fora de escopo, dúvidas impeditivas e o checklist de documentação com caminhos concretos.

## Documentação

Dois lugares, com papéis diferentes:

| Lugar | Papel | Quem escreve |
| --- | --- | --- |
| `docs/<funcionalidade>/regra-de-negocio.md` e `arquitetura.md` | Fonte viva e canônica de cada funcionalidade | rock-it, conforme o checklist do plano |
| `docs/README.md` | Índice do mapa de funcionalidades | rock-it, quando entra funcionalidade nova |
| `docs/progresso.md` | Diário datado do projeto | rock-it |
| `docs/padroes-de-implementacao.md` | Este arquivo: padrões vigentes | rock-it, só se a task mudar um padrão |
| `spec/task-{slug}-{NNN}/plano.md`, `regra-de-negocio.md`, `arquitetura.md` | Registro da decisão daquela task, congelado no tempo | spec, no planejamento |
| `README.md` | Visão, estrutura, como rodar, progresso | rock-it |

Regra de decisão entre atualizar e criar:

- A feature toca funcionalidade já mapeada em `docs/` → **atualizar** a pasta existente, por profunda que seja a mudança. Nunca criar pasta paralela para a mesma funcionalidade.
- A feature é capacidade nova, sem pasta que a cubra → **criar** `docs/<nova>/` com os dois arquivos e registrar no índice.
- Na dúvida, atualizar.
- Doc não relacionada à feature não é tocada.

Ao atualizar, mexer só no que a task mudou. Não reescrever o documento inteiro nem apagar histórico de `docs/progresso.md`.

## Testes

Gherkin: um `Scenario` por comportamento distinto. Não repetir o mesmo fluxo com dados cosméticos.

Testes automatizados só quando houver necessidade real: lógica ramificada, contrato ou regressão. Sem rede nos testes — cliente de LLM, microfone e TTS entram mockados. Se não houver necessidade, dizer isso no plano em vez de criar teste vazio ou que só espelha o Gherkin sem assert útil.

O mesmo `unittest discover` em `tests/` roda no GitHub Actions em pull request para `main` ou `develop`. O XML JUnit (`xmlrunner`) existe só no runner; localmente o comando continua sendo `unittest`, sem essa lib.

## Evitar

- Spec implementar código, testes ou docs de `docs/` (isso é rock-it).
- Rock-it marcar etapa com o gate vermelho, ou pular gate por aprovação do usuário.
- Cenário de teste redundante.
- Implementação além do plano.

## Decisões do projeto

| Decisão | Motivo |
| --- | --- |
| `py -3.11` obrigatório | `py` sem versão abre o 3.14, sem as dependências |
| Groq como cérebro, via LangChain | Stack fechada; o Hub fica só com Whisper e Piper |
| `.env` + `.env.example` | A chave não entra no git; o exemplo documenta as chaves |
| Falta de credencial aborta na subida | Erro claro no início em vez de falha no meio da conversa |
| Instruções da LLM em `instructions.md` | Tom, limites e recusas mudam sem tocar Python |
| Cérebro sem tools ou RAG | Cada capacidade entra como etapa própria, validada sozinha; memória conversacional já entregue |
| Métodos concretos e `render` abstrato no rosto | Os quatro comportamentos são iguais; só o desenho muda |
| Mock no terminal quando falta hardware | Desenvolvimento no Windows, sem Raspberry Pi |
| Pasta por task em `spec/task-{slug}-{NNN}/` | Ordem cronológica na raiz, sem colisão de slug |
| Spec planeja e para; rock-it executa | Separar contrato de execução |
| `docs/` canônico e pasta da task congelada | Uma fonte viva por funcionalidade, sem cópias divergentes |
| Padrões num único arquivo global | Evita repetir as mesmas convenções em cada feature |
| HTTP atual com stdlib `http.server` | O healthcheck local é um GET JSON e não justifica adicionar framework à stack |
| `synthesize_wav()` no Piper | Na API 1.6 é quem grava o WAV |
| `output.wav` no `.gitignore` | É arquivo gerado |
| CI em PR para `main` e `develop` | O mesmo gate compileall + unittest vale no GitHub, não só na máquina |
| `unittest-xml-reporting` só no runner | Relatório XML é necessidade do CI, não do robô em runtime; pytest continua fora |
| `test-results/` no `.gitignore` | XML gerado localmente ou copiado do runner não é versionado |
| Langfuse self-hosted no Compose | Traces ficam na stack local, com Postgres e volumes próprios, sem Langfuse Cloud |
| `langfuse` em `requirements.txt` | SDK permitido para o trace por turno e o callback LangChain |
