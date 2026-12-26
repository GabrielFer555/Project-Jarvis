#include "bootstrap.hpp"

#include <cstring>
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

namespace {
constexpr EventBits_t connected = BIT0;
EventGroupHandle_t wifi_events;

void wifi_event(void*, esp_event_base_t base, int32_t event, void* data) {
    if (base == WIFI_EVENT && event == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && event == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(wifi_events, connected);
        esp_wifi_connect();
    } else if (base == IP_EVENT && event == IP_EVENT_STA_GOT_IP) {
        const auto* ip = static_cast<ip_event_got_ip_t*>(data);
        ESP_LOGI("wifi", "Camera IP: " IPSTR, IP2STR(&ip->ip_info.ip));
        xEventGroupSetBits(wifi_events, connected);
    }
}
}  // namespace

esp_err_t connect_wifi() {
    const char* ssid = CONFIG_JARVIS_WIFI_SSID;
    const char* password = CONFIG_JARVIS_WIFI_PASSWORD;
    if (std::strlen(ssid) == 0 || std::strlen(ssid) > 32 ||
        std::strlen(password) < 8 || std::strlen(password) > 63) {
        ESP_LOGE("wifi", "Configure SSID and WPA2/WPA3 password in menuconfig");
        return ESP_ERR_INVALID_ARG;
    }
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    if (esp_netif_create_default_wifi_sta() == nullptr) {
        return ESP_ERR_NO_MEM;
    }
    wifi_events = xEventGroupCreate();
    if (wifi_events == nullptr) {
        return ESP_ERR_NO_MEM;
    }
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event, nullptr));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_event, nullptr));
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    wifi_config_t config{};
    std::memcpy(config.sta.ssid, ssid, std::strlen(ssid));
    std::memcpy(config.sta.password, password, std::strlen(password));
    config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &config));
    ESP_ERROR_CHECK(esp_wifi_start());
    const auto bits = xEventGroupWaitBits(wifi_events, connected, pdFALSE, pdFALSE,
                                        pdMS_TO_TICKS(CONFIG_JARVIS_WIFI_TIMEOUT_SECONDS * 1000));
    if ((bits & connected) == 0) {
        ESP_LOGE("wifi", "Wi-Fi startup timed out; HTTP server not started");
        return ESP_ERR_TIMEOUT;
    }
    return ESP_OK;
}
