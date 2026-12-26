idf_component_register(SRCS "app_main.cpp" "camera_config.cpp" "wifi_station.cpp"
                       INCLUDE_DIRS "."
                       REQUIRES camera_adapter http_adapter esp_wifi esp_event esp_netif
                                nvs_flash driver esp_psram)
