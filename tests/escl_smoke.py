"""Actual HTTP roundtrip, only in a disposable loopback network."""
import http.client
import threading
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
                code,headers,body=request("GET",job+"/NextDocument")
                self.assertEqual((code,headers["Content-Type"],body),(200,"image/jpeg",JPEG))
                self.assertEqual(headers["Cache-Control"],"no-store")
                self.assertEqual(request("GET",job+"/NextDocument")[0],404)
                self.assertEqual(request("DELETE",job)[0],200)
            finally:
                server.shutdown()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
