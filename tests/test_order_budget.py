"""Regressões para o orçamento do lote e a transparência da execução simulada."""

import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from config.settings import COST_PCT, ORDER_CASH_BUFFER_PCT, SLIPPAGE_ENTRY
from src.jobs import tuesday
from src.model.ranking import estimate_order_cash, prepare_weekly_orders
from src.reporting.signal_report import generate_signal_report


SIGNAL = date(2026, 12, 7)
TRADE = date(2026, 12, 8)


def plan(top, prices, positions, equity, cash):
    # Score bruto em ordem inversa para provar que a prioridade é o ranking selecionado.
    scores = pd.Series({ticker: rank for rank, ticker in enumerate(top, 1)}, dtype=float)
    orders, signals = prepare_weekly_orders(
        top, scores, positions, prices, equity, SIGNAL, TRADE,
        n_positions=len(top), cash=cash,
    )
    return scores, orders, signals


class OrderBudgetTest(unittest.TestCase):
    def test_reduction_is_a_sale_and_held_ticker_without_score_can_exit(self):
        prices = pd.Series({"KEEP": 10.0, "NEW": 10.0, "EXIT": 10.0})
        holdings = [{"ticker": "KEEP", "qty": 10}, {"ticker": "EXIT", "qty": 2}]
        _, orders, signals = plan(["KEEP", "NEW"], prices, holdings, equity=120, cash=0)
        self.assertEqual([(o["ticker"], o["side"], o["qty"]) for o in orders], [
            ("EXIT", "SELL", 2), ("KEEP", "SELL", 4), ("NEW", "BUY", 5),
        ])
        current_plan = {s["ticker"]: (s["action"], s["target_qty"]) for s in signals}
        self.assertEqual(current_plan, {"KEEP": ("SELL", 6), "EXIT": ("SELL", 0), "NEW": ("BUY", 5)})
        budget = estimate_order_cash(orders, prices, 0)
        self.assertGreaterEqual(budget["after"], budget["sells"] * ORDER_CASH_BUFFER_PCT)

    def test_buy_priority_and_report_disclose_reductions_before_execution(self):
        prices = pd.Series({"TOP": 10.0, "SECOND": 10.0})
        scores, orders, signals = plan(["TOP", "SECOND"], prices, [], equity=200, cash=51)
        self.assertEqual([(o["ticker"], o["qty"]) for o in orders], [("TOP", 5)])
        self.assertEqual(
            [(s["ticker"], s["target_qty"], s["ideal_target_qty"]) for s in signals],
            [("SECOND", 0, 10), ("TOP", 5, 10)]
        )
        report = generate_signal_report(
            SIGNAL, ["TOP", "SECOND"], scores, signals, orders, [], 200, 51, 149,
        )
        self.assertIn("Caixa projetado após as ordens:", report)
        self.assertIn("SECOND: 10 → 0 ações", report)
        self.assertIn("TOP: 10 → 5 ações", report)

    def test_no_orders_cannot_spend_empty_cash(self):
        prices = pd.Series({"KEEP": 10.0, "NEW": 10.0})
        _, orders, _ = plan(["KEEP", "NEW"], prices, [{"ticker": "KEEP", "qty": 5}], 100, 0)
        self.assertEqual(orders, [])


