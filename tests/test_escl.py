"""Offline eSCL service tests; no sockets or actual scanner."""
import hashlib
import unittest
import xml.etree.ElementTree as ET
from airprint.scanner import escl as e
from tests.virtual_lab.fixture import JPEG

SETTINGS = f"""<scan:ScanSettings xmlns:scan="{e.SCAN}" xmlns:pwg="{e.PWG}">
<pwg:Version>2.0</pwg:Version>
<pwg:InputSource>Platen</pwg:InputSource>
<pwg:ScanRegions><pwg:ScanRegion>
<pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
<pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset>
<pwg:Width>128</pwg:Width><pwg:Height>128</pwg:Height>
</pwg:ScanRegion></pwg:ScanRegions>
<scan:ColorMode>RGB24</scan:ColorMode>
<pwg:DocumentFormat>image/jpeg</pwg:DocumentFormat>
<scan:XResolution>300</scan:XResolution><scan:YResolution>300</scan:YResolution>
</scan:ScanSettings>""".encode()


class EsclTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.service = e.EsclService(lambda cancel: JPEG,clock=lambda:self.now)
        self.addCleanup(self.service.close)

    def start(self):
        result = self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS)
        self.assertEqual(result.status,201)
        self.assertTrue(self.service.job["done"].wait(2))
        return result.location

    def state(self):
        response = self.service.dispatch("GET","/eSCL/ScannerStatus")
        return ET.fromstring(response.body).findtext(e.tag(e.PWG,"State"))

    def test_capabilities(self):
        result = self.service.dispatch("GET","/eSCL/ScannerCapabilities")
        self.assertEqual(result.status,200)
        root = ET.fromstring(result.body)
        self.assertEqual(root.tag,e.tag(e.SCAN,"ScannerCapabilities"))
        self.assertEqual(root.findtext(".//"+e.tag(e.SCAN,"MaxWidth")),"128")
        self.assertEqual(root.findtext(".//"+e.tag(e.PWG,"DocumentFormat")),"image/jpeg")

    def test_lifecycle(self):
        self.assertEqual(self.state(),"Idle")
        job = self.start()
        self.assertEqual(self.state(),"Processing")
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)
        self.assertNotIn(job.encode(),self.service.dispatch("GET","/eSCL/ScannerStatus").body)
        response = self.service.dispatch("GET",job+"/NextDocument")
        self.assertEqual((response.status,response.content_type,response.body),(200,"image/jpeg",JPEG))
        self.assertEqual(self.state(),"Idle")
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)
        self.assertEqual(self.service.dispatch("DELETE",job).status,200)
        self.assertEqual(self.service.dispatch("DELETE",job).status,404)

    def test_cancel_and_expire(self):
        job = self.start()
        self.assertEqual(self.service.dispatch("DELETE",job).status,200)
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)
        job = self.start()
        self.now += e.JOB_TTL
        self.assertEqual(self.state(),"Idle")
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)
        self.assertNotEqual(self.start(),job)

    def test_unsupported_settings(self):
        for payload in (b"",b"not XML",b"x"*16385,SETTINGS.replace(b"Platen",b"Feeder"),
                        SETTINGS.replace(b"RGB24",b"Grayscale8"),SETTINGS.replace(b"300",b"600"),
                        SETTINGS.replace(b">128<",b">129<"),SETTINGS.replace(b"image/jpeg",b"application/pdf"),
                        b'<!DOCTYPE x [<!ENTITY z "bad">]><x>&z;</x>',
                        SETTINGS.decode().encode("utf-16"),
                        SETTINGS.replace(b"</scan:ScanSettings>",b"<scan:XResolution>300</scan:XResolution></scan:ScanSettings>")):
            with self.subTest(payload=payload[:60]):
                self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",payload).status,400)
                self.assertEqual(self.state(),"Idle")

    def test_unknown_job_and_path(self):
        job=self.start()
        for path in (job+"/NextDocument?x=1",job+"/../NextDocument", "/eSCL/ScanJobs/"+ "0"*32+"/NextDocument"):
            self.assertEqual(self.service.dispatch("GET",path).status,404)
        self.assertEqual(self.service.dispatch("POST",job).status,405)

    def test_capture_failure_releases_job(self):
        for bad in (lambda cancel: b"bad", lambda cancel: None):
            self.service.capture=bad
            job=self.start()
            self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,500)
            self.assertEqual(self.state(),"Idle")
            self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)

    def test_fixture_integrity(self):
        self.assertEqual(hashlib.sha256(JPEG).hexdigest(),"58eb0f8ca67add40eff0dc0b1442f2615e147e6c93aa63306fb44ff26e11e94e")
        # Baseline SOF0: 8-bit RGB, 128 x 128.
        i=JPEG.index(b"\xff\xc0")
        self.assertEqual(JPEG[i+4:i+10],bytes([8,0,128,0,128,3]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
