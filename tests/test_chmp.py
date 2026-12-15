"""CHMP transport tests; never contact a physical printer."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("chmp", Path(__file__).resolve().parents[1] / "airprint/scanner/chmp.py")
chmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chmp)


def response(body, status=200):
    result = Mock(status=status)
    result.read.return_value = body
    return result


class ChmpTests(unittest.TestCase):
    @patch.object(chmp.http.client, "HTTPConnection")
    def test_handshake(self, factory):
        conn = factory.return_value
        conn.getresponse.side_effect = [response(b""), response(bytes([0]))]
        self.assertTrue(chmp.handshake("192.168.1.50"))
        calls = conn.request.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args, ("POST", chmp.PATH))
        self.assertEqual(calls[0].kwargs["body"], bytes([0]))
        self.assertEqual(calls[1].args, ("GET", chmp.PATH))
        conn.close.assert_called_once()

    @patch.object(chmp.http.client, "HTTPConnection")
    def test_invalid_replies(self, factory):
        for replies in ([response(b"", 406)], [response(b"bad")],
                        [response(b""), response(b"bad")],
                        [response(b""), response(b"x" * 4097)]):
            conn = factory.return_value
            conn.reset_mock()
            conn.getresponse.side_effect = replies
            with self.assertRaises(chmp.ChmpError):
                chmp.handshake("192.168.1.50")
            conn.close.assert_called_once()

    @patch.object(chmp.http.client, "HTTPConnection")
    def test_timeout_closes(self, factory):
        conn = factory.return_value
        conn.request.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            chmp.handshake("192.168.1.50")
        conn.close.assert_called_once()

    @patch.object(chmp.http.client, "HTTPConnection")
    def test_no_external_destination(self, factory):
        for host in ("example.com", "8.8.8.8", "127.0.0.1", "169.254.169.254", "192.168.1.1/path"):
            with self.assertRaises(ValueError):
                chmp.handshake(host)
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