class TradeExecutionReportTest(unittest.TestCase):
    def run_simulated_job(self, orders, quotes, *, opening_cash, holdings=None):
        with (
            patch.object(tuesday, "start_run", return_value=1),
            patch.object(tuesday, "finish_run") as finish,
            patch.object(tuesday, "begin_order_negotiation", return_value=orders),
            patch.object(tuesday, "update_prices", return_value=len(quotes)),
            patch.object(tuesday, "split_stale_tickers", return_value=([], [])),
            patch.object(tuesday, "get_prices", return_value=pd.DataFrame(quotes)),
            patch("src.db.repositories.get_orders", return_value=[]),
            patch("src.execution.ledger.rebuild_portfolio_from_orders",
                  return_value=(opening_cash, holdings or {}, [])),
            patch.object(tuesday, "fill_order") as fill,
            patch.object(tuesday, "cancel_order") as cancel,
            patch.object(tuesday, "upsert_equity") as snapshot,
            patch.object(tuesday, "send_report", return_value=True) as telegram,
            patch.object(tuesday, "send_trade_notes", return_value=True) as email,
            patch.object(tuesday, "log_notification"),
        ):
            result = tuesday.run_tuesday_job(exec_date=TRADE)
        finish.assert_called_once()
        self.assertEqual(finish.call_args.args[1], result["status"])
        telegram.assert_called_once_with(result["notes"], "trade_notes", "08/12/2026")
        email.assert_called_once()
        self.assertEqual(email.call_args.args[:2], (result["notes"], "08/12/2026"))
        self.assertIn("<table", email.call_args.kwargs["body_html"])
        return result, fill, cancel, snapshot

    def test_job_reports_complete_partial_and_cancelled_actions_separately(self):
        result, fill, cancel, snapshot = self.run_simulated_job(
            [{"id": 1, "ticker": "SMALL", "side": "BUY", "qty": 1},
             {"id": 2, "ticker": "LARGE", "side": "BUY", "qty": 8},
             {"id": 3, "ticker": "LAST", "side": "BUY", "qty": 1}],
            [{"ticker": t, "l": 10.0, "h": 10.0, "c": 10.0}
             for t in ["SMALL", "LARGE", "LAST"]],
            opening_cash=52.0,
        )
        self.assertEqual(result["status"], "partial")
        self.assertEqual((result["n_planned"], result["n_executed"], result["n_full"],
                          result["n_partial"], result["n_cancelled"]), (3, 2, 1, 1, 1))
        self.assertIn("LARGE BUY: 4/8 ações", result["notes"])
        self.assertIn("LAST BUY: 0/1 ações (Caixa insuficiente", result["notes"])
        self.assertEqual([c.args[-1] for c in fill.call_args_list], [1, 4])
        cancel.assert_called_once_with(3, "Caixa insuficiente para compra")
        self.assertGreaterEqual(snapshot.call_args.kwargs["cash"], 0)

    def test_status_is_not_executed_when_all_are_cancelled(self):
        result, fill, cancel, _ = self.run_simulated_job(
            [{"id": 1, "ticker": "NONE", "side": "BUY", "qty": 1}],
            [{"ticker": "OTHER", "l": 10.0, "h": 10.0, "c": 10.0}],
            opening_cash=50.0,
        )
        self.assertEqual(result["status"], "not_executed")
        self.assertIn("NÃO EXECUTADA", result["notes"])
        self.assertIn("Sem cotação para 2026-12-08", result["notes"])
        fill.assert_not_called()
        cancel.assert_called_once()

    def test_full_order_keeps_success(self):
        result, _, _, _ = self.run_simulated_job(
            [{"id": 1, "ticker": "ONLY", "side": "BUY", "qty": 1}],
            [{"ticker": "ONLY", "l": 10.0, "h": 10.0, "c": 10.0}],
            opening_cash=50.0,
        )
        self.assertEqual(result["status"], "success")
        self.assertIn("Execução: COMPLETA", result["notes"])

    def test_stale_sale_cannot_raise_cash_for_more_shares_than_held(self):
        result, fill, _, snapshot = self.run_simulated_job(
            [{"id": 1, "ticker": "ONLY", "side": "SELL", "qty": 8}],
            [{"ticker": "ONLY", "l": 10.0, "h": 10.0, "c": 10.0}],
            opening_cash=0.0, holdings={"ONLY": {"qty": 3, "avg_price": 10.0}},
        )
        self.assertEqual(result["status"], "partial")
        self.assertIn("ONLY SELL: 3/8 ações", result["notes"])
        self.assertEqual(fill.call_args.args[-1], 3)
        self.assertAlmostEqual(snapshot.call_args.kwargs["cash"],
                               3 * 10 * (1 - SLIPPAGE_ENTRY) * (1 - COST_PCT))


if __name__ == "__main__":
    unittest.main()
