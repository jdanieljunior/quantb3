"""Carteira com banda de troca, pesos, custos e métricas do backtest."""

import numpy as np
import pandas as pd
import pytest

from src.backtest.walkforward import (
    BacktestData,
    BENCHMARK,
    COST_PER_SIDE,
    metrics,
    realize,
    select_portfolio,
)


def test_band_keeps_holding_inside_n_plus_band_and_drops_the_rest():
    tickers = list("ABCDEFGHIJ")
    scores = pd.Series(np.arange(10, 0, -1, dtype=float), index=tickers)  # A é o melhor
    # n=3, banda 4: mantém nomes até o posto 7 (índice < 7). C está no 3º, H no 8º.
    w = select_portfolio(scores, prev=["C", "H"], n=3, band=4)
    assert list(w) == ["C", "A", "B"]
    assert w == {"C": 1 / 3, "A": 1 / 3, "B": 1 / 3}


def test_band_zero_is_a_plain_top_n():
    scores = pd.Series([3.0, 2.0, 1.0], index=["A", "B", "C"])
    w = select_portfolio(scores, prev=["C"], n=2, band=0)
    assert set(w) == {"A", "B"}


def test_inverse_vol_gives_more_weight_to_the_calmer_stock():
    scores = pd.Series([2.0, 1.0], index=["A", "B"])
    vol = pd.Series({"A": 0.01, "B": 0.02})
    w = select_portfolio(scores, prev=[], n=2, vol=vol, weighting="inv_vol")
    assert w["A"] == pytest.approx(2 / 3)
    assert w["B"] == pytest.approx(1 / 3)
    assert sum(w.values()) == pytest.approx(1.0)


def _data(cal_opens_a, cal_opens_b, cal_opens_bench):
    idx = pd.bdate_range("2026-03-02", periods=len(cal_opens_a))
    opens = pd.DataFrame({"A": cal_opens_a, "B": cal_opens_b, BENCHMARK: cal_opens_bench}, index=idx)
    close = opens[["A", "B"]].copy()
    vol = pd.DataFrame(1.0, index=idx, columns=["A", "B"])
    return BacktestData(close=close, opens=opens, volumes=vol, bench_close=opens[BENCHMARK])


def test_realize_applies_next_open_execution_and_turnover_cost():
    # Sinais em cal[0] e cal[2]; execução na abertura seguinte: cal[1] e cal[3].
    data = _data(
        cal_opens_a=[9.0, 10.0, 99.0, 11.0, 99.0],
        cal_opens_b=[9.0, 20.0, 99.0, 18.0, 99.0],
        cal_opens_bench=[9.0, 100.0, 99.0, 110.0, 99.0],
    )
    weights = {data.cal[0]: {"A": 0.5, "B": 0.5}, data.cal[2]: {"A": 0.5, "B": 0.5}}
    per = realize(weights, data, cost_mult=1.0)

    assert len(per) == 1
    row = per.iloc[0]
    # Ação A +10%, B -10%: bruto zero. Turnover 1,0 (compra inicial), custo por lado.
    assert row["gross"] == pytest.approx(0.0)
    assert row["turnover"] == pytest.approx(1.0)
    assert row["cost"] == pytest.approx(COST_PER_SIDE)
    assert row["net"] == pytest.approx(-COST_PER_SIDE)
    assert row["bench"] == pytest.approx(0.10)


def test_double_cost_doubles_the_cost_only():
    data = _data([9.0, 10.0, 99.0, 11.0, 99.0], [9.0, 20.0, 99.0, 18.0, 99.0], [9.0, 100.0, 99.0, 110.0, 99.0])
    weights = {data.cal[0]: {"A": 0.5, "B": 0.5}, data.cal[2]: {"A": 0.5, "B": 0.5}}
    base = realize(weights, data, cost_mult=1.0).iloc[0]
    double = realize(weights, data, cost_mult=2.0).iloc[0]
    assert double["gross"] == pytest.approx(base["gross"])
    assert double["cost"] == pytest.approx(2 * base["cost"])


def test_max_drawdown_and_total_return():
    per = pd.DataFrame(
        {"net": [0.10, -0.50], "days": [7, 7], "cdi": [0.0, 0.0], "turnover": [1.0, 0.0]},
        index=pd.to_datetime(["2026-01-05", "2026-01-12"]),
    )
    m = metrics(per)
    assert m["retorno_total"] == pytest.approx(1.10 * 0.50 - 1)
    assert m["max_drawdown"] == pytest.approx(-0.50)
    assert m["turnover_medio"] == pytest.approx(0.25)
