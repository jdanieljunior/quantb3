"""Purga e embargo do backtest walk-forward: nenhum rótulo futuro pode treinar o sinal."""

import numpy as np
import pandas as pd
import pytest

from src.backtest.walkforward import (
    BacktestData,
    BENCHMARK,
    build_training_panel,
    purge_cutoff_position,
    training_mask,
)


def _synthetic(n_days=120, n_tickers=6, seed=0, perturb_from=None):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2022-01-03", periods=n_days)
    logp = rng.normal(0.0005, 0.01, size=(n_days, n_tickers)).cumsum(axis=0)
    close = pd.DataFrame(10 * np.exp(logp), index=idx, columns=[f"T{i}" for i in range(n_tickers)])
    bench = pd.Series(100 * np.exp(rng.normal(0.0003, 0.008, n_days).cumsum()), index=idx)
    volumes = pd.DataFrame(rng.lognormal(12, 0.5, size=close.shape), index=idx, columns=close.columns)
    if perturb_from is not None:
        close = close.copy()
        bench = bench.copy()
        close.iloc[perturb_from:] = close.iloc[perturb_from:] * 1.7
        bench.iloc[perturb_from:] = bench.iloc[perturb_from:] * 0.6
    opens = close.copy()
    opens[BENCHMARK] = bench
    return BacktestData(close=close, opens=opens, volumes=volumes, bench_close=bench)


def test_cutoff_excludes_labels_that_end_within_the_embargo_window():
    # Linha p tem rótulo que termina em p + 10. Precisa terminar em s - 10 ou antes.
    s = 100
    kept = np.arange(0, s + 5)
    mask = training_mask(kept, s, purged=True)
    assert mask.sum() == purge_cutoff_position(s)  # 80 linhas: posições 0..79
    assert kept[mask].max() + 10 < s - 10
    assert (kept[~mask] + 10 >= s - 10).all()


def test_purged_mask_boundary_is_exact():
    s = 50
    p = np.array([s - 21, s - 20, s - 19])  # só o primeiro deve entrar
    assert list(training_mask(p, s, purged=True)) == [True, False, False]


def test_unpurged_mask_reproduces_current_code():
    s = 50
    p = np.array([s - 1, s, s + 1])
    assert list(training_mask(p, s, purged=False)) == [True, False, False]


def test_purged_training_set_does_not_change_when_future_prices_change():
    """Trocar preços a partir do sinal não pode alterar o treino purgado daquele sinal."""
    s = 100
    base = build_training_panel(_synthetic())
    changed = build_training_panel(_synthetic(perturb_from=s))

    keep_base = base[training_mask(base["pos"].values, s, purged=True)]
    keep_changed = changed[training_mask(changed["pos"].values, s, purged=True)]

    key = ["Data", "ticker"]
    a = keep_base.set_index(key).sort_index()
    b = keep_changed.set_index(key).sort_index()
    assert a.index.equals(b.index)
    pd.testing.assert_frame_equal(a, b)


def test_unpurged_training_set_does_see_future_prices():
    """Controle: sem purga, o treino usa rótulos que dependem de preços após o sinal."""
    s = 100
    base = build_training_panel(_synthetic())
    changed = build_training_panel(_synthetic(perturb_from=s))

    keep_base = base[training_mask(base["pos"].values, s, purged=False)].set_index(["Data", "ticker"]).sort_index()
    keep_changed = changed[training_mask(changed["pos"].values, s, purged=False)].set_index(["Data", "ticker"]).sort_index()
    common = keep_base.index.intersection(keep_changed.index)
    assert not np.allclose(keep_base.loc[common, "excess"], keep_changed.loc[common, "excess"])
