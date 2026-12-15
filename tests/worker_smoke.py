"""Real subprocess tests, separate from HA's guarded pytest environment."""
import os
import sys
import threading
import time
import unittest
from unittest.mock import patch
from airprint.scanner.worker import ProcessCapture, WorkerError, RecoveryRequired
from airprint.scanner.escl import EsclService
from tests.test_escl import SETTINGS
from tests.virtual_lab.fixture import JPEG


def worker(mode, **kwargs):
    return ProcessCapture([sys.executable,"-m","tests.virtual_lab.worker_child",mode],**kwargs)


class ProcessTests(unittest.TestCase):
    def test_success_and_reuse(self):
        capture = worker("success")
        with patch.dict(os.environ, {"SUPERVISOR_TOKEN":"synthetic-secret"}):
            self.assertEqual(capture(threading.Event()),JPEG)
        self.assertFalse(capture.requires_recovery)
        self.assertEqual(capture(threading.Event()),JPEG)

    def test_cancel_before_start_not_uncertain(self):
        capture = worker("success")
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(WorkerError,"before process start"):
            capture(cancel)
        self.assertFalse(capture.requires_recovery)

    def test_timeout_and_recovery_latch(self):
        capture = worker("hang",timeout=0.5,grace=0.15)
        started = time.monotonic()
        with self.assertRaisesRegex(WorkerError,"deadline"):
            capture(threading.Event())
        self.assertLess(time.monotonic()-started,3)
        self.assertTrue(capture.requires_recovery)
        with self.assertRaises(RecoveryRequired):
            capture(threading.Event())

    def test_cancel_and_no_overlap(self):
        capture = worker("hang",timeout=5,grace=0.15)
        cancel = threading.Event()
        errors = []
        def run():
            try:
                capture(cancel)
            except WorkerError as exc:
                errors.append(str(exc))
        thread = threading.Thread(target=run)
        thread.start()
        try:
            until = time.monotonic()+1
            while not capture._lock.locked() and time.monotonic()<until:
                time.sleep(0.01)
            self.assertTrue(capture._lock.locked())
            with self.assertRaisesRegex(WorkerError,"already active"):
                capture(threading.Event())
        finally:
            cancel.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertTrue(capture.requires_recovery or errors == ["Cancelled before process start"])

    def test_bad_output_latches(self):
        for mode,limit in (("oversize",128),("malformed",4096),("failure",4096)):
            with self.subTest(mode=mode):
                capture = worker(mode,max_bytes=limit)
                with self.assertRaises(WorkerError):
                    capture(threading.Event())
                self.assertTrue(capture.requires_recovery)

    def test_escl_rejects_new_jobs_after_timeout(self):
        capture = worker("hang",timeout=0.4,grace=0.1)
        service = EsclService(capture)
        self.addCleanup(service.close)
        result = service.dispatch("POST","/eSCL/ScanJobs",SETTINGS)
        self.assertEqual(result.status,201)
        self.assertTrue(service.job["done"].wait(3))
        self.assertEqual(service.dispatch("GET",result.location+"/NextDocument").status,500)
        self.assertIn(b"Stopped",service.dispatch("GET","/eSCL/ScannerStatus").body)
        self.assertEqual(service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)


if __name__ == "__main__":
    unittest.main(verbosity=2)
