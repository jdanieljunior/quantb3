"""Política do congelamento: só posição, ordem ou benchmark sem fechamento trava o lote."""

import unittest
from datetime import date
from unittest.mock import patch

from src.data import collector

DAY = date(2026, 12, 14)


class SplitStaleTickersTest(unittest.TestCase):
    def split(self, latest, protected):
        universe = list(latest)
        with (
            patch.object(collector, "resolver_tickers", return_value=universe),
            patch.object(collector, "YFINANCE_TICKER_BLACKLIST", frozenset()),
            patch.object(collector, "get_latest_price_dates", return_value=latest),
        ):
            return collector.split_stale_tickers(DAY, protected)

    def test_unheld_stale_ticker_is_dropped_not_blocking(self):
        blocking, dropped = self.split(
            {"PETR4.SA": DAY, "AUAU3.SA": None}, protected=[],
        )
        self.assertEqual(blocking, [])
        self.assertEqual(dropped, ["AUAU3.SA"])

    def test_held_stale_ticker_blocks(self):
        blocking, dropped = self.split(
            {"PETR4.SA": DAY, "VALE3.SA": date(2026, 12, 10)}, protected=["VALE3.SA"],
        )
        self.assertEqual(blocking, ["VALE3.SA"])
        self.assertEqual(dropped, [])

    def test_stale_benchmark_blocks(self):
        blocking, _ = self.split({"BOVA11.SA": None, "PETR4.SA": DAY}, protected=[])
        self.assertEqual(blocking, ["BOVA11.SA"])

    def test_fresh_universe_has_no_stale_tickers(self):
        self.assertEqual(self.split({"PETR4.SA": DAY, "BOVA11.SA": DAY}, protected=["PETR4.SA"]), ([], []))


if __name__ == "__main__":
    unittest.main()
