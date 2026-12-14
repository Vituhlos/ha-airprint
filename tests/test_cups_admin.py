"""No actual user or password modifications in these tests."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("cups_admin", Path(__file__).resolve().parents[1] / "airprint/cups-admin.py")
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


class AdminTests(unittest.TestCase):
    @patch.object(admin.subprocess, "run")
    @patch.object(admin.pwd, "getpwnam", side_effect=KeyError)
    def test_default_disabled(self, getpwnam, run):
        self.assertFalse(admin.configure({}))
        run.assert_not_called()

    @patch.object(admin.subprocess, "run")
    @patch.object(admin.pwd, "getpwnam")
    def test_disable_existing(self, getpwnam, run):
        self.assertFalse(admin.configure({"cups_admin_password": ""}))
        run.assert_called_once_with(["usermod", "--lock", "print"], check=True)

    @patch.object(admin.subprocess, "run")
    @patch.object(admin.pwd, "getpwnam", side_effect=KeyError)
    def test_valid(self, getpwnam, run):
        password = "test-only:long-password"
        self.assertTrue(admin.configure({"cups_admin_password": password}))
        self.assertEqual(len(run.call_args_list), 3)
        for args in run.call_args_list:
            self.assertNotIn(password, " ".join(args.args[0]))
        self.assertEqual(run.call_args.kwargs["input"], "print:" + password + "\n")

    @patch.object(admin.subprocess, "run")
    @patch.object(admin.pwd, "getpwnam", side_effect=KeyError)
    def test_reject_weak_and_injection(self, getpwnam, run):
        for value in ("print", "long-password\nroot:other", "long-password\x00"):
            with self.assertRaises(ValueError):
                admin.configure({"cups_admin_password": value})
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
