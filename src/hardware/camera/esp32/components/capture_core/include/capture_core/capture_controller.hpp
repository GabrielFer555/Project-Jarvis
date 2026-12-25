#pragma once

#include <cstddef>
#include <cstdint>

namespace camera {

// The camera owns storage; the controller borrows it until release().
struct Frame {
    const std::uint8_t* data;
    std::size_t size;
    void* handle;
};

class ICamera {
public:
    virtual ~ICamera() = default;
    virtual Frame acquire() = 0;
    virtual void release(Frame frame) noexcept = 0;
};

class IImageResponse {
public:
    virtual ~IImageResponse() = default;
    virtual bool send_jpeg(const std::uint8_t* data, std::size_t size) = 0;
    virtual bool send_unavailable() = 0;
};

class CaptureController {
public:
    explicit CaptureController(ICamera& camera) : camera_(camera) {}
    bool capture(IImageResponse& response);

private:
    ICamera& camera_;
};

}  // namespace camera
