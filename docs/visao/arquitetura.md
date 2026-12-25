# Arquitetura — Captura de visão pelo ESP32-S3

## Contexto

A foto chega ao processo Python por uma fronteira de hardware. O cérebro ainda não usa a imagem. A API HTTP atual do Jarvis é local ao processo Python; o ESP32-S3 atua como outro servidor na rede Wi-Fi.

## Componentes

| Componente | Módulo | Responsabilidade |
| --- | --- | --- |
| Model e contratos C++ | `src/hardware/camera/esp32/components/capture_core/` | Representar frame/resultados e `ICamera`/`IImageResponse` sem ESP-IDF |
| Controller C++ | `src/hardware/camera/esp32/components/capture_core/` | Orquestrar uma captura e garantir devolução do buffer |
| Driver da câmera | `src/hardware/camera/esp32/components/camera_adapter/` | Adaptar `esp_camera_*` à interface de captura |
| View HTTP | `src/hardware/camera/esp32/components/http_adapter/` | Traduzir imagem/erro para `esp_http_server` |
| Bootstrap | `src/hardware/camera/esp32/main/` | Configurar GPIOs, câmera, Wi-Fi, servidor e rota |
| Cliente Python | `src/hardware/camera/client.py` | Fazer GET e devolver bytes JPEG |
| Testes C++ | `tests/cpp/camera_capture/` | Exercitar controller com fakes e medir cobertura em host |
| Testes Python | `tests/test_camera_client.py` | Exercitar contrato do cliente com HTTP mockado |
| Agente C++ | `.agents/agents/cpp-implementer.md` | Registrar convenções para código C++ futuro |

## Fluxo

```text
Chamador Python explícito
    → capture_jpeg(url)
    → GET http://<ip-do-esp32>/capture
    → handler HTTP (View/adaptador)
    → CaptureController
    → ICamera → EspCamera → OV3660: frame JPEG novo
    → IImageResponse → HTTP 200 image/jpeg + bytes
    → devolver framebuffer ao driver
    → bytes ao chamador Python
```

O endpoint só fica disponível após inicialização de câmera e Wi-Fi. O controller não conhece APIs de rede nem GPIOs. A view não chama diretamente `esp_camera_fb_get`.

## Contratos

| Operação | Sucesso | Falha |
| --- | --- | --- |
| `GET /capture` | HTTP 200, `Content-Type: image/jpeg`, corpo binário não vazio de uma nova captura | HTTP 503 se frame nulo/vazio; falha de conexão se a placa não iniciou |
| `capture_jpeg(base_url, timeout_seconds=5.0)` | `bytes` JPEG | Exceção para rede, timeout, HTTP não-200, MIME inválido ou corpo vazio |

As interfaces C++ devem representar a posse do framebuffer de modo que a devolução ocorra uma única vez ao terminar a resposta ou ao falhar o envio. Preferir RAII; não copiar o frame inteiro para montar a resposta. O C++ de domínio deve compilar em host sem headers ESP-IDF. O contrato de `IImageResponse` distingue envio de JPEG e envio de erro; o handler HTTP fornece a implementação concreta.

| Configuração | Papel |
| --- | --- |
| GPIOs da câmera em `Kconfig.projbuild` | Pinout OV3660 ↔ ESP32-S3 configurado localmente; referência LAFVIN no guia do firmware |
| SSID/senha em configuração local ESP-IDF | Acesso à LAN; não entram no Git |
| `base_url` no cliente Python | Endereço do ESP32-S3 informado pelo chamador |
| `timeout_seconds` no cliente Python | Limite da solicitação HTTP |

## Dados

