"""Real Pillow codec and PDF export tests, separate from HA's pytest suite."""
from io import BytesIO
import re
import shutil
import subprocess
import threading
import unittest
from unittest.mock import patch
from PIL import Image
from airprint.scanner import formats as f
from airprint.scanner.escl import EsclService, Profile
from tests.test_escl import SETTINGS
from tests.virtual_lab.fixture import JPEG


class ExportTests(unittest.TestCase):
    def test_jpeg_and_png_decode(self):
        for kind, expected in ((f.JPEG,"JPEG"),(f.PNG,"PNG")):
            data = f.export_pages([JPEG],kind)
            with Image.open(BytesIO(data)) as image:
                image.load()
                self.assertEqual((image.format,image.size,image.mode),(expected,(128,128),"RGB"))
                self.assertNotIn("exif",image.info)

    def test_multipage_pdf(self):
        data = f.export_pages([JPEG,JPEG,JPEG],f.PDF)
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b",data)),3)
        self.assertRegex(data,rb"/Count\s+3\b")
        # Independent Ghostscript validation in the actual add-on image.
        if shutil.which("gs"):
            result = subprocess.run(["gs","-q","-dSAFER","-dBATCH","-dNOPAUSE",
                                     "-sDEVICE=nullpage","-"],input=data,
                                    capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))

    def test_metadata_stripped(self):
        with Image.open(BytesIO(JPEG)) as im, BytesIO() as raw:
            exif=Image.Exif()
            exif[0x010f]="Synthetic private metadata"
            im.save(raw,format="JPEG",exif=exif)
            source=raw.getvalue()
        self.assertIn(b"Synthetic private metadata",source)
        for kind in f.FORMATS:
            self.assertNotIn(b"Synthetic private metadata",f.export_pages([source],kind))

    def test_invalid_inputs(self):
        for pages,kind in (([],f.PDF),([JPEG]*21,f.PDF),([JPEG,JPEG],f.PNG),
                           ([b"bad"],f.PNG),([b"\xff\xd8fake\xff\xd9"],f.PNG),
                           ([JPEG],"text/plain")):
            with self.subTest(kind=kind), self.assertRaises(f.ExportError):
                f.export_pages(pages,kind)
        with patch.object(f,"MAX_PIXELS",100), self.assertRaises(f.ExportError):
            f.export_pages([JPEG],f.PNG)
        with patch.object(f,"MAX_BYTES",len(JPEG)+1), self.assertRaises(f.ExportError):
            f.export_pages([JPEG],f.PDF)

    def test_escl_format_selection(self):
        service=EsclService(lambda cancel: JPEG,profile=Profile(formats=f.FORMATS))
        self.addCleanup(service.close)
        caps=service.dispatch("GET","/eSCL/ScannerCapabilities").body
        for kind in f.FORMATS:
            self.assertIn(kind.encode(),caps)
            settings=SETTINGS.replace(b"image/jpeg",kind.encode())
            result=service.dispatch("POST","/eSCL/ScanJobs",settings)
            self.assertEqual(result.status,201)
            self.assertTrue(service.job["done"].wait(3))
            doc=service.dispatch("GET",result.location+"/NextDocument")
            self.assertEqual((doc.status,doc.content_type),(200,kind))
            if kind==f.PDF:
                self.assertTrue(doc.body.startswith(b"%PDF-"))
            else:
                with Image.open(BytesIO(doc.body)) as image:
                    image.load()
                    self.assertEqual(image.size,(128,128))
        conflict=SETTINGS.replace(b"</scan:ScanSettings>",b"<scan:DocumentFormatExt>image/png</scan:DocumentFormatExt></scan:ScanSettings>")
        self.assertEqual(service.dispatch("POST","/eSCL/ScanJobs",conflict).status,400)


if __name__=="__main__":
    unittest.main(verbosity=2)
