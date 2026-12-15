"""Supply parser tests without hardware or network."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("pbas_supplies", Path(__file__).resolve().parents[1] / "airprint/supplies.py")
supplies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(supplies)


class SupplyTests(unittest.TestCase):
    def test_canon(self):
        data = supplies.parse_canon("var inktank=[];\ninktank[0]=[6,0,0];\ninktank[1]=[7,4,0];")
        self.assertEqual([(x["id"], x["level"]) for x in data], [("canon_black", 60), ("canon_color", 100)])

    def test_unknown(self):
        data = supplies.parse_canon("var inktank=[]; inktank[0]=[7,11,3];")
        self.assertIsNone(data[0]["level"])
        self.assertEqual(supplies.parse_canon("unrelated response"), [])
        self.assertEqual(supplies.parse_canon("var inktank=[]; inktank[0]=[7,0,0]; inktank[1]=[7,1,0];"), [])

    def test_snmp(self):
        lines = [(5, 1, 1, "6"), (6, 1, 1, '"Black"'), (8, 1, 1, "100"), (9, 1, 1, "-2"),
                 (6, 2, 1, '"Color"'), (8, 2, 1, "100"), (9, 2, 1, "70")]
        raw = "\n".join(f".{supplies.OID}.{c}.{d}.{i} {v}" for c,d,i,v in lines)
        result = supplies.parse_snmp(raw)
        self.assertEqual([(x["id"],x["level"]) for x in result], [("snmp_1_1",None),("snmp_2_1",70)])

    def test_bounds(self):
        for level, cap in [(-2,100),(101,100),(0,0),("invalid",100)]:
            self.assertIsNone(supplies.percent(level,cap))
        self.assertEqual(supplies.percent(0,100),0)

    def test_brother_toner(self):
        self.assertEqual(supplies.parse_brother_toner("6F 00 00 00 00 19 00"), 64)
        self.assertEqual(supplies.parse_brother_toner("01 00 00 00 00 00 00 6F 00 00 00 00 27 10"), 100)
        self.assertEqual(supplies.parse_brother_toner("6F 00 00 00 00 00 00"), 0)
        for raw in ("No Such Object", "6F", "6F 00 00 00 00 27 11", "FF 00 00 00 00 00 00 6F 00 00 00 00 19 00"):
            self.assertIsNone(supplies.parse_brother_toner(raw))

    def test_invalid_host(self):
        self.assertEqual(supplies.collect("http://example.com","MG3000",True),[])


if __name__ == "__main__":
    unittest.main(verbosity=2)
