"""Datas de referência dos jobs que podem começar depois da meia-noite."""

from datetime import date, datetime, timezone
import unittest
from unittest.mock import patch

from src.data.collector import PriceUpdateReport
from src.jobs.signal_schedule import (
    BRAZIL_TZ, scheduled_prices_date, scheduled_reconcile_date,
)


class OperationalDatesTest(unittest.TestCase):
    def setUp(self):
        stub = patch(
            "src.jobs.wednesday.oldest_pending_reconciliation_date",
            side_effect=lambda day: day,
        )
        stub.start()
        self.addCleanup(stub.stop)

    def test_utc_day_change_keeps_same_brazilian_session(self):
        now = datetime(2026, 11, 19, 1, 30, tzinfo=timezone.utc)
        self.assertEqual(scheduled_reconcile_date(now), date(2026, 11, 18))
        self.assertEqual(scheduled_prices_date(now), date(2026, 11, 18))

    def test_delayed_jobs_after_brazilian_midnight_keep_previous_session(self):
        now = datetime(2026, 11, 19, 0, 42, tzinfo=BRAZIL_TZ)
        self.assertEqual(scheduled_reconcile_date(now), date(2026, 11, 18))
        self.assertEqual(scheduled_prices_date(now), date(2026, 11, 18))

    def test_each_job_uses_its_own_scheduled_time(self):
        now = datetime(2026, 11, 19, 19, 15, tzinfo=BRAZIL_TZ)
        self.assertEqual(scheduled_reconcile_date(now), date(2026, 11, 19))
        self.assertEqual(scheduled_prices_date(now), date(2026, 11, 18))

    def test_weekend_does_not_create_new_slot(self):
        now = datetime(2026, 11, 22, 1, 0, tzinfo=BRAZIL_TZ)
        self.assertEqual(scheduled_prices_date(now), date(2026, 11, 20))

    def test_reconciliation_looks_for_correct_previous_dependency(self):
        from src.jobs import wednesday

        now = datetime(2026, 11, 19, 0, 42, tzinfo=BRAZIL_TZ)
        with (
            patch.object(wednesday, "start_run", return_value=1),
            patch.object(wednesday, "finish_run"),
            patch.object(wednesday, "get_orders", return_value=[]) as orders,
        ):
            result = wednesday.run_wednesday_job(started_at=now)
        self.assertEqual(result["status"], "skipped")
        orders.assert_called_once_with(
            start_date=date(2026, 11, 17), end_date=date(2026, 11, 17), status="FILLED",
        )

    def test_manual_reconciliation_without_date_uses_brazilian_today(self):
        from src.jobs import wednesday

        now = datetime(2026, 11, 19, 12, 0, tzinfo=BRAZIL_TZ)
        with (
            patch.object(wednesday, "start_run", return_value=1),
            patch.object(wednesday, "finish_run"),
            patch.object(wednesday, "get_orders", return_value=[]) as orders,
        ):
            wednesday.run_wednesday_job(strict_date=True, started_at=now)
        orders.assert_called_once_with(
            start_date=date(2026, 11, 18), end_date=date(2026, 11, 18), status="FILLED",
        )

    def test_reconciliation_ledger_excludes_orders_after_reference_date(self):
        from src.jobs import wednesday

        with (
            patch("src.db.repositories.get_orders", return_value=[]) as orders,
            patch("src.execution.ledger.rebuild_portfolio_from_orders", return_value=(2000, {}, [])),
        ):
            wednesday._rebuild_portfolio_from_ledger(date(2026, 11, 18))
        orders.assert_called_once_with(end_date=date(2026, 11, 18), status="FILLED")

    def test_daily_prices_uses_reference_date_for_collection_and_snapshot(self):
        import pandas as pd
        from src.jobs import daily_prices

        now = datetime(2026, 11, 19, 0, 42, tzinfo=BRAZIL_TZ)
        intended = date(2026, 11, 18)
        snapshot = {"equity": 2000, "cash": 1000, "n_positions": 1}
        with (
            patch.object(daily_prices, "start_run", return_value=1),
            patch.object(daily_prices, "finish_run"),
            patch.object(daily_prices, "get_latest_price_date", return_value=date(2026, 11, 19)),
            patch.object(daily_prices, "get_prices", return_value=pd.DataFrame([{"c": 10}])) as prices,
            patch.object(daily_prices, "collect_prices", return_value=PriceUpdateReport(rows=1)) as collect,
            patch.object(daily_prices, "mark_portfolio_to_market", return_value=snapshot) as mark,
        ):
            self.assertEqual(daily_prices.run_daily_prices_job(started_at=now)["status"], "success")
        collect.assert_called_once_with(as_of_date=intended)
        prices.assert_called_once_with(start_date=intended, end_date=intended)
        mark.assert_called_once_with(intended)

    def test_holiday_slot_does_not_collect_or_mark_artificial_close(self):
        from src.jobs import daily_prices

        now = datetime(2026, 11, 21, 0, 42, tzinfo=BRAZIL_TZ)
        with (
            patch.object(daily_prices, "start_run", return_value=1),
            patch.object(daily_prices, "finish_run"),
            patch.object(daily_prices, "collect_prices", return_value=PriceUpdateReport()) as collect,
            patch.object(daily_prices, "mark_portfolio_to_market") as mark,
        ):
            result = daily_prices.run_daily_prices_job(started_at=now)
        self.assertEqual(result["reason"], "market_closed")
        self.assertEqual(result["operational_date"], date(2026, 11, 20))
        collect.assert_not_called()
        mark.assert_not_called()


if __name__ == "__main__":
    unittest.main()
