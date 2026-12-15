"""Read-only IPP request validation and loopback HTTP simulation."""
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("ipp_probe", Path(__file__).resolve().parents[1] / "airprint/ipp-probe.py")
ipp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ipp)
STATE = b"\x04\x23\x00\x0dprinter-state\x00\x04\x00\x00\x00\x03\x03"
RESPONSE = struct.pack(">BBHI", 1, 1, 0, 1) + STATE


class ProbeTests(unittest.TestCase):
    def test_request_is_get_attributes(self):
        body = ipp.request_body("ipp://192.0.2.10/ipp/print")
        self.assertEqual(struct.unpack(">BBHI", body[:8]), (1, 1, 11, 1))

    def test_endpoint(self):
        self.assertEqual(ipp.endpoint("ipps://192.0.2.10:8631/custom"), ("192.0.2.10", 8631, True, "/custom"))
        for uri in ("socket://192.0.2.10", "ipp://x:9100/a", "ipp://x:515/a", "ipp://x:0/a", "ipp://user:pass@x/a", "ipp://x/a\n"):
            with self.assertRaises(ValueError):
                ipp.endpoint(uri)

    def test_attributes(self):
        self.assertTrue(ipp.valid_attributes(STATE))
        for value in (b"\x03", STATE[:-1], STATE+b"x", STATE[:-2]+b"\x09\x03", b"\x04\x23\xff\xff"):
            self.assertFalse(ipp.valid_attributes(value))

    def test_http_exchange(self):
        from unittest.mock import patch, Mock
        for payload, kind, expected in (
            (RESPONSE, "application/ipp", True),
            (b"<html>not IPP</html>", "text/html", False),
            (RESPONSE[:8]+bytes([3]), "application/ipp", False),
            (struct.pack(">BBHI",1,1,0,9)+STATE, "application/ipp", False),
            (struct.pack(">BBHI",1,1,0x0400,1)+STATE, "application/ipp", False),
        ):
            with self.subTest(payload=payload), patch.object(ipp.http.client, "HTTPConnection") as factory:
                connection = factory.return_value
                response = Mock(status=200)
                response.getheader.return_value = kind
                response.read.return_value = payload
                connection.getresponse.return_value = response
                self.assertEqual(ipp.check("ipp://192.0.2.10/custom"), expected)
                self.assertEqual(connection.request.call_args.kwargs["body"][2:4], bytes([0,11]))
                connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
