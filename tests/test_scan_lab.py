"""Virtual CHMP regression scenarios; no sockets, device or private data."""
import unittest
from unittest.mock import patch
from airprint.scanner import protocol as p
from tests.virtual_lab.device import VirtualScanner, IMAGE


class ScanLabTests(unittest.TestCase):
    def execute(self, device, **kwargs):
        return p.scan(device.exchange, p.ScanSettings(), job_id="00000042", sleep=lambda _: None, **kwargs)

    def test_complete_scan(self):
        device = VirtualScanner()
        self.assertEqual(self.execute(device), IMAGE)
        self.assertEqual(device.commands, ["handshake","handshake","mode",0xf320,"job","mode",
            0xdb20,0xf320,0xd820,0xd920,0xda20,0xda20,0xdc20,0xd420,0xd420,0xef20,"end","handshake"])
        self.assertFalse(device.job or device.session)
        self.assertEqual(device.blocks, 2)

    def test_mg3050_transient_empty_blocks(self):
        device = VirtualScanner("mg3050_empty")
        self.assertEqual(self.execute(device), IMAGE)
        self.assertEqual(device.reads, 4)
        self.assertFalse(device.job or device.session)

    def test_empty_block_retry_limit(self):
        device = VirtualScanner("empty_forever")
        with self.assertRaisesRegex(p.ScanError, "Empty non-final image block"):
            self.execute(device)
        self.assertEqual(device.reads, 1 + p.MAX_EMPTY_RETRIES)
        self.assertFalse(device.job or device.session)

    def test_preparing_status_is_transient(self):
        device = VirtualScanner("preparing")
        self.assertEqual(self.execute(device), IMAGE)
        self.assertFalse(device.job or device.session)

    def test_failure_callback_precedes_cleanup(self):
        device=VirtualScanner("bad_status")
        snapshots=[]
        with self.assertRaises(p.ScanError):
            self.execute(device,on_failure=lambda: snapshots.append(tuple(device.commands)))
        self.assertEqual(snapshots[0][-1],0xda20)
        self.assertEqual(device.commands[-3:],[0xef20,"end","handshake"])

    def test_offline(self):
        device = VirtualScanner("offline")
        with self.assertRaises(TimeoutError):
            self.execute(device)
        self.assertEqual(device.commands, ["handshake"])

    def test_busy_does_not_abort_foreign_job(self):
        device = VirtualScanner("busy")
        with self.assertRaises(p.ScanError):
            self.execute(device)
        self.assertNotIn("end", device.commands)
        self.assertNotIn(0xef20, device.commands)

    def test_invalid_status_and_image_cleanup(self):
        for fault in ("bad_status", "truncated", "bad_jpeg"):
            with self.subTest(fault=fault):
                device = VirtualScanner(fault)
                with self.assertRaises(p.ScanError):
                    self.execute(device)
                self.assertEqual(device.commands[-3:], [0xef20,"end","handshake"])
                self.assertFalse(device.job or device.session)

    def test_cancellation(self):
        device = VirtualScanner()
        with self.assertRaises(p.ScanCancelled):
            self.execute(device, cancelled=lambda: device.started)
        self.assertFalse(device.job or device.session)

    def test_deadline(self):
        device = VirtualScanner("never_ready")
        tick = [0]
        def clock():
            tick[0] += 1
            return tick[0]
        with self.assertRaisesRegex(p.ScanError, "deadline"):
            self.execute(device, clock=clock, deadline_seconds=40)
        self.assertFalse(device.job or device.session)

    def test_image_limit(self):
        device = VirtualScanner()
        with patch.object(p, "MAX_IMAGE", 10), self.assertRaisesRegex(p.ScanError, "limit"):
            self.execute(device)
        self.assertFalse(device.job or device.session)

    def test_cleanup_failure_not_success(self):
        device = VirtualScanner("cleanup")
        with self.assertRaisesRegex(p.ScanError, "cleanup"):
            self.execute(device)
        self.assertIn("handshake", device.commands[-1])

    def test_settings_and_checksum(self):
        for dpi in (150,300,600):
            for gray in (True,False):
                command = p.scan_parameters(p.ScanSettings(dpi,gray))
                self.assertEqual(len(command), 72)
                self.assertEqual(sum(command[16:]) % 256,0)
                self.assertEqual(int.from_bytes(command[24:26],"big"),dpi | 0x8000)
        for dpi in (0,1200,True,"300"):
            with self.assertRaises(ValueError):
                p.ScanSettings(dpi)

    def test_xml_response_validation(self):
        for invalid in (b"OK", b"<status>NOT OK</status>", b"<!DOCTYPE x><x>OK</x>"):
            self.assertFalse(p.xml_ok(invalid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
