"""Real subprocess tests, separate from HA's guarded pytest environment."""
import os
import sys
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from airprint.scanner.worker import ProcessCapture, WorkerError, RecoveryRequired
from airprint.scanner.escl import EsclService
from airprint.scanner.recovery import RecoveryJournal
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

    def test_diagnostics_only_allowlisted_stage(self):
        messages=[]
        capture=worker("diagnostic",diagnostic=messages.append)
        with self.assertRaises(WorkerError):
            capture(threading.Event())
        self.assertEqual(messages,["image"])
        self.assertEqual(capture.last_diagnostic,"image")
        self.assertTrue(capture.requires_recovery)

    def test_original_failure_survives_cleanup_and_long_trace(self):
        messages=[]
        capture=worker("diagnostic_cleanup",diagnostic=messages.append)
        with self.assertRaises(WorkerError):
            capture(threading.Event())
        self.assertEqual(messages,["failed_image"])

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


    def test_durable_worker_success_clears_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = RecoveryJournal(directory,"virtual")
            capture = worker("success",journal=journal)
            self.assertEqual(capture(threading.Event()),JPEG)
            self.assertFalse(journal.pending)
            self.assertEqual(worker("success",journal=RecoveryJournal(directory,"virtual"))(threading.Event()),JPEG)

    def test_timeout_remains_stopped_after_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = worker("hang",timeout=0.4,grace=0.1,journal=RecoveryJournal(directory,"virtual"))
            with self.assertRaisesRegex(WorkerError,"deadline"):
                capture(threading.Event())
            restarted = worker("success",journal=RecoveryJournal(directory,"virtual"))
            self.assertTrue(restarted.requires_recovery)
            with self.assertRaises(RecoveryRequired):
                restarted(threading.Event())
            service = EsclService(restarted)
            self.addCleanup(service.close)
            self.assertIn(b"Stopped",service.dispatch("GET","/eSCL/ScannerStatus").body)
            self.assertEqual(service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)

    def test_abrupt_owner_exit_preserves_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            # Process exits without closing/completing its lease. No real device.
            code = ("import os,sys; from airprint.scanner.recovery import RecoveryJournal; "
                    "lease=RecoveryJournal(sys.argv[1],'virtual').begin(); os._exit(23)")
            result = subprocess.run([sys.executable,"-c",code,directory],timeout=5,
                                    capture_output=True,check=False)
            self.assertEqual(result.returncode,23)
            journal = RecoveryJournal(directory,"virtual")
            self.assertTrue(journal.pending)
            with self.assertRaises(RecoveryRequired):
                worker("success",journal=journal)(threading.Event())

    def test_independent_worker_cannot_claim_same_scanner(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = RecoveryJournal(directory,"virtual")
            lease = journal.begin()
            try:
                rival = worker("success",journal=RecoveryJournal(directory,"virtual"))
                self.assertTrue(rival.requires_recovery)
                with self.assertRaises(RecoveryRequired):
                    rival(threading.Event())
                self.assertTrue(journal.pending)
                lease.complete()
            finally:
                lease.close()
            # A fresh worker can start once ownership is confirmed released.
            self.assertEqual(worker("success",journal=journal)(threading.Event()),JPEG)

    def test_failed_spawn_keeps_persistent_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = RecoveryJournal(directory,"virtual")
            capture = ProcessCapture(["/nonexistent-pbas-test-executable"],journal=journal)
            with self.assertRaises(FileNotFoundError):
                capture(threading.Event())
            self.assertTrue(journal.pending)
            self.assertTrue(capture.requires_recovery)


if __name__ == "__main__":
    unittest.main(verbosity=2)
