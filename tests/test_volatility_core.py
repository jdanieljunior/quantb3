import numpy as np
import pandas as pd
import pytest

from src.volatility.metrics import diebold_mariano, log_mse, mincer_zarnowitz, qlike
from src.volatility.targets import adtv, eligible_mask, forward_rv, liquidity_band, log_returns


def _prices(n=40, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    r = rng.normal(0, 0.01, size=(n, 2))
    p = 10 * np.exp(np.cumsum(r, axis=0))
    return pd.DataFrame(p, index=idx, columns=["A", "B"])


def test_forward_rv_uses_only_future_returns():
    p = _prices()
    r = log_returns(p)
    rv = forward_rv(r, 5)
    # alterar r_t não pode mudar RV_t (que usa r_{t+1..t+5})
    r2 = r.copy()
    r2.iloc[10, 0] += 1.0
    rv2 = forward_rv(r2, 5)
    assert rv.iloc[10, 0] == pytest.approx(rv2.iloc[10, 0]) or np.isnan(rv.iloc[10, 0])
    # alterar r_{t+1} muda RV_t
    r3 = r.copy()
    r3.iloc[11, 0] += 1.0
    assert forward_rv(r3, 5).iloc[10, 0] != pytest.approx(rv.iloc[10, 0])


def test_forward_rv_is_mean_of_squares():
    p = _prices()
    r = log_returns(p)
    rv = forward_rv(r, 5)
    expected = (r.iloc[11:16, 0] ** 2).mean()
    assert rv.iloc[10, 0] == pytest.approx(expected)


def test_forward_rv_last_rows_are_nan():
    rv = forward_rv(log_returns(_prices()), 5)
    assert rv.iloc[-1].isna().all()


def test_liquidity_is_causal():
    p = _prices(n=120)
    v = pd.DataFrame(1e6, index=p.index, columns=p.columns)
    liq = adtv(p, v)
    v2 = v.copy()
    v2.iloc[100:] = 1e12  # futuro muito líquido
    liq2 = adtv(p, v2)
    assert liq.iloc[:100].equals(liq2.iloc[:100])


def test_eligibility_requires_history_and_liquidity():
    p = _prices(n=300)
    v = pd.DataFrame(1e6, index=p.index, columns=p.columns)
    liq = adtv(p, v)
    el = eligible_mask(p, liq, min_history=252, min_adtv=2_000_000)
    assert not el.iloc[:251].any().any()  # sem histórico
    assert el.iloc[260:].all().all()  # 1e6 * preço (~10) = 1e7 >= 2e6
    v_low = v * 0.1  # 1e5 * preço ~ 1e6 < 2e6
    assert not eligible_mask(p, adtv(p, v_low)).iloc[260:].any().any()


def test_liquidity_band_ranks_eligible_names():
    idx = pd.bdate_range("2020-01-01", periods=3)
    liq = pd.DataFrame({"A": [3.0] * 3, "B": [2.0] * 3, "C": [1.0] * 3}, index=idx)
    el = pd.DataFrame(True, index=idx, columns=liq.columns)
    band = liquidity_band(liq, el)
    assert list(band.iloc[0]) == ["Alta", "Media", "Baixa"]


def test_qlike_zero_at_perfect_and_positive_otherwise():
    assert qlike(2.0, 2.0) == pytest.approx(0.0)
    assert qlike(4.0, 2.0) > 0
    assert qlike(1.0, 2.0) > 0


def test_log_mse_zero_when_equal():
    assert log_mse(3.0, 3.0) == pytest.approx(0.0)


def test_mincer_zarnowitz_perfect_forecast():
    f = np.linspace(1, 5, 50)
    a, b, r2 = mincer_zarnowitz(f, f)
    assert a == pytest.approx(0.0, abs=1e-9)
    assert b == pytest.approx(1.0)
    assert r2 == pytest.approx(1.0)


def test_dm_detects_better_model_and_sign():
    rng = np.random.default_rng(1)
    good = rng.normal(1.0, 0.1, 500)
    bad = good + 0.5 + rng.normal(0, 0.1, 500)
    stat, p = diebold_mariano(good, bad, lag=5)
    assert stat < 0 and p < 0.001  # A (good) é melhor
    stat2, p2 = diebold_mariano(bad, good, lag=5)
    assert stat2 > 0 and p2 > 0.99


def test_dm_identical_is_nan():
    x = np.ones(100)
    stat, p = diebold_mariano(x, x, lag=5)
    assert np.isnan(stat)
