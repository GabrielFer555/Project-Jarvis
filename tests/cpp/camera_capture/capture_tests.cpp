#include "capture_core/capture_controller.hpp"
#include <cstdlib>
#include <iostream>

void check(bool value) {
    if (!value) { std::cerr << "Capture contract failed\n"; std::exit(1); }
}
struct FakeCamera : camera::ICamera {
    unsigned char bytes[2]{0xff, 0xd8};
    camera::Frame frame{bytes, 2, this};
    int acquired = 0;
    int released = 0;
    camera::Frame acquire() override { ++acquired; return frame; }
    void release(camera::Frame value) noexcept override {
        check(value.handle == this); ++released;
    }
};
struct FakeResponse : camera::IImageResponse {
    FakeCamera& camera;
    bool success;
    int images = 0;
    int errors = 0;
    FakeResponse(FakeCamera& value, bool ok) : camera(value), success(ok) {}
    bool send_jpeg(const std::uint8_t* data, std::size_t size) override {
        check(data == camera.bytes && size == 2);
        check(camera.released == camera.acquired - 1);
        ++images; return success;
    }
    bool send_unavailable() override { ++errors; return success; }
};
int main() {
    for (bool success : {false, true}) {
        FakeCamera camera;
        FakeResponse response(camera, success);
        camera::CaptureController controller(camera);
        for (int count = 1; count <= 2; ++count) {
            check(controller.capture(response) == success);
            check(camera.acquired == count && camera.released == count);
            check(response.images == count && response.errors == 0);
        }
    }
    for (int invalid = 0; invalid < 3; ++invalid) {
        FakeCamera camera;
        if (invalid == 0) camera.frame = {nullptr, 0, nullptr};
        if (invalid == 1) camera.frame.data = nullptr;
        if (invalid == 2) camera.frame.size = 0;
        FakeResponse response(camera, true);
        camera::CaptureController controller(camera);
        check(controller.capture(response));
        check(response.images == 0 && response.errors == 1);
        check(camera.acquired == 1 && camera.released == (invalid == 0 ? 0 : 1));
    }
}
