#pragma once

#include "capture_core/capture_controller.hpp"
#include "esp_camera.h"

namespace camera {
class EspCamera final : public ICamera {
public:
    esp_err_t initialize(const camera_config_t& config);
    Frame acquire() override;
    void release(Frame frame) noexcept override;
};
}  // namespace camera
