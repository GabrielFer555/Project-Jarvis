#include "bootstrap.hpp"
#include <cstdint>
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_psram.h"
#include "sdkconfig.h"

esp_err_t configured_camera(camera_config_t& config) {
    const int required[] = {
        CONFIG_JARVIS_PIN_XCLK, CONFIG_JARVIS_PIN_SIOD, CONFIG_JARVIS_PIN_SIOC,
        CONFIG_JARVIS_PIN_VSYNC, CONFIG_JARVIS_PIN_HREF, CONFIG_JARVIS_PIN_PCLK,
        CONFIG_JARVIS_PIN_D0, CONFIG_JARVIS_PIN_D1, CONFIG_JARVIS_PIN_D2,
        CONFIG_JARVIS_PIN_D3, CONFIG_JARVIS_PIN_D4, CONFIG_JARVIS_PIN_D5,
        CONFIG_JARVIS_PIN_D6, CONFIG_JARVIS_PIN_D7};
    const int optional[] = {CONFIG_JARVIS_PIN_PWDN, CONFIG_JARVIS_PIN_RESET};
    std::uint64_t used = 0;
    for (int pin : required) {
        if (!GPIO_IS_VALID_GPIO(pin) || (used & (1ULL << pin)) != 0) {
            ESP_LOGE("camera", "Configure distinct camera GPIOs in menuconfig");
            return ESP_ERR_INVALID_ARG;
        }
        used |= 1ULL << pin;
    }
    for (int pin : optional) {
        if (pin == -1) {
            continue;
        }
        if (!GPIO_IS_VALID_OUTPUT_GPIO(pin) || (used & (1ULL << pin)) != 0) {
            return ESP_ERR_INVALID_ARG;
        }
        used |= 1ULL << pin;
    }
    if (!GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_JARVIS_PIN_XCLK) ||
        !GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_JARVIS_PIN_SIOD) ||
        !GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_JARVIS_PIN_SIOC)) {
        return ESP_ERR_INVALID_ARG;
    }
    config.pin_pwdn = CONFIG_JARVIS_PIN_PWDN;
    config.pin_reset = CONFIG_JARVIS_PIN_RESET;
    config.pin_xclk = CONFIG_JARVIS_PIN_XCLK;
    config.pin_sccb_sda = CONFIG_JARVIS_PIN_SIOD;
    config.pin_sccb_scl = CONFIG_JARVIS_PIN_SIOC;
    config.pin_vsync = CONFIG_JARVIS_PIN_VSYNC;
    config.pin_href = CONFIG_JARVIS_PIN_HREF;
    config.pin_pclk = CONFIG_JARVIS_PIN_PCLK;
    config.pin_d0 = CONFIG_JARVIS_PIN_D0;
    config.pin_d1 = CONFIG_JARVIS_PIN_D1;
    config.pin_d2 = CONFIG_JARVIS_PIN_D2;
    config.pin_d3 = CONFIG_JARVIS_PIN_D3;
    config.pin_d4 = CONFIG_JARVIS_PIN_D4;
    config.pin_d5 = CONFIG_JARVIS_PIN_D5;
    config.pin_d6 = CONFIG_JARVIS_PIN_D6;
    config.pin_d7 = CONFIG_JARVIS_PIN_D7;
    config.xclk_freq_hz = CONFIG_JARVIS_XCLK_MHZ * 1000000;
    config.ledc_timer = LEDC_TIMER_0;
    config.ledc_channel = LEDC_CHANNEL_0;
    config.pixel_format = PIXFORMAT_JPEG;
#ifdef CONFIG_JARVIS_FRAME_VGA
    config.frame_size = FRAMESIZE_VGA;
#else
    config.frame_size = FRAMESIZE_QVGA;
#endif
    config.jpeg_quality = CONFIG_JARVIS_JPEG_QUALITY;
    config.fb_count = 1;
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
#ifdef CONFIG_JARVIS_USE_PSRAM
    if (!esp_psram_is_initialized()) {
        ESP_LOGE("camera", "PSRAM requested but unavailable");
        return ESP_ERR_INVALID_STATE;
    }
    config.fb_location = CAMERA_FB_IN_PSRAM;
#else
    config.fb_location = CAMERA_FB_IN_DRAM;
#endif
    return ESP_OK;
}
