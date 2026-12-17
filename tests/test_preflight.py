"""Checagem prévia do universo: classifica sem rede e sem banco."""

import unittest
from datetime import date

import pandas as pd

from src.jobs import preflight

AS_OF = date(2026, 12, 11)


def serie(ticker, dias, preco=10.0, volume=1000, salto_em=None, fator=1.0):
    linhas = []
    for i, d in enumerate(dias):
        c = preco * (fator if salto_em is not None and d >= salto_em else 1.0)
        linhas.append({"date": d, "ticker": ticker, "o": c, "h": c, "l": c, "c": c, "v": volume})
    return pd.DataFrame(linhas, columns=["date", "ticker", "o", "h", "l", "c", "v"])


def dias_uteis(n, fim=AS_OF):
    out, d = [], fim
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d = date.fromordinal(d.toordinal() - 1)
    return sorted(out)


class PreflightTest(unittest.TestCase):
    def test_healthy_universe_has_no_problems(self):
        dias = dias_uteis(150)
        report = preflight.analisar_universo({"PETR4.SA": serie("PETR4.SA", dias)}, AS_OF)
        self.assertFalse(report.problemas)
        self.assertEqual(report.checked, 1)
        self.assertIn("Nenhum problema", report.to_text())

    def test_missing_close_on_reference_day_is_reported(self):
        dias = dias_uteis(150)[:-1]
        report = preflight.analisar_universo({"VALE3.SA": serie("VALE3.SA", dias)}, AS_OF)
        self.assertEqual(report.sem_fechamento, ["VALE3.SA"])
        self.assertTrue(report.problemas)

    def test_empty_download_is_reported_as_no_data(self):
        empty = pd.DataFrame(columns=["date", "ticker", "o", "h", "l", "c", "v"])
        report = preflight.analisar_universo({"AUAU3.SA": empty}, AS_OF)
        self.assertEqual(report.sem_dados, ["AUAU3.SA"])

    def test_short_series_is_warning_not_blocking(self):
        dias = dias_uteis(40)
        report = preflight.analisar_universo({"AUAU3.SA": serie("AUAU3.SA", dias)}, AS_OF)
        self.assertEqual(report.serie_curta, {"AUAU3.SA": 40})
        self.assertFalse(report.problemas)

    def test_recent_unsplit_jump_would_be_quarantined(self):
        dias = dias_uteis(150)
        quebrada = serie("NATU3.SA", dias, salto_em=dias[-20], fator=0.28)
        report = preflight.analisar_universo({"NATU3.SA": quebrada}, AS_OF)
        self.assertIn("NATU3.SA", report.saltos)
        self.assertTrue(report.problemas)

    def test_old_jump_outside_lookback_is_ignored(self):
        dias = dias_uteis(150)
        antiga = serie("NATU3.SA", dias, salto_em=dias[10], fator=0.28)
        report = preflight.analisar_universo({"NATU3.SA": antiga}, AS_OF)
        self.assertEqual(report.saltos, {})

    def test_blacklisted_ticker_is_not_checked(self):
        report = preflight.analisar_universo({"RAIZ4.SA": pd.DataFrame()}, AS_OF)
        self.assertEqual(report.checked, 0)
        self.assertFalse(report.problemas)


if __name__ == "__main__":
    unittest.main()
