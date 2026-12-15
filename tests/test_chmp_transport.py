"""Strict response checking using the observed physical response structure."""
import unittest
from unittest.mock import Mock, patch
from airprint.scanner import protocol as p
from airprint.scanner.transport import ChmpTransport, check_xml_ack, ChmpError


def ack(op, status="OK", vendor="OK"):
    extra = f"<vcn:ijoperation>ModeShiftResponse</vcn:ijoperation><vcn:ijresponse>{vendor}</vcn:ijresponse>" if op=="VendorCmd" else ""
    return (f'<cmd xmlns:ivec="{p.COMMON}" xmlns:vcn="{p.VENDOR}">'
            f'<ivec:contents><ivec:operation>{op}Response</ivec:operation>'
            f'<ivec:param_set servicetype="scan"><ivec:response>{status}</ivec:response>{extra}'
            '</ivec:param_set></ivec:contents></cmd>').encode()


def reply(body):
    response=Mock(status=200)
    response.read.return_value=body
    return response


class TransportTests(unittest.TestCase):
    def test_actual_response_schema(self):
        check_xml_ack(p.xml_command("ModeShift"," "),ack("VendorCmd"))
        check_xml_ack(p.xml_command("StartJob","00000001"),ack("StartJob"))
        check_xml_ack(p.xml_command("EndJob","00000001"),ack("EndJob"))

    def test_reject_ambiguous_ack(self):
        command=p.xml_command("ModeShift"," ")
        for data in (ack("VendorCmd",vendor="BUSY"),ack("VendorCmd",status="NG"),
                     ack("StartJob"),b"<status>OK</status>",b"<!DOCTYPE x><x>OK</x>"):
            with self.assertRaises(ChmpError):
                check_xml_ack(command,data)

    @patch("airprint.scanner.transport.http.client.HTTPConnection")
    def test_persistent_exchange(self,factory):
        c=factory.return_value
        c.getresponse.side_effect=[reply(b""),reply(p.EMPTY_IMAGE_ACK)]
        with ChmpTransport("192.168.1.50") as transport:
            self.assertEqual(transport.exchange(p.READ_IMAGE),p.EMPTY_IMAGE_ACK)
        c.connect.assert_called_once()
        c.close.assert_called_once()
        self.assertEqual(c.request.call_count,2)

    @patch("airprint.scanner.transport.http.client.HTTPConnection")
    def test_connection_loss_does_not_reconnect(self,factory):
        c=factory.return_value
        with ChmpTransport("192.168.1.50") as transport:
            c.sock=None
            with self.assertRaises(ChmpError):
                transport.exchange(p.CAPABILITY)
            c.request.assert_not_called()
        c.connect.assert_called_once()


if __name__=="__main__":
    unittest.main(verbosity=2)
