"""Reproduz fechamento omitido pela consulta histórica do provedor."""

import unittest
from datetime import date
from unittest.mock import call, patch

import pandas as pd

from src.data import collector


DAY = date(2026, 11, 16)


def raw_prices(days):
    return pd.DataFrame(
        {"Open": 30.0, "High": 32.0, "Low": 29.0, "Close": 31.0, "Volume": 1000},
        index=pd.to_datetime(days),
    )


class PriceRecoveryTest(unittest.TestCase):
    def test_raizen_download_uses_current_symbol_and_preserves_ledger_key(self):
        # RAIZ4.SA está temporariamente na blacklist; o teste verifica o mapeamento.
        with (
            patch.object(collector, "YFINANCE_TICKER_BLACKLIST", frozenset()),
            patch.object(collector, "get_latest_price_dates", return_value={"RAIZ4.SA": DAY}),
            patch.object(collector, "_download_with_retry", return_value=raw_prices(["2026-11-16"])) as download,
            patch.object(collector, "upsert_prices", return_value=1) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            collector.update_prices(tickers=["RAIZ4.SA"], as_of_date=DAY)
        self.assertEqual(download.call_args.args[0], "RAIZ55.SA")
        self.assertEqual(upsert.call_args.args[0]["ticker"].item(), "RAIZ4.SA")
        self.assertEqual(upsert.call_args.args[0]["c"].item(), 31)

    def test_exact_day_download_repairs_missing_last_close(self):
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"PETR4.SA": date(2026, 11, 13)}),
            patch.object(collector, "_download_with_retry", side_effect=[
                raw_prices(["2026-11-12", "2026-11-13"]),
                raw_prices(["2026-11-16"]),
            ]) as download,
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)) as upsert,
            patch.object(collector.time, "sleep"),
        ):
            self.assertEqual(collector.update_prices(tickers=["PETR4.SA"], as_of_date=DAY), 3)
        self.assertEqual(download.call_count, 2)
        self.assertEqual(download.call_args, call("PETR4.SA", "2026-11-16", "2026-11-17"))
        saved = upsert.call_args.args[0]
        self.assertEqual(list(saved["date"]), [date(2026, 11, 12), date(2026, 11, 13), DAY])
        self.assertEqual(saved.loc[saved["date"] == DAY, "c"].item(), 31)

    def test_missing_provider_close_stays_missing_after_bounded_retry(self):
        history = raw_prices(["2026-11-13"])
        with (
            patch.object(collector, "get_latest_price_dates", return_value={"PETR4.SA": date(2026, 11, 13)}),
            patch.object(collector, "_download_with_retry", side_effect=[history, None]) as download,
            patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)) as upsert,
            patch.object(collector.time, "sleep"),
            self.assertLogs(collector.logger, level="INFO") as logs,
        ):
            self.assertEqual(collector.update_prices(tickers=["PETR4.SA"], as_of_date=DAY), 1)
        self.assertEqual(download.call_count, 2)
        self.assertNotIn(DAY, list(upsert.call_args.args[0]["date"]))
        self.assertTrue(any("fechamentos válidos=0" in line for line in logs.output))

    def test_empty_history_can_be_repaired_without_accepting_wrong_day(self):
        for response, expected_rows in (
            (raw_prices(["2026-11-16"]), 1),
            (raw_prices(["2026-11-13"]), 0),
        ):
            with (
                self.subTest(expected_rows=expected_rows),
                patch.object(collector, "get_latest_price_dates", return_value={}),
                patch.object(collector, "_download_with_retry", side_effect=[None, response]) as download,
                patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)) as upsert,
                patch.object(collector.time, "sleep"),
            ):
                self.assertEqual(collector.update_prices(tickers=["PETR4.SA"], as_of_date=DAY), expected_rows)
                self.assertEqual(download.call_count, 2)
                self.assertEqual(upsert.call_count, expected_rows)
                if expected_rows:
                    self.assertEqual(list(upsert.call_args.args[0]["date"]), [DAY])

    def test_existing_close_implicit_date_and_holiday_do_not_retry(self):
        cases = [(DAY, ["2026-11-16"]), (None, ["2026-11-13"]), (date(2026, 11, 20), ["2026-11-19"])]
        for as_of, days in cases:
            with (
                self.subTest(as_of=as_of),
                patch.object(collector, "get_latest_price_dates", return_value={"PETR4.SA": date(2026, 11, 13)}),
                patch.object(collector, "_download_with_retry", return_value=raw_prices(days)) as download,
                patch.object(collector, "upsert_prices", side_effect=lambda frame: len(frame)),
                patch.object(collector.time, "sleep"),
            ):
                collector.update_prices(tickers=["PETR4.SA"], as_of_date=as_of)
                download.assert_called_once()
