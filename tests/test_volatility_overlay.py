import numpy as np
import pandas as pd
import pytest

from src.volatility.overlay import backtest, inverse_vol_weights, perf, vol_target_exposure


def test_vol_target_caps_exposure_at_one():
    e = vol_target_exposure(np.array([0.10, 0.30, np.nan]), target=0.15)
    assert e[0] == pytest.approx(1.0)  # abaixo da meta: sem alavancagem
    assert e[1] == pytest.approx(0.5)  # acima da meta: reduz
    assert e[2] == pytest.approx(1.0)  # sem previsão: exposição cheia


def test_inverse_vol_weights_sum_to_one_and_favor_low_vol():
    w = inverse_vol_weights(pd.Series({"A": 0.01, "B": 0.02, "C": np.nan}))
    assert w.sum() == pytest.approx(1.0)
    assert w["A"] > w["B"]
    assert "C" not in w.index


def test_backtest_charges_cost_on_turnover_and_uses_cash():
    idx = pd.bdate_range("2024-01-01", periods=6)
    rets = pd.DataFrame({"A": [0.0, 0.01, 0.01, 0.0, 0.0, 0.0]}, index=idx)
    cdi = pd.Series(0.0, index=idx)
    sched = {idx[0]: pd.Series({"A": 1.0})}
    out = backtest(sched, rets, cdi, cost_per_side=0.001)
    # custo de 0,1% na entrada (turnover 1.0) no dia de decisão; retorno de t+1 em diante
    assert out.iloc[0] == pytest.approx(0.01 - 0.001)
    assert out.iloc[1] == pytest.approx(0.01)


def test_backtest_half_exposure_earns_cash():
    idx = pd.bdate_range("2024-01-01", periods=3)
    rets = pd.DataFrame({"A": [0.0, 0.0, 0.0]}, index=idx)
    cdi = pd.Series(0.001, index=idx)
    out = backtest({idx[0]: pd.Series({"A": 0.5})}, rets, cdi, cost_per_side=0.0)
    assert out.iloc[0] == pytest.approx(0.0005)


def test_perf_drawdown():
    idx = pd.bdate_range("2024-01-01", periods=4)
    d = pd.Series([0.1, -0.5, 0.0, 0.0], index=idx)
    p = perf(d, pd.Series(0.0, index=idx))
    assert p["mdd"] == pytest.approx(-0.5)
