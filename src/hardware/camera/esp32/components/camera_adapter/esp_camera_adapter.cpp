#include "camera_adapter/esp_camera_adapter.hpp"
#include "esp_timer.h"
#include "esp_log.h"
#include "sdkconfig.h"

namespace camera {
esp_err_t EspCamera::initialize(const camera_config_t& config) {
    const esp_err_t result = esp_camera_init(&config);
    if (result != ESP_OK) {
        return result;
    }
#ifdef CONFIG_JARVIS_CAMERA_VFLIP
    constexpr bool flip_vertical = true;
#else
    constexpr bool flip_vertical = false;
#endif
#ifdef CONFIG_JARVIS_CAMERA_HMIRROR
    constexpr bool mirror_horizontal = true;
#else
    constexpr bool mirror_horizontal = false;
#endif
    if (!flip_vertical && !mirror_horizontal) {
        return ESP_OK;
    }
    sensor_t* sensor = esp_camera_sensor_get();
    const bool orientation_ok = sensor != nullptr &&
        (!flip_vertical || (sensor->set_vflip != nullptr && sensor->set_vflip(sensor, 1) == 0)) &&
        (!mirror_horizontal || (sensor->set_hmirror != nullptr && sensor->set_hmirror(sensor, 1) == 0));
    if (!orientation_ok) {
        ESP_LOGE("camera", "Failed to configure image orientation");
        esp_camera_deinit();
        return ESP_FAIL;
    }
    return ESP_OK;
}

Frame EspCamera::acquire() {
    // A single-buffer driver can still have a pre-request frame queued.
    // Reject it by its monotonic timestamp; never serve it as a fresh photo.
    const auto requested_at = esp_timer_get_time();
    for (int attempt = 0; attempt < 3; ++attempt) {
        camera_fb_t* frame = esp_camera_fb_get();
        if (frame == nullptr) {
            return {nullptr, 0, nullptr};
        }
        const auto captured_at = static_cast<std::int64_t>(frame->timestamp.tv_sec)
                                 * 1000000 + frame->timestamp.tv_usec;
        if (captured_at >= requested_at && frame->format == PIXFORMAT_JPEG) {
            return {frame->buf, frame->len, frame};
        }
        esp_camera_fb_return(frame);
    }
    return {nullptr, 0, nullptr};
}

void EspCamera::release(Frame frame) noexcept {
    esp_camera_fb_return(static_cast<camera_fb_t*>(frame.handle));
}
}  // namespace camera
