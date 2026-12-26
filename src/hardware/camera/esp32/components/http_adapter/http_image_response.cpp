#include "http_adapter/http_image_response.hpp"

namespace camera {
bool HttpImageResponse::send_jpeg(const std::uint8_t* data, std::size_t size) {
    if (httpd_resp_set_status(request_, "200 OK") != ESP_OK ||
        httpd_resp_set_type(request_, "image/jpeg") != ESP_OK ||
        httpd_resp_set_hdr(request_, "Cache-Control", "no-store") != ESP_OK) {
        return false;
    }
    return httpd_resp_send(request_, reinterpret_cast<const char*>(data), size) == ESP_OK;
}

bool HttpImageResponse::send_unavailable() {
    if (httpd_resp_set_status(request_, "503 Service Unavailable") != ESP_OK ||
        httpd_resp_set_type(request_, "text/plain") != ESP_OK) {
        return false;
    }
    return httpd_resp_send(request_, "Capture unavailable", HTTPD_RESP_USE_STRLEN) == ESP_OK;
}
}  // namespace camera
