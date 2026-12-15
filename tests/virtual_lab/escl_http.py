"""Disposable loopback HTTP adapter for the virtual eSCL service."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from airprint.scanner.escl import EsclService, MAX_XML, Profile
from airprint.scanner import protocol
from tests.virtual_lab.device import VirtualScanner


def make_server(capture_override=None, *, profile=Profile(), bind="127.0.0.1"):
    def capture(cancel):
        scanner = VirtualScanner()
        image = protocol.scan(scanner.exchange, protocol.ScanSettings(300), job_id="00000042", cancelled=cancel.is_set, sleep=lambda _: None)
        assert not scanner.job and not scanner.session
        return image

    service = EsclService(capture_override or capture,profile=profile)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def log_message(self, *args):
            pass

        def handle_request(self):
            # Reject ambiguous framing, chunked input and oversized requests.
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[])) > 1:
                self.send_error(400)
                return
            raw = self.headers.get("Content-Length","0")
            if not raw.isascii() or not raw.isdecimal() or len(raw)>6:
                self.send_error(400)
                return
            size = int(raw)
            if size > MAX_XML:
                self.send_error(413)
                return
            if self.command == "POST" and self.headers.get_content_type() not in ("text/xml","application/xml"):
                self.send_error(415)
                return
            body = self.rfile.read(size)
            if len(body) != size:
                self.send_error(400)
                return
            result = service.dispatch(self.command,self.path,body)
            self.send_response(result.status)
            self.send_header("Content-Type",result.content_type)
            self.send_header("Content-Length",str(len(result.body)))
            self.send_header("Cache-Control","no-store")
            if result.location:
                self.send_header("Location",result.location)
            if result.retry_after is not None:
                self.send_header('Retry-After',str(result.retry_after))
            self.end_headers()
            self.wfile.write(result.body)

        do_GET = do_POST = do_DELETE = handle_request

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        def server_close(self):
            service.close()
            super().server_close()

    return Server((bind,0),Handler)
