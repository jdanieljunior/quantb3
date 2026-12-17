"""Regressões do atraso de 9/11/2026 e da recuperação do lote."""

import unittest
from datetime import date, datetime
from unittest.mock import patch

import pandas as pd

from src.jobs import monday, signal_monitor
from src.jobs.signal_schedule import BRAZIL_TZ, expected_signal_date, scheduled_order_date


DAY = date(2026, 11, 9)
DELAYED = datetime(2026, 11, 10, 0, 42, tzinfo=BRAZIL_TZ)
AFTER_CUTOFF = datetime(2026, 11, 10, 9, 30, tzinfo=BRAZIL_TZ)
MISSING = {"report": None, "has_signals": False, "negotiation_started_at": None}


class SignalRecoveryTest(unittest.TestCase):
    def setUp(self):
        for target, options in (
            ("oldest_missing_signal_date", {"side_effect": lambda expected: expected}),
            ("record_signal_attempt", {}),
            ("has_later_executed_orders", {"return_value": False}),
            ("has_earlier_pending_orders", {"return_value": False}),
            ("get_pending_signal_reports", {"return_value": []}),
            ("report_signal_incident", {}),
            ("resolve_signal_incident", {}),
        ):
            stub = patch.object(monday, target, **options)
            stub.start()
            self.addCleanup(stub.stop)
        stub = patch.object(monday, "split_stale_tickers", return_value=([], []))
        stub.start()
        self.addCleanup(stub.stop)
        # O razão é lido antes das checagens de preço: sem banco nos testes.
        stub = patch("src.db.repositories.get_orders", return_value=[])
        stub.start()
        self.addCleanup(stub.stop)
        stub = patch("src.execution.ledger.rebuild_portfolio_from_orders", return_value=(0, {}, []))
        stub.start()
        self.addCleanup(stub.stop)
        stub = patch.object(signal_monitor, "oldest_missing_signal_date", side_effect=lambda expected: expected)
        stub.start()
        self.addCleanup(stub.stop)

    def test_delayed_schedule_generates_monday_lot_using_monday_data(self):
        prices = pd.DataFrame([{
            "date": DAY, "ticker": "PETR4.SA", "c": 30, "h": 32, "l": 29, "v": 1000,
        }])
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run") as finish,
            patch.object(monday, "get_signal_batch", return_value=MISSING),
            patch.object(monday, "update_prices") as collect,
            patch.object(monday, "get_prices", return_value=prices) as read_prices,
            patch("src.db.repositories.get_orders", return_value=[]) as read_orders,
            patch.object(monday, "ENABLE_MARKET_EVENT_FEATURES", False),
            patch.object(monday, "N_POSITIONS", 1),
            patch.object(monday, "QuantB3Model") as model,
            patch("src.execution.ledger.rebuild_portfolio_from_orders", return_value=(2000, {}, [])),
            patch.object(monday, "prepare_weekly_orders", return_value=([], [])) as prepare,
            patch.object(monday, "generate_signal_report", return_value="relatório"),
            patch.object(monday, "save_weekly_plan", return_value=[]) as persist,
            patch.object(monday, "_deliver_report", return_value="success"),
        ):
            model.return_value.score_on_date.return_value = ({}, ["PETR4.SA"])
            result = monday.run_monday_job(started_at=DELAYED)
            late = monday.run_monday_job(
                started_at=datetime(2026, 11, 10, 16, 49, tzinfo=BRAZIL_TZ)
            )
        self.assertEqual(late["status"], "success")
        self.assertEqual(result["signal_date"], DAY)
        collect.assert_called_with(as_of_date=DAY, max_new_tickers=len(monday.IBRX_TICKERS))
        read_prices.assert_called_with(end_date=DAY)
        read_orders.assert_called_with(end_date=DAY, status="FILLED")
        self.assertEqual(prepare.call_args.kwargs["exec_date"], date(2026, 11, 10))
        persist.assert_called_with(DAY, [], [], "relatório", None)
        self.assertIn("Data operacional: 2026-11-09", finish.call_args.args[2])

    def test_partial_closes_cannot_create_a_batch(self):
        prices = pd.DataFrame([{
            "date": DAY, "ticker": "PETR4.SA", "c": 30, "h": 32, "l": 29, "v": 1000,
        }])
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run"),
            patch.object(monday, "get_signal_batch", return_value=MISSING),
            patch.object(monday, "update_prices"),
            patch.object(monday, "get_prices", return_value=prices),
            patch.object(monday, "save_weekly_plan") as persist,
        ):
            result = monday.run_monday_job(started_at=DELAYED)
            self.assertEqual(result["status"], "waiting_for_prices")
            self.assertEqual(result["reason"], "missing_closes")
        persist.assert_not_called()

    def test_missing_close_of_held_asset_defers_signals_before_sizing(self):
        prices = pd.DataFrame([
            {"date": DAY, "ticker": "PETR4.SA", "c": 30, "h": 32, "l": 29, "v": 1000},
            {"date": date(2026, 11, 6), "ticker": "RAIZ4.SA", "c": 18, "h": 19, "l": 17, "v": 1000},
        ])
        positions = {"RAIZ4.SA": {"qty": 10, "avg_price": 18}}
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run"),
            patch.object(monday, "get_signal_batch", return_value=MISSING),
            patch.object(monday, "update_prices"),
            patch.object(monday, "get_prices", return_value=prices),
            patch("src.db.repositories.get_orders", return_value=[]),
            patch("src.execution.ledger.rebuild_portfolio_from_orders", return_value=(2000, positions, [])),
            patch.object(monday, "ENABLE_MARKET_EVENT_FEATURES", False),
            patch.object(monday, "N_POSITIONS", 1),
            patch.object(monday, "QuantB3Model") as model,
            patch.object(monday, "prepare_weekly_orders", side_effect=ValueError("cannot convert float NaN to integer")) as prepare,
        ):
            model.return_value.score_on_date.return_value = ({"PETR4.SA": 1}, ["PETR4.SA"])
            result = monday.run_monday_job(signal_date=DAY)
        self.assertEqual(result["status"], "waiting_for_prices")
        self.assertEqual(result["reason"], "missing_closes")
        prepare.assert_not_called()

    def test_recovery_cannot_generate_when_negotiation_started(self):
        for started_at, batch in (
            (DELAYED, {**MISSING, "negotiation_started_at": DELAYED}),
        ):
            with (
                self.subTest(started_at=started_at),
                patch.object(monday, "start_run", return_value=1),
                patch.object(monday, "finish_run"),
                patch.object(monday, "get_signal_batch", return_value=batch),
                patch.object(monday, "update_prices") as collect,
            ):
                self.assertEqual(monday.run_monday_job(started_at=started_at)["status"], "recovery_required")
                collect.assert_not_called()

    def test_retry_only_sends_to_recipient_with_failed_delivery(self):
        recipients = ["first@example.com", "second@example.com"]
        statuses = {("telegram", ""): "sent", **{("email", email): "sent" for email in recipients}}
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run"),
            patch.object(monday, "get_signal_batch", return_value={**MISSING, "report": "relatório"}),
            patch.object(monday, "configured_email_recipients", return_value=recipients),
            patch.object(monday, "claim_signal_delivery", side_effect=[False, False, True]),
            patch.object(monday, "get_signal_deliveries", return_value=statuses),
            patch.object(monday, "finish_signal_delivery") as record,
            patch.object(monday, "send_report") as telegram,
            patch.object(monday, "send_email", return_value=True) as email,
            patch.object(monday, "save_weekly_plan") as persist,
        ):
            result = monday.run_monday_job(started_at=DELAYED)
        self.assertEqual(result["status"], "success")
        telegram.assert_not_called()
        persist.assert_not_called()
        email.assert_called_once_with(
            "[QuantB3] Sinais 09/11/2026", "relatório", None,
            to_email="second@example.com", raise_on_uncertain=True,
        )
        record.assert_called_once_with(DAY, "email", "second@example.com", "relatório", True)

    def test_uncertain_delivery_stays_reserved_for_review(self):
        with (
            patch.object(monday, "configured_email_recipients", return_value=[]),
            patch.object(monday, "claim_signal_delivery", return_value=True),
            patch.object(monday, "send_report", side_effect=TimeoutError),
            patch.object(monday, "get_signal_deliveries", return_value={("telegram", ""): "sending"}),
            patch.object(monday, "finish_signal_delivery") as record,
        ):
            self.assertEqual(monday._deliver_report(DAY, "relatório", []), "delivery_pending")
        record.assert_not_called()

    def test_new_lot_waits_for_orders_from_previous_cycle(self):
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run"),
            patch.object(monday, "get_signal_batch", return_value=MISSING),
            patch.object(monday, "has_earlier_pending_orders", return_value=True),
            patch.object(monday, "update_prices") as collect,
        ):
            result = monday.run_monday_job(
                started_at=datetime(2026, 11, 23, 20, 0, tzinfo=BRAZIL_TZ)
            )
        self.assertEqual(result["status"], "waiting_for_dependency")
        collect.assert_not_called()

    def test_missing_previous_week_remains_recoverable(self):
        with (
            patch.object(monday, "start_run", return_value=1),
            patch.object(monday, "finish_run"),
            patch.object(monday, "oldest_missing_signal_date", return_value=date(2026, 11, 16)),
            patch.object(monday, "get_signal_batch", return_value=MISSING),
            patch.object(monday, "update_prices") as collect,
            patch.object(monday, "get_prices", return_value=pd.DataFrame()),
        ):
            result = monday.run_monday_job(
                started_at=datetime(2026, 11, 23, 20, 0, tzinfo=BRAZIL_TZ)
            )
        self.assertEqual(result["signal_date"], date(2026, 11, 16))
        self.assertEqual(result["status"], "waiting_for_prices")
        collect.assert_called_once_with(as_of_date=date(2026, 11, 16), max_new_tickers=len(monday.IBRX_TICKERS))

    def test_holiday_moves_first_session_and_overnight_negotiation_keeps_previous_date(self):
        after_finados = datetime(2026, 11, 4, 0, 42, tzinfo=BRAZIL_TZ)
        self.assertEqual(expected_signal_date(after_finados), date(2026, 11, 3))
        self.assertEqual(scheduled_order_date(DELAYED), DAY)

    def test_monitor_detects_missing_run_after_cutoff(self):
        with patch.object(signal_monitor, "get_signal_batch", return_value=MISSING) as batch:
            self.assertIsNone(signal_monitor.check_signal_batch(DELAYED))
            batch.assert_not_called()
            alert = signal_monitor.check_signal_batch(
                datetime(2026, 11, 10, 19, 0, tzinfo=BRAZIL_TZ)
            )
        self.assertIn("09/11/2026", alert)
        self.assertIn("ausente", alert)
