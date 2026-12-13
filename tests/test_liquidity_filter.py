"""Filtro de liquidez P10: limiar calculado por data, de forma causal."""

import numpy as np
import pandas as pd

from src.features.engineering import liquidity_threshold_by_date


def _volumes(values):
    values = np.asarray(values, dtype=float)
    index = pd.bdate_range("2026-12-01", periods=len(values))
    return pd.DataFrame(values, index=index, columns=[f"T{i}" for i in range(values.shape[1])])


def test_threshold_is_the_cross_sectional_p10_of_each_date():
    base = np.arange(1.0, 11.0)  # 10 tickers, volumes 1..10
    volumes = _volumes(np.vstack([base, base * 100, base * 1000, base * 10]))

    thresholds = liquidity_threshold_by_date(volumes, 0.10)

    assert list(thresholds.index) == list(volumes.index)
    np.testing.assert_allclose(thresholds.values, [1.9, 190.0, 1900.0, 19.0])


def test_threshold_does_not_use_future_dates():
    """Mudar volumes futuros não pode alterar o limiar de uma data passada."""
    rng = np.random.default_rng(0)
    original = rng.lognormal(10, 1, size=(4, 10))
    future_spike = original.copy()
    future_spike[3] *= 1_000  # apenas a última data muda

    before = liquidity_threshold_by_date(_volumes(original), 0.10)
    after = liquidity_threshold_by_date(_volumes(future_spike), 0.10)

    pd.testing.assert_series_equal(before.iloc[:3], after.iloc[:3])


def test_threshold_at_date_equals_threshold_computed_only_with_history_up_to_it():
    rng = np.random.default_rng(1)
    values = rng.lognormal(10, 1, size=(4, 10))
    full = liquidity_threshold_by_date(_volumes(values), 0.10)
    partial = liquidity_threshold_by_date(_volumes(values[:2]), 0.10)

    pd.testing.assert_series_equal(full.iloc[:2], partial)


def test_missing_volume_is_ignored_when_computing_the_date_threshold():
    base = np.arange(1.0, 11.0)
    values = np.vstack([base, base])
    values[1, 5:] = np.nan  # só 5 tickers com volume nesta data

    thresholds = liquidity_threshold_by_date(_volumes(values), 0.10)

    assert thresholds.iloc[0] == 1.9
    assert thresholds.iloc[1] == 1.4
