"""Receive an on-demand JPEG from the ESP32 without persisting it."""

import math
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen


class CameraCaptureError(RuntimeError):
    """The camera request failed or violated the capture HTTP contract."""


def capture_jpeg(base_url: str, timeout_seconds: float = 5.0) -> bytes:
    """GET /capture and return its bytes, or raise CameraCaptureError.

    The caller supplies the device's HTTP(S) origin. The timeout applies to
    blocking socket operations. MIME and a nonempty body are checked; this
    function does not decode or validate the image's JPEG bitstream.
    Invalid URL or timeout arguments raise ValueError.
    """
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("Camera timeout must be finite and greater than zero")
    origin = urlsplit(base_url)
    if origin.scheme not in ("http", "https") or not origin.hostname:
        raise ValueError("Camera base_url must be an HTTP(S) device URL")
    url = urlunsplit((origin.scheme, origin.netloc, "/capture", "", ""))
    request = Request(url, headers={"Accept": "image/jpeg"}, method="GET")
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            if response.status != 200:
                raise CameraCaptureError(
                    f"Camera returned HTTP {response.status}; expected 200"
                )
            content_type = response.headers.get_content_type()
            if content_type != "image/jpeg":
                raise CameraCaptureError(
                    f"Camera returned Content-Type {content_type!r}; expected image/jpeg"
                )
            image = response.read()
            if not image:
                raise CameraCaptureError("Camera returned an empty JPEG body")
            return image
    except HTTPError as exc:
        exc.close()
        raise CameraCaptureError(f"Camera returned HTTP {exc.code}") from exc
    except TimeoutError as exc:
        raise CameraCaptureError("Camera capture timed out") from exc
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise CameraCaptureError("Camera capture timed out") from exc
        raise CameraCaptureError(f"Camera connection failed: {exc.reason}") from exc
    except (OSError, HTTPException) as exc:
        raise CameraCaptureError(f"Camera response could not be received: {exc}") from exc
