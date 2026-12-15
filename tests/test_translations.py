"""Check static translation coverage and format placeholders."""
import json
from pathlib import Path
import string
import unittest

ROOT = Path(__file__).resolve().parents[1]
TRANSLATIONS = ROOT / "custom_components/airprint/translations"


def flatten(value, prefix=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from flatten(child, prefix + (key,))
    else:
        yield prefix, value


class TranslationTests(unittest.TestCase):
    def test_czech_key_and_placeholder_parity(self):
        en, cs = (dict(flatten(json.loads((TRANSLATIONS / f"{lang}.json").read_text())))
                  for lang in ("en", "cs"))
        self.assertEqual(set(en), set(cs))
        for key, text in en.items():
            with self.subTest(key=key):
                self.assertTrue(cs[key].strip())
                fields = lambda value: sorted(field for _, field, _, _ in string.Formatter().parse(value) if field is not None)
                self.assertEqual(fields(text), fields(cs[key]))
        print(f"Czech: {len(cs)}/{len(en)} static strings")


if __name__ == "__main__":
    unittest.main(verbosity=2)
