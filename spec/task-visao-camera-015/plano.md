# Spec: Captura sob demanda pela câmera ESP32-S3

## Cabeçalho

- **Branch base:** feat/created-ci
- **Modo de execução:** non stop
- **Progresso:** 5/5 etapas

## Descrição breve da tarefa

Preparar o ESP32-S3 com OV3660 para tirar uma foto JPEG quando o Python solicitar `GET /capture` pela rede Wi-Fi. A primeira entrega expõe a captura no firmware C++ e oferece um cliente Python explícito para obter os bytes; a tool da LLM e a interpretação da imagem ficam para outra task.

## Requisitos funcionais

- RF1: O firmware C++ do ESP32-S3 conecta-se a uma rede Wi-Fi configurada localmente e expõe `GET /capture` na própria placa. Cada GET inicia uma captura nova da OV3660 e responde os bytes JPEG com `Content-Type: image/jpeg`. Não há streaming, captura periódica nem imagem anterior como fallback.
- RF2: O firmware inicializa a câmera para saída JPEG e só inicia o servidor quando a câmera e o Wi-Fi estiverem prontos. Pinout, PSRAM e parâmetros da câmera devem ser configuráveis para a placa real; não assumir GPIOs de outro modelo.
- RF3: Falha ao obter frame ou frame vazio responde erro HTTP, sem devolver uma foto antiga ou corpo que pareça JPEG. O framebuffer é devolvido ao driver exatamente uma vez, inclusive se a transmissão falhar.
- RF4: O Python oferece uma função de captura invocada explicitamente que faz GET na placa, devolve os bytes JPEG e sinaliza timeout, erro HTTP, tipo de conteúdo inesperado ou corpo vazio. A função não chama a LLM, não altera o loop de voz/texto e não grava arquivos automaticamente.
- RF5: A lógica de captura e de tradução para resposta HTTP é testável sem placa e sem rede, com câmera e resposta HTTP substituíveis. O cliente Python usa o padrão `unittest` vigente e testes sem rede. O CI passa a executar os testes C++ e medir cobertura da lógica C++ isolada, mantendo o gate Python.
- RF6: Registrar as convenções C++ em um agente específico para futuras implementações: SOLID, Clean Code, MVC inicial, fronteiras injetáveis, gerenciamento explícito de recursos e testes unitários. O registro é feito após a estrutura e os testes C++ estarem definidos, para refletir o código real.

## Impacto nas funcionalidades mapeadas

| Funcionalidade | Doc | Regra vigente | Passa a valer |
| --- | --- | --- | --- |
| Visão | `docs/visao/regra-de-negocio.md` e `docs/visao/arquitetura.md` | Ainda não mapeada; `src/vision/` está reservado e vazio | Criar documentação da primeira capacidade de visão: captura JPEG sob demanda pelo ESP32-S3, recebida por cliente Python em `src/hardware/camera/` |
| CI | `docs/ci/regra-de-negocio.md` e `docs/ci/arquitetura.md` | PR valida `compileall` e `unittest` Python | O mesmo PR também compila e testa o núcleo C++ em host e verifica sua cobertura; o gate Python permanece |
| Padrões do projeto | `docs/padroes-de-implementacao.md` | Stack e comandos cobrem Python; testes de produto usam `unittest` | Acrescentar seção C++/ESP-IDF com comandos e gate C++ sem substituir padrões Python |

Nova funcionalidade: **sim**, criar `docs/visao/` e adicionar a linha no `docs/README.md`. A pasta de visão documenta a capacidade completa em evolução; `src/vision/` segue reservado para análise de imagens futura.

Não impactadas: `docs/api/`, `docs/cerebro-llm/`, `docs/chat-texto/`, `docs/memoria-conversacional/`, `docs/observabilidade/`, `docs/rosto-do-robo/`, `docs/spec/`, `docs/voz/`. O endpoint é servido pelo ESP32, não por `src/api/`.

## Implementação técnica

### Etapa 1 — Firmware C++: captura e HTTP [Concluído]

Gate da implementação: `py -3.11 -m compileall src` aprovado e 79 testes `unittest` aprovados. Firmware configurável entregue; `idf.py` não disponível no ambiente e placa/pinout não informados, portanto build ESP-IDF, flash e ensaio físico permanecem pendentes, sem validação declarada.

Criar o projeto ESP-IDF em `src/hardware/camera/esp32/` (alvo `esp32s3`, C++ no código da aplicação). Usar o componente oficial `espressif/esp32-camera` com versão fixada e o `esp_http_server` do ESP-IDF. Configurar `PIXFORMAT_JPEG` e uma resolução inicial conservadora; ajustar os parâmetros com teste na placa. Definir em `Kconfig.projbuild` os GPIOs da OV3660, SSID/senha de Wi-Fi e parâmetros necessários. Valores de pino sem configuração não podem iniciar a câmera; credenciais não entram no Git. Ignorar `sdkconfig` local e diretórios de build no `.gitignore`, sem ignorar arquivos de configuração padrão versionáveis. Instruções de `menuconfig` devem cobrir a configuração local.

