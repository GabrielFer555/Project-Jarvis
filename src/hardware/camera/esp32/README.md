# Firmware de captura ESP32-S3 / OV3660

## Dependências e ambiente Windows

Projeto C++17 com **ESP-IDF >=5.1 e <6.0**, conforme `components/camera_adapter/idf_component.yml`, e `espressif/esp32-camera` fixado em **2.2.0**. ESP-IDF 6.x não atende ao manifesto. Instale uma versão 5.x pelo instalador oficial/Espressif Installation Manager; a versão local utilizada é 5.5.7.

O ambiente precisa de Git, Python e pacotes do ESP-IDF, compilador Xtensa para ESP32-S3, CMake e Ninja. O instalador prepara essas ferramentas; o gerenciador de componentes resolve o driver da câmera na configuração. O Python do ESP-IDF é separado do Python 3.11 usado nos testes e na aplicação Jarvis. O cliente Python usa `urllib.request` da stdlib e não precisa do ESP-IDF para acessar uma placa já programada.

Abra o terminal da versão 5.x ou ative seu script em um PowerShell comum. Exemplo da instalação local; ajuste o caminho para sua máquina:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
. "C:\Espressif\tools\Microsoft.v5.5.7.PowerShell_profile.ps1"
idf.py --version
```

A política vale apenas para esse processo. Repita a ativação em cada novo terminal. A versão exibida deve ser 5.x. A partir da raiz do repositório:

```powershell
Set-Location .\src\hardware\camera\esp32
```

Confirme que está na pasta que contém o `CMakeLists.txt` do firmware, não em `C:\Windows\System32` nem na raiz do Jarvis.

## Configuração

```text
idf.py set-target esp32s3
idf.py menuconfig
```

`set-target` é para a configuração inicial ou mudança de alvo; reinicializa a configuração. Não o repita como parte de todo build. No menu, Enter edita, **S** salva no `sdkconfig` padrão e **Q** sai.

Em **Jarvis camera**, configure SSID, senha WPA2/WPA3 e os GPIOs conforme o
esquema da placa real. Nenhum pinout é presumido. Todos os pinos começam em -1;
somente PWDN e RESET podem continuar assim, se não estiverem conectados.
Pinos obrigatórios ausentes, repetidos ou inválidos abortam a inicialização.
GPIOs reservados para flash/PSRAM variam conforme a placa: confira seu esquema.

O padrão é JPEG QVGA, qualidade 12, XCLK 20 MHz e um framebuffer em DRAM.
Se a placa tiver PSRAM, habilite-a e selecione seu tipo em **Component config →
ESP PSRAM**, depois habilite **Allocate camera framebuffer in PSRAM** em
**Jarvis camera**. VGA exige essa opção. Frequência XCLK e qualidade também são
configuráveis; devem ser ajustadas e verificadas na placa.

`sdkconfig`, `sdkconfig.old`, `build/` e `managed_components/` são locais e
ignorados. Não copie credenciais para `sdkconfig.defaults` nem publique os
binários, pois a configuração de Wi-Fi é compilada no firmware.

### Referência LAFVIN ESP32-S3-WROOM

A placa apresentada na configuração local é LAFVIN N16R8 com OV3660 e duas portas USB-C. A [tabela GPIO da LAFVIN](https://super-starter-kit-for-esp32-s3-wroom.readthedocs.io/en/latest/preparation/Notes_For_GPIO.html) documenta o mapa abaixo. O [exemplo de câmera](https://super-starter-kit-for-esp32-s3-wroom.readthedocs.io/en/latest/1.C_Tutorial/25_camera_web_server.html) seleciona `CAMERA_MODEL_ESP32S3_EYE`; nesse perfil PWDN e RESET são -1. Confira o modelo/revisão antes de aplicar a outra placa; N16R8 sozinho não define as conexões da câmera.

| Campo `JARVIS_PIN_...` | GPIO |
| --- | ---: |
| PWDN / RESET | -1 / -1 |
| XCLK | 15 |
| SIOD / SIOC | 4 / 5 |
| VSYNC / HREF / PCLK | 6 / 7 / 13 |
| D0 / D1 / D2 / D3 | 11 / 9 / 8 / 10 |
| D4 / D5 / D6 / D7 | 12 / 18 / 17 / 16 |

Esses valores são configuração local, não novos defaults para todas as placas. A tabela ainda precisa de confirmação por captura física nesta unidade.

### Orientação da imagem

Em **Jarvis camera**, habilite **Flip image vertically** (`JARVIS_CAMERA_VFLIP`) se a imagem vier invertida de cima para baixo. Se ela estiver girada em 180 graus (esquerda/direita também trocadas), habilite também **Mirror image horizontally** (`JARVIS_CAMERA_HMIRROR`). Use uma foto com texto para distinguir inversão de espelhamento. As opções começam desabilitadas e são aplicadas no sensor após inicialização, antes de iniciar o servidor; não há processamento no Python.

Salve, saia e execute `idf.py build` e `idf.py -p COM5 flash monitor` (substitua a porta). Não repita `set-target`, para preservar pinos e Wi-Fi. Falha ao aplicar orientação aborta a inicialização e libera o driver. A orientação final deve ser conferida em uma nova captura física.

## Compilação, flash e monitor

```powershell
idf.py build
```

A primeira compilação pode ter mais de mil tarefas: inclui aplicação, FreeRTOS, Wi-Fi, HTTP e driver. As seguintes são incrementais. O build produz bootloader, tabela de partições e firmware em `build/`; só considere sucesso quando aparecer `Project build complete`.

Conecte um cabo USB de dados à **USB-UART** da placa LAFVIN. Consulte **Gerenciador de Dispositivos → Portas (COM e LPT)** para descobrir a porta; caso ela não apareça, confira cabo e driver USB-UART CH343 da placa. Feche Arduino Serial Monitor e outros programas que ocupem a porta. Substitua COM5 pela porta real:

```powershell
idf.py -p COM5 flash monitor
```

`flash` grava os binários e substitui o firmware anterior; `monitor` acompanha o boot. A placa passa a executar o programa ao receber energia, sem manter ESP-IDF ou Arduino IDE abertos. Para acompanhar novamente sem gravar:

```powershell
idf.py -p COM5 monitor
```

Saia com **Ctrl+]**. Após obter o IP e a mensagem de câmera pronta, em outro terminal na mesma LAN:

```powershell
curl.exe http://192.168.1.50/capture --output captura.jpg
```

Troque o IP pelo exibido no monitor e abra o JPEG. Esse comando grava o arquivo explicitamente; o cliente Python não grava automaticamente.

## Erros comuns

| Mensagem/situação | Ação |
| --- | --- |
| `idf.py` não reconhecido | Ativar o ambiente da versão 5.x no mesmo terminal em que executará os comandos. |
| Script PowerShell bloqueado | Usar a liberação com `-Scope Process` acima e carregar o script de ativação. |
| Dependência `idf >=5.1,<6.0` incompatível | Conferir `idf.py --version`; ativar 5.x, não retirar a restrição para usar 6.x. |
| `CMakeLists.txt not found` | Entrar na pasta `src/hardware/camera/esp32` com `Set-Location`, em uma linha separada de `idf.py menuconfig`. |
| Cache de build de outra versão | Executar `idf.py fullclean` na pasta do firmware antes de reconfigurar. |
| `fullclean` recusa pasta que não parece build CMake | Encerrar qualquer compilação; conferir o caminho absoluto e renomear somente a pasta `build` do firmware para um backup ainda inexistente. Reexecutar `idf.py menuconfig` e `idf.py build` para criar um build novo; preservar `sdkconfig`. |
| Porta serial ocupada | Fechar o monitor serial de outro terminal/IDE e repetir o flash na COM correta. |

O monitor mostra o IP após a conexão. Só depois de câmera e Wi-Fi prontos o
servidor disponibiliza `GET http://<IP>/capture`. Sucesso: `200 image/jpeg`;
frame ausente/vazio: `503 text/plain`. A resposta não é persistida. Cada pedido
obtém um frame posterior ao início da captura; frames antigos da fila do driver
são devolvidos e rejeitados. Não existe streaming HTTP nem tarefa de captura
periódica na aplicação. O servidor atende na LAN, sem autenticação/TLS.

O núcleo em `components/capture_core` não depende do ESP-IDF; o controller
recebe `ICamera` e `IImageResponse`. `Frame.handle` não nulo representa um
recurso adquirido, devolvido exatamente uma vez pelo lease RAII, inclusive
quando o envio retorna falha. O envio HTTP é síncrono antes da devolução.

O ambiente ESP-IDF 5.5.7 e o menuconfig foram abertos localmente, e a compilação
foi iniciada. Sua conclusão, o flash e a validação física ainda não foram
confirmados. Confirme JPEG legível, GETs consecutivos com fotos novas e
inicialização recusada sem câmera/Wi-Fi; testes em host não cobrem essa integração.

Referências: [componente oficial 2.2.0](https://components.espressif.com/components/espressif/esp32-camera/versions/2.2.0/readme),
[instalação e fluxo ESP-IDF no Windows](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/get-started/windows-setup.html),
[API HTTP ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/protocols/esp_http_server.html).
