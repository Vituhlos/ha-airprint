"""Experimental bounded HTTP adapter; loopback by default, no auto startup."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
import threading
from .escl import MAX_XML


def make_http_server(service, *, bind="127.0.0.1", port=0, wait_document=0,
                     synthetic_network=False, allowed_client=None, observe=None, rejected_settings=None):
    if allowed_client is not None:
        from .chmp import local_address
        allowed_client = local_address(allowed_client)
        bind = local_address(bind)
        if bind == allowed_client:
            raise ValueError("Client must be a different host")
    elif bind != "127.0.0.1" and not synthetic_network:
        raise ValueError("Physical LAN access requires an explicit client address")
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Invalid listener port")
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
            if (rejected_settings is not None and self.command == "POST"
                    and self.path == "/eSCL/ScanJobs" and result.status == 400):
                rejected_settings(body)
            if self.command == "GET" and self.path.endswith("/NextDocument"):
                # Real scanners take seconds. Wait outside the service lock;
                # other HTTP requests can still query or cancel the job.
                until = time.monotonic() + wait_document
                while result.status == 503 and result.retry_after and time.monotonic() < until:
                    time.sleep(0.1)
                    result = service.dispatch(self.command,self.path,body)
            if observe is not None:
                # Only request type and result; never job IDs or document content.
                operation = self.path.rsplit("/",1)[-1]
                if operation not in {"ScannerCapabilities","ScannerStatus","ScanJobs","NextDocument"}:
                    operation = "job-or-other"
                observe(self.command,operation,result.status)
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
        slots = threading.BoundedSemaphore(8)

        def verify_request(self, request, client_address):
            return allowed_client is None or client_address[0] == allowed_client

        def process_request(self, request, client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request,client_address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request,client_address)
            finally:
                self.slots.release()

        def server_close(self):
            service.close()
            super().server_close()

    return Server((bind,port),Handler)
