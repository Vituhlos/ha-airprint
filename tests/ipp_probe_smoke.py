"""Read-only IPP request validation and loopback HTTP simulation."""
import importlib.util
from pathlib import Path
import struct
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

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
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                requests.append(self.rfile.read(int(self.headers["Content-Length"])))
                payload, kind = {
                    "/good": (RESPONSE, "application/ipp"),
                    "/html": (b"<html>not IPP</html>", "text/html"),
                    "/empty": (RESPONSE[:8]+b"\x03", "application/ipp"),
                    "/wrong-id": (struct.pack(">BBHI",1,1,0,9)+STATE, "application/ipp"),
                    "/error": (struct.pack(">BBHI",1,1,0x0400,1)+STATE, "application/ipp"),
                }[self.path]
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"ipp://127.0.0.1:{server.server_port}"
                self.assertTrue(ipp.check(base+"/good"))
                for path in ("/html","/empty","/wrong-id","/error"):
                    self.assertFalse(ipp.check(base+path))
                self.assertTrue(all(request[2:4] == b"\x00\x0b" for request in requests))
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main(verbosity=2)
