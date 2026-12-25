import sys
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hardware.camera.client import CameraCaptureError, capture_jpeg


class CameraClientTests(unittest.TestCase):
    def response(self, status=200, mime="image/jpeg", body=b"\xff\xd8\xff\xd9"):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = status
        response.headers = Message()
        response.headers["Content-Type"] = mime
        response.read.return_value = body
        return response

    @patch("hardware.camera.client.urlopen")
    def test_receives_bytes_and_requests_capture(self, transport):
        response = self.response(mime="image/jpeg; charset=binary")
        transport.return_value = response
        self.assertEqual(capture_jpeg("http://camera/old?x=1", 2), b"\xff\xd8\xff\xd9")
        request = transport.call_args.args[0]
        self.assertEqual(request.full_url, "http://camera/capture")
        self.assertEqual(request.method, "GET")
        self.assertEqual(transport.call_args.kwargs, {"timeout": 2})
        response.__exit__.assert_called_once()

    @patch("hardware.camera.client.urlopen")
    def test_rejects_invalid_contract(self, transport):
        for options in ({"status": 204}, {"mime": "text/plain"}, {"body": b""}):
            with self.subTest(options=options):
                transport.return_value = self.response(**options)
                with self.assertRaises(CameraCaptureError):
                    capture_jpeg("http://camera")

    @patch("hardware.camera.client.urlopen")
    def test_network_and_http_errors(self, transport):
        for error in (TimeoutError(), URLError(TimeoutError()), URLError("offline"),
                      HTTPError("http://camera/capture", 503, "Unavailable", {}, None)):
            with self.subTest(error=type(error).__name__):
                transport.side_effect = error
                with self.assertRaises(CameraCaptureError):
                    capture_jpeg("http://camera")

    @patch("hardware.camera.client.urlopen")
    def test_read_failure_closes_response(self, transport):
        response = self.response()
        response.read.side_effect = OSError("connection lost")
        transport.return_value = response
        with self.assertRaises(CameraCaptureError):
            capture_jpeg("http://camera")
        response.__exit__.assert_called_once()

    @patch("hardware.camera.client.urlopen")
    def test_invalid_arguments_do_not_open_network(self, transport):
        for url, timeout in (("file:///tmp/photo", 5), ("http://camera", 0),
                             ("http://camera", float("inf"))):
            with self.assertRaises(ValueError):
                capture_jpeg(url, timeout)
        transport.assert_not_called()