Em `src/hardware/camera/esp32/components/capture_core/`, separar:

- **Model:** resultado de captura e interface `ICamera` que entrega um frame com dono definido.
- **Controller:** `CaptureController` que solicita um único frame, decide sucesso/falha e garante sua liberação por RAII.
- **View:** contrato `IImageResponse` que traduz o resultado em JPEG ou erro HTTP. A view concreta usa `esp_http_server`.

O adaptador `EspCamera` contém as chamadas `esp_camera_init`, `esp_camera_fb_get` e `esp_camera_fb_return`; o handler HTTP faz somente o despacho ao controller. A inicialização de Wi-Fi e servidor fica em `main/`, sem lógica de captura. A estrutura permite compilar o núcleo C++ isolado em host.

Contrato HTTP: `GET /capture` → `200`, `image/jpeg`, corpo binário do frame recém-capturado. Falha de captura ou frame vazio → `503` e corpo curto de texto. Caminhos não registrados ficam com o 404 padrão do servidor. Nada é persistido na placa.

Decisão de formato: manter JPEG direto no corpo HTTP nesta etapa. Protobuf serializa campos, mas não define por si só como Python solicita a captura; ainda seria preciso um transporte. Um envelope com apenas `bytes jpeg` repetiria o JPEG existente e exigiria esquema, geração de código e decodificação na placa e no cliente. Reavaliar protobuf quando houver metadados obrigatórios, múltiplos tipos de sensores ou mensagens bidirecionais; não alterar o contrato de captura desta task por uma possibilidade futura.

### Etapa 2 — Cliente Python da câmera [Concluído]

Gate da implementação: `py -3.11 -m compileall src` aprovado e 79 testes `unittest` aprovados. Testes específicos do cliente serão adicionados na etapa 3.

Adicionar `src/hardware/camera/client.py` com `capture_jpeg(base_url: str, timeout_seconds: float = 5.0) -> bytes`. Montar `/capture` sobre a URL do ESP32, executar com `urllib.request` da stdlib e validar status, `Content-Type` e corpo não vazio. Erros de rede/HTTP/contrato devem ser claros para o chamador. O endereço da placa é informado pelo chamador; não há descoberta automática. A função é a fronteira que a futura tool poderá chamar, mas a tool não entra nesta task.

### Etapa 3 — Testes e gates [Concluído]

Criar `tests/cpp/camera_capture/` com CMake/CTest e fakes de `ICamera` e `IImageResponse`. Cobrir frame válido, ausência de frame, frame vazio, falha de envio, liberação única e chamadas repetidas que exigem captura nova. Medir linhas e ramos do `capture_core` com GCov/GCovr em host Linux e impor mínimo de 90% de linhas e 90% de ramos no núcleo; adaptadores ESP-IDF ficam fora da métrica de host, pois dependem de hardware. Usar `tests/test_camera_client.py` com `unittest` e transporte HTTP mockado: bytes válidos, timeout/erro HTTP, MIME inesperado e resposta vazia. Uma verificação manual na placa deve confirmar JPEG legível, GETs consecutivos e erro de inicialização sem Wi-Fi/câmera; não registrar teste físico como automatizado.

Atualizar `.github/workflows/ci.yml` para executar CMake/CTest e GCovr além dos passos Python existentes. O workflow falha se os testes C++ ou a cobertura do núcleo não passarem. O build do firmware via `idf.py build` é gate de execução com ESP-IDF instalado; registrar quando o hardware/toolchain não estiver disponível, sem declarar a compilação ou o teste físico como concluídos.

### Etapa 4 — Agente C++ e padrões [Concluído]

Criar `.agents/agents/cpp-implementer.md` com papel e checklist aplicável a código C++ do projeto: responsabilidades únicas e dependências por interfaces (SOLID), nomes e funções pequenas (Clean Code), Model/Controller/View e adaptadores ESP-IDF, RAII para framebuffer, tratamento de erro, compilação em host para regras, fakes de hardware e cobertura útil. Atualizar `docs/padroes-de-implementacao.md` somente com os padrões e comandos globais que passaram a valer. O agente não deve impor MVC às partes Python preexistentes.

### Etapa 5 — documentação [Concluído]

- `docs/visao/regra-de-negocio.md`: criar comportamento da captura sob demanda, entradas/saídas, falhas e limite da etapa.
- `docs/visao/arquitetura.md`: criar componentes C++/Python, fluxo Wi-Fi, contrato HTTP e configuração de GPIOs.
- `docs/ci/regra-de-negocio.md`: acrescentar gate C++/cobertura e preservar o gate Python.
- `docs/ci/arquitetura.md`: acrescentar comandos e passos C++ do workflow.
- `docs/README.md`: indexar visão e corrigir a linha “ainda sem documentação” para indicar que `src/vision/` continua reservado à análise futura.
- `docs/padroes-de-implementacao.md`: registrar stack ESP-IDF/C++ e comandos de teste/build globais.
- `README.md`: registrar firmware, configuração, forma de baixar a captura e estado atual da visão.
- `docs/progresso.md`: acrescentar seção datada, estado atual e próximo passo.

