#pragma once

#include "esp_camera.h"
#include "esp_err.h"

esp_err_t configured_camera(camera_config_t& config);
esp_err_t connect_wifi();
