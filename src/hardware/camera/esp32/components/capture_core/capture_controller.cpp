#include "capture_core/capture_controller.hpp"

namespace camera {
namespace {
class FrameLease {
public:
    FrameLease(ICamera& camera, Frame frame) : camera_(camera), frame_(frame) {}
    ~FrameLease() {
        if (frame_.handle != nullptr) {
            camera_.release(frame_);
        }
    }
    FrameLease(const FrameLease&) = delete;
    FrameLease& operator=(const FrameLease&) = delete;

private:
    ICamera& camera_;
    Frame frame_;
};
}  // namespace

bool CaptureController::capture(IImageResponse& response) {
    const Frame frame = camera_.acquire();
    const FrameLease lease(camera_, frame);
    if (frame.handle == nullptr || frame.data == nullptr || frame.size == 0) {
        return response.send_unavailable();
    }
    return response.send_jpeg(frame.data, frame.size);
}
}  // namespace camera