## Casos de teste (Gherkin)

Feature: Captura sob demanda da câmera
  Scenario: Python solicita uma foto à placa pronta
    Given a câmera e o Wi-Fi estão inicializados
    When o cliente solicita GET /capture
    Then a placa captura um frame novo e responde JPEG com HTTP 200
    And o cliente recebe os bytes da imagem

  Scenario: Captura falha
    Given a câmera não entrega um frame válido
    When GET /capture é solicitado
    Then a placa responde HTTP 503 sem JPEG anterior

  Scenario: Envio HTTP falha depois da captura
    Given a câmera entregou um frame válido
    When o envio da resposta falha
    Then o framebuffer é devolvido ao driver uma vez

  Scenario: Cliente recebe uma resposta inválida
    Given a placa responde sem JPEG válido ou não responde no prazo
    When o cliente Python solicita a captura
    Then o cliente sinaliza a falha ao chamador sem encaminhar nada à LLM

## Cobertura com testes unitários e integração

Necessária: o ciclo de vida do framebuffer e o contrato binário HTTP têm caminhos de erro com risco de vazamento ou resposta incorreta. Os testes C++ de host verificam as decisões do controller com fakes; a cobertura de linhas e ramos mede apenas esse núcleo. `unittest` valida a fronteira Python sem rede. Build ESP-IDF e ensaio na placa verificam a integração que fakes não cobrem.

## Fora de escopo / não coberto

- Tool/function calling, prompt multimodal, envio da foto à LLM, armazenamento de imagens e análise de cena.
- Wake word, detecção de intenção, alteração dos loops de voz/texto e exposição da câmera em `src/api/`.
- Vídeo, streaming, protobuf, descoberta de dispositivos, autenticação/TLS para acesso fora da LAN e interface visual.
- Cobertura unitária de driver, rádio Wi-Fi e `esp_http_server` reais no host; estes exigem placa para integração.

## Dúvidas impeditivas

- O modelo exato da placa ESP32-S3 (ou o pinout completo entre ESP32-S3 e OV3660, inclusive PWDN/RESET/XCLK/SIOD/SIOC/VSYNC/HREF/PCLK/D0–D7) não foi especificado. Sem isso, não é possível fechar a configuração para a placa real nem validar a captura física. O firmware pode ter configuração genérica, mas não se deve inventar pinos. Resolver antes de executar a etapa de integração/flash.

## Documentação

- [x] `README.md` — registrar configuração ESP-IDF/Wi-Fi/pinos, GET `/capture` e cliente Python.
- [x] `docs/progresso.md` — seção datada da entrega e próximo passo de tool/LLM.
- [x] `docs/visao/regra-de-negocio.md` — criar a regra de captura sob demanda.
- [x] `docs/visao/arquitetura.md` — criar a arquitetura MVC, contrato HTTP e cliente Python.
- [x] `docs/ci/regra-de-negocio.md` — atualizar o gate com testes e cobertura C++.
- [x] `docs/ci/arquitetura.md` — atualizar o fluxo e comandos do workflow.
- [x] `docs/README.md` — indexar visão.
- [x] `docs/padroes-de-implementacao.md` — acrescentar padrões globais e comandos C++/ESP-IDF.
- [x] `.agents/agents/cpp-implementer.md` — registrar o agente específico de C++.
- [x] `spec/task-visao-camera-015/regra-de-negocio.md` — gravado pela spec.
- [x] `spec/task-visao-camera-015/arquitetura.md` — gravado pela spec.

Docs não impactadas (não tocar): `docs/api/`, `docs/cerebro-llm/`, `docs/chat-texto/`, `docs/memoria-conversacional/`, `docs/observabilidade/`, `docs/rosto-do-robo/`, `docs/spec/`, `docs/voz/`.

### Validação da etapa 3

- compileall aprovado e 84 testes unittest aprovados.
- Núcleo C++ compilado com GCC 13.3 em container Ubuntu 24.04; CTest 1/1 aprovado. GCovr: 100% linhas (12/12), 100% ramos (8/8). O núcleo é compilado sem exceções, como no firmware ESP-IDF padrão.
- Build ESP-IDF e ensaio físico continuam pendentes: idf.py indisponível e pinout/placa não fornecidos. Os testes host não validam os adaptadores físicos.

### Encerramento

Documentação concluída; compileall e 84 unittest aprovados. Reviewer e QA aprovaram o software sem achados. Build ESP-IDF e validação física permanecem pendentes conforme registrado acima.
