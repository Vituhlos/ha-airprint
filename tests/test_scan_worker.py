"""Deterministic worker concurrency scenarios using explicit barriers."""
import threading
import unittest
from airprint.scanner.escl import EsclService, JOB_TTL
from tests.test_escl import SETTINGS
from tests.virtual_lab.fixture import JPEG


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.cancelled = threading.Event()
        self.now = 0

        def capture(cancel):
            self.entered.set()
            # Simulate a driver which takes time to acknowledge cancellation.
            self.release.wait(2)
            if cancel.is_set():
                self.cancelled.set()
            return JPEG

        self.service = EsclService(capture,clock=lambda:self.now)
        self.addCleanup(self.service.close)
        self.addCleanup(self.release.set)

    def start(self):
        result = self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS)
        self.assertEqual(result.status,201)
        self.assertTrue(self.entered.wait(1))
        return result.location

    def test_nonblocking_status_and_single_worker(self):
        job = self.start()
        self.assertIn(b"Processing",self.service.dispatch("GET","/eSCL/ScannerStatus").body)
        pending = self.service.dispatch("GET",job+"/NextDocument")
        self.assertEqual((pending.status,pending.retry_after),(503,1))
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)
        self.release.set()
        self.assertTrue(self.service.job["done"].wait(1))
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").body,JPEG)
        self.assertIsNone(self.service.job["image"])

    def test_cancel_retains_ownership_until_worker_finishes(self):
        job = self.start()
        self.assertEqual(self.service.dispatch("DELETE",job).status,200)
        self.assertTrue(self.service.job["cancel"].is_set())
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)
        self.release.set()
        self.assertTrue(self.service.job["done"].wait(1))
        self.assertTrue(self.cancelled.is_set())
        self.assertIsNone(self.service.job["image"])
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,201)

    def test_expiry_cancels_without_overlapping_jobs(self):
        job = self.start()
        self.now += JOB_TTL
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)
        self.assertTrue(self.service.job["cancel"].is_set())
        self.release.set()
        self.assertTrue(self.service.job["done"].wait(1))
        self.assertEqual(self.service.dispatch("GET",job+"/NextDocument").status,404)
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,201)

    def test_close_rejects_work_even_when_callback_is_still_running(self):
        self.start()
        self.assertFalse(self.service.close(timeout=0))
        self.assertEqual(self.service.dispatch("POST","/eSCL/ScanJobs",SETTINGS).status,503)
        self.release.set()
        self.assertTrue(self.service.close(timeout=1))
        self.assertIsNone(self.service.job["image"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
