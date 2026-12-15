"""Storage-only recovery journal tests; no device access."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from airprint.scanner.recovery import RecoveryJournal, JournalError


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.journal = RecoveryJournal(self.directory, "virtual_scanner")

    def test_confirmed_completion(self):
        self.assertFalse(self.journal.pending)
        lease = self.journal.begin()
        try:
            self.assertTrue(self.journal.pending)
            self.assertEqual((self.directory/"virtual_scanner.pending").stat().st_mode & 0o777, 0o600)
            lease.complete()
        finally:
            lease.close()
        self.assertFalse(self.journal.pending)

    def test_uncertain_survives_reopen(self):
        self.journal.begin().close()
        reopened = RecoveryJournal(self.directory, "virtual_scanner")
        self.assertTrue(reopened.pending)
        with self.assertRaises(JournalError):
            reopened.begin()

    def test_distinct_scanners(self):
        self.journal.begin().close()
        other = RecoveryJournal(self.directory, "other")
        self.assertFalse(other.pending)
        lease = other.begin()
        lease.complete()
        lease.close()
        self.assertTrue(self.journal.pending)

    def test_fail_closed_on_unavailable_directory(self):
        bad = RecoveryJournal(self.directory/"missing","x")
        self.assertTrue(bad.pending)
        with self.assertRaises(OSError):
            bad.begin()
        self.directory.chmod(0o755)
        self.assertTrue(self.journal.pending)
        with self.assertRaises(JournalError):
            self.journal.begin()
        self.directory.chmod(0o700)

    def test_untrusted_marker_and_symlink(self):
        (self.directory/"virtual_scanner.pending").symlink_to("/nonexistent")
        self.assertTrue(self.journal.pending)
        with self.assertRaises(JournalError):
            self.journal.begin()

    def test_fsync_failure_blocks_reuse(self):
        with patch("airprint.scanner.recovery.os.fsync", side_effect=OSError("test storage failure")):
            with self.assertRaises(OSError):
                self.journal.begin()
        self.assertTrue(self.journal.pending)

    def test_completed_lease_cannot_remove_next_owner(self):
        old = self.journal.begin()
        try:
            old.complete()
            new = self.journal.begin()
            try:
                with self.assertRaises(JournalError):
                    old.complete()
                self.assertTrue(self.journal.pending)
            finally:
                new.close()
        finally:
            old.close()

    def test_invalid_identifier(self):
        for identifier in ("../escape","a/b","", "a"*81):
            with self.assertRaises(ValueError):
                RecoveryJournal(self.directory,identifier)


if __name__ == "__main__":
    unittest.main(verbosity=2)
