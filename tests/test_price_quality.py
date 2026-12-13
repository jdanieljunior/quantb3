"""Qualidade de preços: quebra de série, quarentena e congelamento do lote."""

import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from src.data import collector
from src.data.quality import find_discontinuities

DAY = date(2026, 12, 11)


def closes(ticker, values, start=date(2026, 12, 1)):
    rows = []
    for offset, value in enumerate(values):
        rows.append({"date": date.fromordinal(start.toordinal() + offset),
                     "ticker": ticker, "c": float(value)})
    return pd.DataFrame(rows)


def raw_frame(days, close):
    return pd.DataFrame(
        {"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1000},
        index=pd.to_datetime(days),
    )


class DiscontinuityTest(unittest.TestCase):
    def test_normal_moves_are_not_flagged(self):
        df = closes("PETR4.SA", [30.0, 31.0, 28.5, 29.0])
        self.assertEqual(find_discontinuities(df), [])

    def test_unadjusted_reverse_split_is_flagged_with_factor(self):
        # Padrão do RAIZ4: 0,25 -> 17,5 (fator 70) numa série que deveria ser contínua.
        df = closes("RAIZ4.SA", [0.25, 0.25, 17.5, 17.6])
        found = find_discontinuities(df)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].ticker, "RAIZ4.SA")
        self.assertEqual(found[0].split_factor, 70.0)

    def test_jump_without_integer_factor_is_still_flagged(self):
        df = closes("NATU3.SA", [36.86, 10.19])
        found = find_discontinuities(df)
        self.assertEqual(len(found), 1)
        self.assertIsNone(found[0].split_factor)

    def test_non_positive_closes_are_ignored(self):
        df = closes("XYZ3.SA", [10.0, 0.0, 10.1])
        self.assertEqual(find_discontinuities(df), [])


class MarketWideMoveTest(unittest.TestCase):
    def test_simultaneous_crash_across_tickers_is_not_quarantined(self):
        day_before = ["2026-10-23", "2026-10-26"]
        names = ["ASAI3.SA", "CSAN3.SA", "ECOR3.SA", "PETR4.SA"]
        frames = {
            "ASAI3.SA": raw_frame(day_before, [13.8, 7.87]),
            "CSAN3.SA": raw_frame(day_before, [5.2, 2.77]),
            "ECOR3.SA": raw_frame(day_before, [13.15, 5.19]),
            "PETR4.SA": raw_frame(day_before, [58.7, 53.9]),
        }
        with (
            patch.object(collector, "get_latest_price_dates", return_value={t: date(2026, 10, 23) for t in names}),
            patch.object(collector, "_download_with_retry", side_effect=lambda t, *a, **k: frames[t]),
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=names, as_of_date=date(2026, 10, 26))
        self.assertEqual(report.quarantined, [])
        self.assertEqual(upsert.call_count, 4)

    def test_isolated_split_like_jump_is_still_quarantined(self):
        frames = {
            "TEST4.SA": raw_frame(["2026-10-30", "2026-11-03"], [0.3, 10.8]),
            "PETR4.SA": raw_frame(["2026-10-30", "2026-11-03"], [30.0, 30.5]),
            "VALE3.SA": raw_frame(["2026-10-30", "2026-11-03"], [60.0, 60.5]),
        }
        names = list(frames)
        with (
            patch.object(collector, "get_latest_price_dates", return_value={t: date(2026, 10, 30) for t in names}),
            patch.object(collector, "_download_with_retry", side_effect=lambda t, *a, **k: frames[t]),
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)),
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=names, as_of_date=date(2026, 11, 3))
        self.assertEqual(report.quarantined, ["TEST4.SA"])


