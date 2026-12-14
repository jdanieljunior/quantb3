"""Overlays de carteira: vol targeting e inverso da volatilidade. Pesquisa, não produção."""
from __future__ import annotations

import numpy as np
import pandas as pd

TARGET_VOL = 0.15   # volatilidade anual alvo (pré-registrada)
MAX_EXPOSURE = 1.0  # sem alavancagem
TRADING_DAYS = 252


def annualize_daily_var(daily_var):
    return np.sqrt(np.asarray(daily_var, float) * TRADING_DAYS)


def vol_target_exposure(sigma_ann, target: float = TARGET_VOL, cap: float = MAX_EXPOSURE):
    """Exposição em ações = min(cap, alvo/σ). Previsão indisponível → exposição cheia (cap)."""
    s = np.asarray(sigma_ann, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        e = np.minimum(cap, target / s)
    return np.where(np.isnan(e) | (s <= 0), cap, e)


def inverse_vol_weights(sigmas: pd.Series) -> pd.Series:
    """Pesos ∝ 1/σ somando 1, ignorando NaN e σ ≤ 0."""
    s = sigmas[(sigmas > 0) & sigmas.notna()]
    if s.empty:
        return pd.Series(dtype=float)
    w = 1 / s
    return w / w.sum()


def backtest(weights_by_date: dict, returns: pd.DataFrame, cdi_daily: pd.Series,
             cost_per_side: float) -> pd.Series:
    """Retorno diário líquido.

    weights_by_date: {data de decisão: Series de pesos em ações (soma ≤ 1)}.
    Decisão no fechamento de t; retorno de t+1 usa os pesos. O resto vai a CDI.
    Custo: cost_per_side × soma |Δw| no dia da decisão (valor negociado).
    """
    idx = returns.index
    out = pd.Series(0.0, index=idx)
    held = pd.Series(dtype=float)
    decisions = sorted(d for d in weights_by_date if d in idx)
    pos = {d: i for i, d in enumerate(idx)}
    cost_at = {}
    schedule = {}
    for d in decisions:
        new = weights_by_date[d].reindex(returns.columns).fillna(0.0)
        old = held.reindex(returns.columns).fillna(0.0)
        cost_at[d] = cost_per_side * float((new - old).abs().sum())
        held = new
        schedule[d] = new
    held = pd.Series(0.0, index=returns.columns)
    current_day = None
    for i, t in enumerate(idx[:-1]):
        if t in schedule:
            held = schedule[t]
        nxt = idx[i + 1]
        r_stocks = returns.loc[nxt].reindex(held.index).fillna(0.0)
        cash = 1.0 - held.sum()
        out.loc[nxt] = float((held * r_stocks).sum() + cash * cdi_daily.get(nxt, 0.0))
        if t in cost_at:
            out.loc[nxt] -= cost_at[t]
    return out.iloc[1:]


def perf(daily: pd.Series, cdi_daily: pd.Series) -> dict:
    """Retorno anual, volatilidade, Sharpe em excesso sobre CDI e drawdown máximo."""
    d = daily.dropna()
    n = len(d)
    if n < 2:
        return {}
    eq = (1 + d).cumprod()
    years = n / TRADING_DAYS
    cagr = eq.iloc[-1] ** (1 / years) - 1
    vol = d.std() * np.sqrt(TRADING_DAYS)
    ex = d - cdi_daily.reindex(d.index).fillna(0.0)
    sharpe = (ex.mean() * TRADING_DAYS) / (ex.std() * np.sqrt(TRADING_DAYS)) if ex.std() > 0 else np.nan
    mdd = float((eq / eq.cummax() - 1).min())
    return {"retorno_anual": float(cagr), "vol_anual": float(vol), "sharpe_excesso": float(sharpe), "mdd": mdd}
