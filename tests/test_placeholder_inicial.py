"""Dias sem volume antes da listagem não são cotação e não geram quarentena."""

import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from src.data import collector
from src.data.quality import recortar_placeholder_inicial

DAY = date(2026, 7, 10)


def frame(rows):
    return pd.DataFrame(rows, columns=["date", "ticker", "o", "h", "l", "c", "v"])


class PlaceholderTrimTest(unittest.TestCase):
    def test_leading_zero_volume_rows_are_removed(self):
        df = frame([
            (date(2025, 6, 26), "NATU3.SA", 36.86, 36.86, 36.86, 36.86, 0),
            (date(2025, 6, 27), "NATU3.SA", 36.86, 36.86, 36.86, 36.86, 0),
            (date(2025, 7, 2), "NATU3.SA", 10.19, 10.5, 10.0, 10.19, 900000),
            (date(2025, 7, 3), "NATU3.SA", 10.3, 10.4, 10.2, 10.3, 800000),
        ])
        out = recortar_placeholder_inicial(df)
        self.assertEqual(list(out["date"]), [date(2025, 7, 2), date(2025, 7, 3)])

    def test_zero_volume_in_the_middle_is_kept(self):
        df = frame([
            (date(2025, 7, 2), "X3.SA", 10, 10, 10, 10, 100),
            (date(2025, 7, 3), "X3.SA", 10, 10, 10, 10, 0),
            (date(2025, 7, 4), "X3.SA", 11, 11, 11, 11, 100),
        ])
        self.assertEqual(len(recortar_placeholder_inicial(df)), 3)

    def test_series_without_any_volume_is_left_to_validation(self):
        df = frame([(date(2025, 7, 2), "X3.SA", 10, 10, 10, 10, 0)])
        self.assertEqual(len(recortar_placeholder_inicial(df)), 1)

    def test_collector_does_not_quarantine_placeholder_before_listing(self):
        raw = pd.DataFrame(
            {
                "Open": [36.86, 36.86, 10.19], "High": [36.86, 36.86, 10.5],
                "Low": [36.86, 36.86, 10.0], "Close": [36.86, 36.86, 10.19],
                "Volume": [0, 0, 900000],
            },
            index=pd.to_datetime(["2025-06-26", "2025-06-27", "2025-07-02"]),
        )
        with (
            patch.object(collector, "YFINANCE_TICKER_BLACKLIST", frozenset()),
            patch.object(collector, "get_latest_price_dates", return_value={}),
            patch.object(collector, "_download_with_retry", return_value=raw),
            patch.object(collector, "upsert_prices", side_effect=lambda f: len(f)) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=["NATU3.SA"], as_of_date=date(2025, 7, 2))
        self.assertEqual(report.quarantined, [])
        saved = upsert.call_args.args[0]
        self.assertEqual(list(saved["date"]), [date(2025, 7, 2)])


if __name__ == "__main__":
    unittest.main()
