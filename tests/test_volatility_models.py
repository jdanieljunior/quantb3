import numpy as np
import pandas as pd
import pytest

from src.volatility.models import (
    ewma_forecast,
    garch_mean_horizon,
    garch_path,
    naive_forecast,
    purge_cutoff_pos,
)


def test_naive_uses_past_window_only():
    r = pd.DataFrame({"A": np.arange(1, 61, dtype=float)})
    f = naive_forecast(r, 21)
    assert f.iloc[20, 0] == pytest.approx((np.arange(1, 22) ** 2).mean())
    assert np.isnan(f.iloc[19, 0])


def test_ewma_is_causal():
    rng = np.random.default_rng(0)
    r = pd.DataFrame(rng.normal(0, 0.01, (200, 1)))
    f1 = ewma_forecast(r)
    r2 = r.copy()
    r2.iloc[150:] = 5.0
    f2 = ewma_forecast(r2)
    assert f1.iloc[:150].equals(f2.iloc[:150])


def test_garch_path_recursion_and_causality():
    x = np.array([1.0, -2.0, 0.5, 3.0])
    omega, alpha, gamma, beta = 0.1, 0.05, 0.1, 0.8
    s = garch_path(x, omega, alpha, gamma, beta)
    # s[1] = ω + (α + γ·1{x0<0})·x0² + β·s[0]; s[0] = ω + ... no passo inicial usa incondicional
    p = alpha + gamma / 2 + beta
    uncond = omega / (1 - p)
    s0 = omega + alpha * 1.0 + beta * uncond
    assert s[0] == pytest.approx(s0)
    s1 = omega + (alpha + gamma) * 4.0 + beta * s0
    assert s[1] == pytest.approx(s1)


def test_garch_horizon_mean_reverts_to_unconditional():
    omega, alpha, gamma, beta = 0.1, 0.05, 0.1, 0.8
    p = alpha + gamma / 2 + beta
    uncond = omega / (1 - p)
    one = np.array([uncond * 10])
    m1 = garch_mean_horizon(one, omega, alpha, gamma, beta, 1)
    assert m1[0] == pytest.approx(one[0])
    m_long = garch_mean_horizon(one, omega, alpha, gamma, beta, 500)
    assert m_long[0] < one[0] and m_long[0] > uncond


def test_purge_cutoff_leaves_embargo_and_horizon():
    # treino termina na posição T; rótulo de h=10 na posição p termina em p+10
    T = 500
    cut = purge_cutoff_pos(T, horizon=10, embargo=10)
    assert cut == 480
    assert cut + 10 <= T - 10  # rótulo termina pelo menos 10 pregões antes de T
