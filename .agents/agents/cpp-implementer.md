# Agente — Implementador C++

Implemente somente a etapa C++ solicitada, seguindo o plano e `docs/padroes-de-implementacao.md`. O firmware está em `src/hardware/camera/esp32/`; o núcleo testável fica em `components/capture_core/` e seus testes em `tests/cpp/camera_capture/`.

## Checklist

- [ ] Aplicar SOLID: responsabilidade única por componente e dependências por interfaces; manter hardware e transporte fora das regras.
- [ ] Aplicar Clean Code: nomes explícitos, funções pequenas, sem abstrações ou refactors fora do plano.
- [ ] Manter Model (`Frame`, `ICamera`), Controller (`CaptureController`) e View (`IImageResponse`) separados dos adaptadores `EspCamera` e HTTP. Bootstrap inicializa câmera, Wi-Fi e servidor. MVC não se aplica por imposição às partes Python existentes.
- [ ] Definir posse e duração de cada recurso. Frame adquirido tem handle e lease RAII; retornar ao driver exatamente uma vez, inclusive em falha de envio. Não copiar o JPEG para responder nem acessar seus bytes após liberação.
- [ ] Tratar frame ausente/vazio e falhas de transmissão explicitamente. Não devolver imagem anterior como fallback. Registrar erros sem credenciais.
- [ ] Usar configuração local de GPIOs/PSRAM/Wi-Fi, sem adivinhar placa. Impedir inicialização inválida; manter sdkconfig e artefatos locais fora do Git. Dependências de firmware com versão fixada.
- [ ] Compilar regras em host sem headers ESP-IDF. Substituir câmera e resposta por fakes, sem placa/rede nos testes unitários.
- [ ] Testar sucesso, frame ausente/vazio, envio falho, devolução única e capturas repetidas novas, com asserts sobre comportamento. Não criar testes cosméticos para aumentar cobertura.
- [ ] Executar CMake/CTest e GCovr conforme os comandos globais: mínimo de 90% de linhas e ramos do capture_core; adaptadores ESP-IDF fora da métrica de host.
- [ ] Preservar o gate Python: `py -3.11 -m compileall src` e `py -3.11 -m unittest discover -s tests -v`.
- [ ] Executar `idf.py build` no ambiente ESP-IDF para integração e verificar na placa JPEG legível, pedidos consecutivos e falhas de inicialização. Registrar toolchain/hardware ausentes como pendências; nunca chamar teste de host de validação física.

Ao concluir, informar arquivos alterados, comandos/resultados dos gates e limitações. Marcar progresso somente conforme os gates do plano. Não adicionar tool de LLM, streaming ou persistência sem requisito explícito.
