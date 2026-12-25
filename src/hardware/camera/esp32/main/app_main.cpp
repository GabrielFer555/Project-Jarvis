#include "bootstrap.hpp"
#include "camera_adapter/esp_camera_adapter.hpp"
#include "http_adapter/http_image_response.hpp"
#include "esp_log.h"

namespace {
camera::EspCamera device;
camera::CaptureController controller(device);

esp_err_t capture_handler(httpd_req_t* request) {
    camera::HttpImageResponse response(request);
    if (!controller.capture(response)) {
        ESP_LOGW("capture", "HTTP response transmission failed");
        return ESP_FAIL;
    }
    return ESP_OK;
}
}  // namespace

extern "C" void app_main() {
    camera_config_t config{};
    ESP_ERROR_CHECK(configured_camera(config));
    ESP_ERROR_CHECK(device.initialize(config));
    ESP_ERROR_CHECK(connect_wifi());

    httpd_handle_t server = nullptr;
    httpd_config_t http_config = HTTPD_DEFAULT_CONFIG();
    ESP_ERROR_CHECK(httpd_start(&server, &http_config));
    httpd_uri_t route{};
    route.uri = "/capture";
    route.method = HTTP_GET;
    route.handler = capture_handler;
    ESP_ERROR_CHECK(httpd_register_uri_handler(server, &route));
    ESP_LOGI("capture", "Camera ready: GET /capture");
}
