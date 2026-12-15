"""Experimental bounded HTTP adapter; loopback by default, no auto startup."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
from .escl import MAX_XML


def make_http_server(service, *, bind="127.0.0.1", wait_document=0, synthetic_network=False):
    if bind != "127.0.0.1" and not synthetic_network:
        raise ValueError("Physical scanning is restricted to loopback in this milestone")
    if not 0 <= wait_document <= 50:
        raise ValueError("Invalid document wait")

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
            if self.command == "GET" and self.path.endswith("/NextDocument"):
                # Real scanners take seconds. Wait outside the service lock;
                # other HTTP requests can still query or cancel the job.
                until = time.monotonic() + wait_document
                while result.status == 503 and result.retry_after and time.monotonic() < until:
                    time.sleep(0.1)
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
