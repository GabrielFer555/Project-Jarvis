# Regra de negócio — Captura de visão sob demanda

## Objetivo

O Jarvis poderá solicitar uma fotografia à câmera OV3660 instalada no ESP32-S3 por Wi-Fi e receber os bytes JPEG em Python. Esta etapa termina na recepção da imagem; a LLM ainda não a recebe.

## Comportamento

- A placa, depois de inicializar câmera e Wi-Fi, oferece `GET /capture` na LAN.
- Cada solicitação dispara uma captura nova. A resposta bem-sucedida é `200` com `Content-Type: image/jpeg` e corpo binário.
- O cliente Python é chamado explicitamente por código; ele solicita a imagem e devolve os bytes ao chamador. Não há captura autônoma ou periódica.
- A placa não guarda fotos para reutilização. Frame inválido ou falha de captura resulta em erro HTTP.
- A resposta e o frame são recursos de uma requisição; o buffer da câmera retorna ao driver depois do envio, inclusive se o envio falhar.
- Configuração de Wi-Fi e pinout são locais à placa. Sem câmera ou Wi-Fi prontos, o endpoint não deve aparentar estar funcional.

## Impacto nas regras existentes

| Doc afetada | Regra vigente | Passa a valer |
| --- | --- | --- |
| `docs/ci/regra-de-negocio.md` | PR valida Python com `compileall` e `unittest` | PR valida também o núcleo C++ com testes e cobertura; mantém validação Python |

Visão é funcionalidade nova em `docs/visao/`. A API local `src/api/`, o cérebro e o rosto mantêm seus contratos; o servidor da câmera pertence ao ESP32.

## Entradas e saídas

| Entrada | Origem | Saída | Destino |
| --- | --- | --- | --- |
| `GET /capture` | Cliente Python ou navegador na LAN | JPEG novo (`200 image/jpeg`) ou erro (`503`) | Cliente HTTP |
| Frame OV3660 | Driver `esp32-camera` | Bytes JPEG | Resposta HTTP do ESP32 |
| URL da placa e timeout | Chamador Python | `bytes` ou exceção clara | Futuro chamador/tool |
| SSID, senha e GPIOs | Configuração local do firmware | Câmera e Wi-Fi inicializados | Serviço de captura |

## Exceções

- Frame nulo ou vazio: HTTP 503 sem imagem anterior.
- Falha de transmissão: liberar o framebuffer e registrar o erro, sem reutilizar o frame.
- Timeout, erro HTTP, MIME incorreto ou corpo vazio no cliente Python: sinalizar falha ao chamador.
- Pinout ou credenciais ausentes: falha explícita de inicialização; não anunciar captura pronta.

## Fora de escopo

- Encaminhamento à LLM, tool, prompts, análise visual e persistência.
- Streaming, vídeo e captura contínua.
- Acesso pela internet, autenticação ou TLS.
