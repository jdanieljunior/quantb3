"""config/universo.json: o universo e os sucessores são dados, validados ao carregar."""

import json
import tempfile
import unittest
from pathlib import Path

from src.data import universo


def write(doc):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(doc, tmp)
    tmp.close()
    return Path(tmp.name)


BASE = {"tickers": ["AAAA3.SA", "BBBB3.SA"], "sucessores": []}


class UniversoConfigTest(unittest.TestCase):
    def test_repository_file_loads_and_is_consistent(self):
        tickers, sucessores = universo.carregar_universo()
        self.assertEqual(len(tickers), len(set(tickers)))
        for antigo, (novo, _, evidencia) in sucessores.items():
            self.assertNotIn(antigo, tickers)
            self.assertIn(novo, tickers)
            self.assertTrue(evidencia)

    def test_successor_with_date_is_loaded(self):
        doc = dict(BASE, sucessores=[{"antigo": "CCCC3.SA", "novo": "AAAA3.SA",
                                      "efetiva": "2026-01-05", "evidencia": "teste"}])
        _, sucessores = universo.carregar_universo(write(doc))
        self.assertEqual(sucessores["CCCC3.SA"][0], "AAAA3.SA")
        self.assertEqual(sucessores["CCCC3.SA"][1].isoformat(), "2026-01-05")

    def test_successor_missing_from_universe_is_rejected(self):
        doc = dict(BASE, sucessores=[{"antigo": "CCCC3.SA", "novo": "ZZZZ3.SA",
                                      "efetiva": None, "evidencia": "teste"}])
        with self.assertRaises(ValueError):
            universo.carregar_universo(write(doc))

    def test_old_code_still_in_universe_is_rejected(self):
        doc = dict(BASE, tickers=BASE["tickers"] + ["CCCC3.SA"],
                   sucessores=[{"antigo": "CCCC3.SA", "novo": "AAAA3.SA",
                                "efetiva": None, "evidencia": "teste"}])
        with self.assertRaises(ValueError):
            universo.carregar_universo(write(doc))

    def test_successor_without_evidence_is_rejected(self):
        doc = dict(BASE, sucessores=[{"antigo": "CCCC3.SA", "novo": "AAAA3.SA",
                                      "efetiva": None, "evidencia": ""}])
        with self.assertRaises(ValueError):
            universo.carregar_universo(write(doc))


if __name__ == "__main__":
    unittest.main()
