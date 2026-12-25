#pragma once

#include "capture_core/capture_controller.hpp"
#include "esp_http_server.h"

namespace camera {
class HttpImageResponse final : public IImageResponse {
public:
    explicit HttpImageResponse(httpd_req_t* request) : request_(request) {}
    bool send_jpeg(const std::uint8_t* data, std::size_t size) override;
    bool send_unavailable() override;

private:
    httpd_req_t* request_;
};
}  // namespace camera
