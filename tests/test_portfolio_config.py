"""Carteira configurável: padrões iguais à produção, peso por inverso da volatilidade e validação."""

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from src.model.ranking import build_target_portfolio

ROOT = Path(__file__).resolve().parents[1]


def _settings_in_clean_env(**env):
    base = {k: v for k, v in os.environ.items() if k not in ("N_POSITIONS", "PORTFOLIO_BAND", "PORTFOLIO_WEIGHTING")}
    base.update(env)
    code = ("from config.settings import N_POSITIONS, PORTFOLIO_BAND, PORTFOLIO_WEIGHTING, STICKY_BUFFER;"
            "print(N_POSITIONS, PORTFOLIO_BAND, PORTFOLIO_WEIGHTING, STICKY_BUFFER)")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=base,
                          capture_output=True, text=True)


def test_defaults_match_production():
    res = _settings_in_clean_env()
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["8", "4", "equal", "4"]


def test_env_flags_are_read_and_sticky_buffer_follows_band():
    res = _settings_in_clean_env(N_POSITIONS="15", PORTFOLIO_BAND="0", PORTFOLIO_WEIGHTING="inv_vol")
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["15", "0", "inv_vol", "0"]


@pytest.mark.parametrize("env", [
    {"PORTFOLIO_WEIGHTING": "risk_parity"},
    {"N_POSITIONS": "0"},
    {"PORTFOLIO_BAND": "-1"},
])
def test_invalid_flags_fail_at_import(env):
    res = _settings_in_clean_env(**env)
    assert res.returncode != 0
    assert "ValueError" in res.stderr


PRICES = pd.Series({"A": 10.0, "B": 10.0, "C": 10.0, "D": 10.0})


def test_equal_weighting_is_unchanged_default():
    default = build_target_portfolio(["A", "B", "C", "D"], PRICES, 8000.0, 8)
    explicit = build_target_portfolio(["A", "B", "C", "D"], PRICES, 8000.0, 8, weighting="equal")
    assert default == explicit == {"A": 100, "B": 100, "C": 100, "D": 100}


def test_inverse_vol_gives_calmer_stock_more_capital():
    vol = pd.Series({"A": 0.01, "B": 0.02})
    prices = pd.Series({"A": 10.0, "B": 10.0})
    w = build_target_portfolio(["A", "B"], prices, 3000.0, 2, weighting="inv_vol", volatility=vol)
    # 1/vol: 100 e 50 -> pesos 2/3 e 1/3 -> 2000 e 1000 reais -> 200 e 100 ações.
    assert w == {"A": 200, "B": 100}


def test_inverse_vol_requires_volatility_for_every_pick():
    with pytest.raises(ValueError, match="Volatilidade"):
        build_target_portfolio(["A", "B"], PRICES, 1000.0, 2, weighting="inv_vol",
                               volatility=pd.Series({"A": 0.01}))


def test_inverse_vol_rejects_non_positive_volatility():
    with pytest.raises(ValueError, match="Volatilidade"):
        build_target_portfolio(["A", "B"], PRICES, 1000.0, 2, weighting="inv_vol",
                               volatility=pd.Series({"A": 0.0, "B": 0.02}))


def test_unknown_weighting_is_rejected():
    with pytest.raises(ValueError, match="weighting inválido"):
        build_target_portfolio(["A"], PRICES, 1000.0, 1, weighting="xyz")
