"""Actual HTTP roundtrip, only in a disposable loopback network."""
import http.client
import threading
import time
import unittest
from tests.test_escl import SETTINGS
from tests.virtual_lab.fixture import JPEG
from tests.virtual_lab.escl_http import make_server


class EsclSmoke(unittest.TestCase):
    def test_http_lifecycle(self):
        with make_server() as server:
            self.assertEqual(server.server_address[0],"127.0.0.1")
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def request(method,path,body=None,headers=None):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                try:
                    connection.request(method,path,body=body,headers=headers or {})
                    response=connection.getresponse()
                    return response.status,dict(response.getheaders()),response.read()
                finally:
                    connection.close()
            try:
                self.assertEqual(request("GET","/eSCL/ScannerCapabilities")[0],200)
                self.assertEqual(request("POST","/eSCL/ScanJobs",SETTINGS)[0],415)
                self.assertEqual(request("POST","/eSCL/ScanJobs",b"x"*16385,{"Content-Type":"text/xml"})[0],413)
                code,headers,_=request("POST","/eSCL/ScanJobs",SETTINGS,{"Content-Type":"text/xml"})
                self.assertEqual(code,201)
                job=headers["Location"]
                for _ in range(50):
                    code,headers,body=request("GET",job+"/NextDocument")
                    if code != 503:
                        break
                    self.assertEqual(headers["Retry-After"],"1")
                    time.sleep(0.02)
                self.assertEqual((code,headers["Content-Type"],body),(200,"image/jpeg",JPEG))
                self.assertEqual(headers["Cache-Control"],"no-store")
                self.assertEqual(request("GET",job+"/NextDocument")[0],404)
                self.assertEqual(request("DELETE",job)[0],200)
            finally:
                server.shutdown()
                thread.join(timeout=3)


    def test_http_status_and_cancel_during_capture(self):
        entered = threading.Event()
        release = threading.Event()
        observed_cancel = threading.Event()
        def capture(cancel):
            entered.set()
            release.wait(5)
            if cancel.is_set():
                observed_cancel.set()
            return JPEG

        with make_server(capture) as server:
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def request(method,path,body=None):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
                try:
                    connection.request(method,path,body=body,
                                       headers={"Content-Type":"text/xml"} if body else {})
                    response=connection.getresponse()
                    return response.status,dict(response.getheaders()),response.read()
                finally:
                    connection.close()
            try:
                code, headers, _ = request("POST","/eSCL/ScanJobs",SETTINGS)
                self.assertEqual(code,201)
                job=headers["Location"]
                self.assertTrue(entered.wait(1))
                self.assertIn(b"Processing",request("GET","/eSCL/ScannerStatus")[2])
                code, headers, _ = request("GET",job+"/NextDocument")
                self.assertEqual((code,headers["Retry-After"]),(503,"1"))
                self.assertEqual(request("DELETE",job)[0],200)
                self.assertEqual(request("POST","/eSCL/ScanJobs",SETTINGS)[0],503)
                release.set()
                self.assertTrue(observed_cancel.wait(1))
                self.assertEqual(request("GET",job+"/NextDocument")[0],404)
                for _ in range(50):
                    if b"Idle" in request("GET","/eSCL/ScannerStatus")[2]:
                        break
                    time.sleep(0.02)
                else:
                    self.fail("Cancelled worker did not release scanner")
            finally:
                release.set()
                server.shutdown()
                thread.join(timeout=3)


    def test_wait_for_document_does_not_block_status(self):
        from airprint.scanner.escl import EsclService
        from airprint.scanner.http_adapter import make_http_server
        entered=threading.Event()
        release=threading.Event()
        requested=threading.Event()
        responses=[]
        def capture(cancel):
            entered.set()
            release.wait(3)
            return JPEG
        service=EsclService(capture)
        with make_http_server(service,wait_document=2) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def request(method,path,body=None):
                connection=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                try:
                    connection.request(method,path,body=body,
                                       headers={"Content-Type":"text/xml"} if body else {})
                    response=connection.getresponse()
                    return response.status,dict(response.getheaders()),response.read()
                finally:
                    connection.close()
            def fetch(job):
                requested.set()
                responses.append(request("GET",job+"/NextDocument"))
            reader=None
            try:
                code,headers,_=request("POST","/eSCL/ScanJobs",SETTINGS)
                self.assertEqual(code,201)
                self.assertTrue(entered.wait(1))
                reader=threading.Thread(target=fetch,args=(headers["Location"],))
                reader.start()
                self.assertTrue(requested.wait(1))
                self.assertIn(b"Processing",request("GET","/eSCL/ScannerStatus")[2])
                release.set()
                reader.join(3)
                self.assertFalse(reader.is_alive())
                self.assertEqual((responses[0][0],responses[0][2]),(200,JPEG))
            finally:
                release.set()
                if reader:
                    reader.join(3)
                server.shutdown()
                thread.join(3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
