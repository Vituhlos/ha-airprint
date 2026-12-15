"""No physical commands: verify the fixed hardware profile and wiring."""
import tempfile
import unittest
from unittest.mock import patch
from airprint.scanner.hardware import MG3050_PROFILE, make_capture
from airprint.scanner.protocol import ScanSettings, scan_dimensions
from airprint.scanner.escl import EsclService, validate_settings
from airprint.scanner.http_adapter import make_http_server
from tests.test_escl import SETTINGS


def physical_settings():
    return (SETTINGS.replace(b">128</pwg:Width>",b">2496</pwg:Width>")
            .replace(b">128</pwg:Height>",b">3506</pwg:Height>")
            .replace(b">300</scan:XResolution>",b">150</scan:XResolution>")
            .replace(b">300</scan:YResolution>",b">150</scan:YResolution>"))


class HardwareBridgeTests(unittest.TestCase):
    def test_only_verified_profile(self):
        self.assertEqual(validate_settings(physical_settings(),MG3050_PROFILE),"image/jpeg")
        for settings in (SETTINGS,physical_settings().replace(b"RGB24",b"Grayscale8"),
                         physical_settings().replace(b">150<",b">600<")):
            with self.assertRaises(ValueError):
                validate_settings(settings,MG3050_PROFILE)

    def test_macos_text_and_graphic_intent(self):
        settings = physical_settings().replace(
            b"</scan:ScanSettings>",
            b"<scan:Intent>TextAndGraphic</scan:Intent></scan:ScanSettings>")
        self.assertEqual(validate_settings(settings,MG3050_PROFILE),"image/jpeg")
        with self.assertRaises(ValueError):
            validate_settings(settings.replace(b"TextAndGraphic",b"Unknown"),MG3050_PROFILE)

    def test_worker_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            capture=make_capture("192.168.1.50",directory,"virtual")
            self.assertIn("airprint.scanner.hardware",capture.command)
            self.assertFalse(capture.requires_recovery)
            self.assertEqual(capture.timeout,45)
            self.assertIsNotNone(capture.journal)

    def test_explicit_higher_resolution_worker_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            for dpi, timeout in ((150,45),(300,100),(600,165)):
                capture=make_capture("192.168.1.50",directory,"virtual",
                                     settings=ScanSettings(dpi,True))
                self.assertEqual(capture.command[capture.command.index("--dpi")+1],str(dpi))
                self.assertIn("--grayscale",capture.command)
                self.assertEqual(capture.timeout,timeout)
            self.assertEqual(scan_dimensions(ScanSettings(150)),(1248,1753))
            self.assertEqual(scan_dimensions(ScanSettings(300)),(2496,3507))
            self.assertEqual(scan_dimensions(ScanSettings(600)),(4960,7015))

    def test_hardware_listener_not_exposed(self):
        service=EsclService(lambda cancel: None,profile=MG3050_PROFILE)
        with self.assertRaises(ValueError):
            make_http_server(service,bind="0.0.0.0")
        with self.assertRaises(ValueError):
            make_http_server(service,wait_document=51)


if __name__=="__main__":
    unittest.main(verbosity=2)