O adaptador `EspCamera` aplica as opções locais `JARVIS_CAMERA_VFLIP` e `JARVIS_CAMERA_HMIRROR` no sensor após `esp_camera_init`, antes do servidor. Ambas são desabilitadas por padrão; juntas permitem rotação de 180 graus. Falha de configuração desinicializa o driver e impede a subida. Ver [orientação da imagem](../../src/hardware/camera/esp32/README.md#orientação-da-imagem).

Nenhuma imagem persistida. O frame vive somente durante a requisição. O Python devolve os bytes ao chamador, sem arquivo automático, memória conversacional ou banco.

## Dependências

- ESP-IDF **>=5.1 e <6.0** para ESP32-S3, C++17, FreeRTOS e `esp_http_server`. Versão instalada na configuração local: **5.5.7**; ESP-IDF 6.x é recusado pelo manifesto.
- Git, Python do ambiente ESP-IDF, compilador Xtensa, CMake e Ninja, preparados pelo instalador ESP-IDF. Esse ambiente é separado do Python 3.11 da aplicação Jarvis.
- Componente oficial `espressif/esp32-camera` **2.2.0** para OV3660, fixado no manifesto e resolvido pelo gerenciador de componentes.
- Wi-Fi da placa e pinout correto da câmera; PSRAM conforme a placa real.
- Python 3.11 e `urllib.request` da stdlib no cliente.
- CMake/CTest, GCC/GCov e GCovr apenas para testes C++ em host; `unittest` para Python.

## Decisões

| Decisão | Motivo |
| --- | --- |
| HTTP GET com JPEG | Python pode baixar uma foto por pedido sem esquema protobuf nesta primeira etapa |
| Protobuf adiado | Para uma única imagem JPEG, acrescentaria esquema e serialização nas duas pontas sem substituir o transporte; passa a fazer sentido se a troca exigir campos estruturados ou vários tipos de mensagem |
| Servidor no ESP32-S3 | É a placa que possui a OV3660; a API Python existente permanece local |
| MVC inicial com interfaces nas bordas | Separa decisão de captura, driver físico e serialização HTTP para testes sem placa |
| Frame com posse explícita e RAII | Evita vazamento e devolução dupla nos ramos de erro |
| Cliente Python pequeno e explícito | Prepara a futura tool sem acoplar voz/LLM agora |
| Pinout configurável por placa | A referência LAFVIN ESP32-S3-WROOM foi identificada durante a configuração; os defaults continuam genéricos, pois outras placas podem ter conexões diferentes |

Referências técnicas: [driver oficial de câmera da Espressif](https://github.com/espressif/esp32-camera/blob/master/README.md), [componente esp32-camera no registro](https://components.espressif.com/components/espressif/esp32-camera/versions/2.2.0/readme), [servidor HTTP do ESP-IDF para ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/protocols/esp_http_server.html).

## Configuração e validação

O [guia do firmware](../../src/hardware/camera/esp32/README.md) detalha instalação, ativação PowerShell por sessão, pinout LAFVIN, menuconfig, Wi-Fi, GPIOs e PSRAM. Pinos obrigatórios ausentes impedem a subida. PWDN/RESET podem permanecer desconectados. Padrão JPEG QVGA, qualidade 12, XCLK 20 MHz e um framebuffer DRAM; VGA exige PSRAM. Credenciais ficam no `sdkconfig` local ignorado, compiladas no firmware; não são variáveis do `.env` Python.

No terminal ESP-IDF 5.x, dentro de `src/hardware/camera/esp32/`, o fluxo inicial é `idf.py set-target esp32s3` → `idf.py menuconfig` → `idf.py build`. Nas recompilações, basta `idf.py build`, pois `set-target` reinicializa a configuração. Após sucesso, `idf.py -p COM5 flash monitor` grava e acompanha a placa; COM5 deve ser substituída pela porta USB-UART real. `idf.py -p COM5 monitor` abre somente os logs e **Ctrl+]** encerra o monitor. A placa executa o firmware independentemente do ambiente de desenvolvimento após ser gravada.

O adaptador rejeita e devolve frames anteriores ao pedido pelo timestamp. Envio síncrono precede devolução RAII. O cliente lança CameraCaptureError para transporte/contrato e ValueError para argumentos inválidos; timeout limita operações bloqueantes de socket, sem decodificar JPEG.

CTest 1/1 e cobertura 100% de linhas (12/12) e ramos (8/8) apenas do núcleo; 84 unittest aprovados. Adaptadores físicos não são cobertos. Ambiente 5.5.7 ativado, menuconfig aberto e build iniciado localmente; conclusão do build, flash e ensaio físico ainda não confirmados. Confirmar o pinout na unidade com JPEG legível, GETs consecutivos e inicialização recusada sem câmera/Wi-Fi.
