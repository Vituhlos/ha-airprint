"""No device or real sockets: verify explicit client gate and bounded listener."""
import unittest
import threading
import xml.etree.ElementTree as ET
from airprint.scanner.escl import SCAN, PWG
from tests.test_escl import SETTINGS
from tests.virtual_lab.fixture import JPEG
from unittest.mock import patch
from airprint.scanner.escl import EsclService
from airprint.scanner.http_adapter import make_http_server


class MacLabTests(unittest.TestCase):
    def test_explicit_client_gate(self):
        service=EsclService(lambda cancel: None)
        with patch("socketserver.socket.socket"), patch("socketserver.TCPServer.server_bind"), patch("socketserver.TCPServer.server_activate"):
            with make_http_server(service,bind="192.168.1.50",port=18765,
                                  allowed_client="192.168.1.51") as server:
                self.assertTrue(server.verify_request(None,("192.168.1.51",1234)))
                self.assertFalse(server.verify_request(None,("192.168.1.52",1234)))
                self.assertFalse(server.verify_request(None,("127.0.0.1",1234)))

    def test_job_status_lifecycle(self):
        release=threading.Event()
        service=EsclService(lambda cancel: (release.wait(2),JPEG)[1],report_jobs=True)
        self.addCleanup(service.close)
        self.addCleanup(release.set)
        job=service.dispatch("POST","/eSCL/ScanJobs",SETTINGS)
        self.assertEqual(job.status,201)
        def status():
            root=ET.fromstring(service.dispatch("GET","/eSCL/ScannerStatus").body)
            return root.find(f"{{{SCAN}}}Jobs/{{{SCAN}}}JobInfo")
        self.assertEqual(status().findtext(f"{{{PWG}}}JobUri"),job.location)
        self.assertEqual(status().findtext(f"{{{PWG}}}ImagesToTransfer"),"0")
        release.set()
        self.assertTrue(service.job["done"].wait(2))
        self.assertEqual(status().findtext(f"{{{PWG}}}ImagesToTransfer"),"1")
        self.assertEqual(service.dispatch("GET",job.location+"/NextDocument").body,JPEG)
        self.assertEqual(status().findtext(f"{{{PWG}}}JobState"),"Completed")
        self.assertEqual(status().findtext(f"{{{PWG}}}ImagesToTransfer"),"0")

    def test_invalid_scope(self):
        for bind,client in (("0.0.0.0","192.168.1.51"),("192.168.1.50","8.8.8.8"),
                            ("192.168.1.50","192.168.1.50")):
            with self.assertRaises(ValueError):
                make_http_server(EsclService(lambda cancel: None),bind=bind,allowed_client=client)


if __name__=="__main__":
    unittest.main()
