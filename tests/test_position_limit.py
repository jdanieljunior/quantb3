"""Regressões: venda que falha não pode liberar compras que estouram o limite de posições."""

from datetime import date

import pandas as pd

from config.settings import N_POSITIONS
from src.execution.simulator import execute_pending_orders

TRADE = date(2026, 12, 8)


def _ohlc(tickers, missing=()):
    return pd.DataFrame([
        {"ticker": t, "o": 10.0, "h": 10.0, "l": 10.0, "c": 10.0}
        for t in tickers if t not in missing
    ])


def _positions(tickers, qty=10):
    return {t: {"qty": qty, "avg_price": 10.0, "stop": 0.0, "take": 0.0} for t in tickers}


def _order(ticker, side, qty):
    return {"id": None, "signal_date": date(2026, 12, 7), "exec_date": TRADE,
            "ticker": ticker, "side": side, "qty": qty}


class TestPositionLimit:
    def test_failed_sell_does_not_let_new_buys_exceed_limit(self):
        # Caso de produção: 10 posições antigas, 8 novas. Uma venda sem cotação
        # falha; as compras não podem levar o livro a 9 posições.
        held = [f"OLD{i}" for i in range(10)]
        new = [f"NEW{i}" for i in range(N_POSITIONS)]
        orders = [_order(t, "SELL", 10) for t in held] + [_order(t, "BUY", 5) for t in new]
        ohlc = _ohlc(held + new, missing={"OLD0"})
        cash, positions, executed, notes, cancelled = execute_pending_orders(
            orders, ohlc, TRADE, cash=10_000.0, positions=_positions(held))
        assert len(positions) <= N_POSITIONS
        assert "OLD0" in positions
        assert any(c["side"] == "BUY" for c in cancelled)

    def test_buys_are_capped_when_positions_already_at_limit(self):
        held = [f"H{i}" for i in range(N_POSITIONS)]
        orders = [_order("X", "BUY", 1)]
        ohlc = _ohlc(held + ["X"])
        _, positions, executed, _, cancelled = execute_pending_orders(
            orders, ohlc, TRADE, cash=10_000.0, positions=_positions(held))
        assert len(positions) == N_POSITIONS
        assert executed == []
        assert cancelled[0]["reason"] == "Limite de posições atingido"

    def test_full_rotation_still_executes(self):
        held = [f"OLD{i}" for i in range(N_POSITIONS)]
        new = [f"NEW{i}" for i in range(N_POSITIONS)]
        orders = [_order(t, "SELL", 10) for t in held] + [_order(t, "BUY", 5) for t in new]
        _, positions, executed, _, cancelled = execute_pending_orders(
            orders, _ohlc(held + new), TRADE, cash=0.0, positions=_positions(held))
        assert set(positions) == set(new)
        assert cancelled == []