class CollectorQuarantineTest(unittest.TestCase):
    def test_old_jump_already_stored_does_not_quarantine_daily_update(self):
        # Salto de 26/10 já no banco; a coleta de 11/12 deve continuar gravando.
        window = raw_frame(["2026-10-26", "2026-10-27", "2026-12-10", "2026-12-11"],
                           [19.6, 19.7, 19.8, 19.9])
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"ASAI3.SA": date(2026, 12, 10)}),
            patch.object(collector, "_download_with_retry", return_value=window),
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=["ASAI3.SA"], as_of_date=DAY)
        self.assertEqual(report.quarantined, [])
        upsert.assert_called_once()

    def test_quarantined_ticker_is_not_written_and_is_reported(self):
        bad = raw_frame(["2026-12-10", "2026-12-11"], [0.25, 17.5])
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"TEST3.SA": date(2026, 12, 9)}),
            patch.object(collector, "_download_with_retry", return_value=bad),
            patch.object(collector, "upsert_prices", return_value=2) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=["TEST3.SA"], as_of_date=DAY)
        upsert.assert_not_called()
        self.assertEqual(report.quarantined, ["TEST3.SA"])
        self.assertFalse(report.ok)
        self.assertTrue(report.quarantine_details)

    def test_missing_close_is_reported_not_silent(self):
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"PETR4.SA": date(2026, 12, 9)}),
            patch.object(collector, "_download_with_retry", return_value=None),
            patch.object(collector, "upsert_prices", return_value=0),
            patch.object(collector.time, "sleep"),
        ):
            report = collector.collect_prices(tickers=["PETR4.SA"], as_of_date=DAY)
        self.assertEqual(report.missing_close, ["PETR4.SA"])
        self.assertFalse(report.ok)

    def test_update_prices_keeps_integer_contract(self):
        good = raw_frame(["2026-12-11"], [31.0])
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"PETR4.SA": date(2026, 12, 10)}),
            patch.object(collector, "_download_with_retry", return_value=good),
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)),
            patch.object(collector.time, "sleep"),
        ):
            self.assertIsInstance(collector.update_prices(tickers=["PETR4.SA"], as_of_date=DAY), int)


class TemporaryBlacklistTest(unittest.TestCase):
    def test_raizen_is_excluded_from_collection_until_reviewed(self):
        from config.settings import YFINANCE_TICKER_BLACKLIST
        self.assertIn("RAIZ4.SA", YFINANCE_TICKER_BLACKLIST)

    def test_blacklisted_ticker_does_not_block_the_gate(self):
        with patch.object(collector, "get_latest_price_dates", return_value={}):
            self.assertNotIn("RAIZ4.SA", collector.find_stale_tickers(DAY, ["RAIZ4.SA"]))


class RankingExclusionTest(unittest.TestCase):
    def test_blacklisted_ticker_is_removed_from_ranking_input(self):
        df = pd.DataFrame([
            {"date": DAY, "ticker": "PETR4.SA", "c": 30.0},
            {"date": DAY, "ticker": "RAIZ4.SA", "c": 10.8},
        ])
        out = collector.exclude_blacklisted(df)
        self.assertEqual(list(out["ticker"]), ["PETR4.SA"])


class TuesdayBlacklistTest(unittest.TestCase):
    def test_blacklisted_pending_orders_are_split_out_before_execution(self):
        from src.jobs import tuesday
        orders = [
            {"id": 1, "ticker": "RAIZ4.SA", "side": "BUY", "qty": 100},
            {"id": 2, "ticker": "PETR4.SA", "side": "BUY", "qty": 10},
        ]
        kept, blocked = tuesday.split_blacklisted_orders(orders)
        self.assertEqual([o["id"] for o in kept], [2])
        self.assertEqual([o["id"] for o in blocked], [1])


class StaleTickerGateTest(unittest.TestCase):
    def test_stale_and_blacklisted_tickers(self):
        latest = {"PETR4.SA": DAY, "VALE3.SA": date(2026, 12, 10)}
        universe = ["PETR4.SA", "VALE3.SA", "AZUL4.SA"]  # AZUL4 está na blacklist
        with patch.object(collector, "get_latest_price_dates", side_effect=lambda ts: {t: latest[t] for t in ts if t in latest}):
            self.assertEqual(collector.find_stale_tickers(DAY, universe), ["VALE3.SA"])


if __name__ == "__main__":
    unittest.main()
