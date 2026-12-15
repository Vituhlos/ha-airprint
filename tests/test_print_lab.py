"""Exercise production parsing and state logic against shared virtual fixtures."""
import unittest
from unittest.mock import patch
from tests.virtual_lab.printer import VirtualPrinter
from tests.test_supplies import supplies
from tests.test_pbas_status import status


class PrintLabTests(unittest.TestCase):
    def test_supply_transitions(self):
        printer = VirtualPrinter()
        for black, color in ((60,100),(10,30),(0,0),(None,70)):
            printer.black, printer.color = black,color
            canon = supplies.parse_canon(printer.canon_response())
            snmp = supplies.parse_snmp(printer.snmp_response())
            self.assertEqual([x["level"] for x in canon], [black,color])
            self.assertEqual([x["level"] for x in snmp], [black,color])

    def test_queue_and_power_cycle(self):
        printer = VirtualPrinter(online=False)
        printer.submit()
        self.assertEqual(status(printer.status()), "offline")
        self.assertFalse(printer.finish())
        self.assertEqual(printer.jobs,1)
        printer.online = True
        self.assertEqual(status(printer.status()), "printing")
        self.assertTrue(printer.finish())
        self.assertEqual(status(printer.status()), "ready")

    def test_paper_faults_and_cancellation(self):
        printer = VirtualPrinter(paper_jam=True)
        printer.submit()
        self.assertEqual(status(printer.status()), "paper_jam")
        self.assertFalse(printer.finish())
        printer.paper_jam, printer.out_of_paper = False,True
        self.assertEqual(status(printer.status()), "out_of_paper")
        printer.cancel()
        self.assertEqual(printer.jobs,0)
        printer.out_of_paper = False
        self.assertEqual(status(printer.status()), "ready")

    def test_offline_has_no_ink_measurement(self):
        printer = VirtualPrinter(online=False)
        with self.assertRaises(TimeoutError):
            printer.canon_response()
        with patch.object(supplies.http.client, "HTTPConnection") as factory:
            factory.return_value.request.side_effect = TimeoutError
            self.assertEqual(supplies.collect("192.0.2.10","MG3000 series",False),[])
            factory.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
