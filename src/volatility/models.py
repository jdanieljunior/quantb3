"""Candidatas de volatilidade (M0..M4). Todas prevem a variância diária média do horizonte.

Só usam informação até t. Treino de modelos de painel (M2, M4) é purgado no walk-forward.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

EMBARGO = 10
EWMA_LAMBDA = 0.94


def naive_forecast(returns: pd.DataFrame, window: int = 21) -> pd.DataFrame:
    """M0: média de r² nos últimos ``window`` pregões."""
    return (returns ** 2).rolling(window, min_periods=window).mean()


def ewma_forecast(returns: pd.DataFrame, lam: float = EWMA_LAMBDA) -> pd.DataFrame:
    """M1: EWMA de r². σ²_t usa r_t; inicialização com média dos 21 primeiros pregões."""
    sq = (returns ** 2).to_numpy()
    out = np.full_like(sq, np.nan, dtype=float)
    for j in range(sq.shape[1]):
        col = sq[:, j]
        valid = np.where(~np.isnan(col))[0]
        if len(valid) < 21:
            continue
        start = valid[20]
        s2 = np.nanmean(col[valid[:21]])
        out[start, j] = s2
        for t in range(start + 1, len(col)):
            if np.isnan(col[t]):
                out[t, j] = np.nan
                s2 = np.nan
                continue
            if np.isnan(s2):
                s2 = col[t]
            s2 = lam * s2 + (1 - lam) * col[t]
            out[t, j] = s2
    return pd.DataFrame(out, index=returns.index, columns=returns.columns)


def garch_path(r_pct: np.ndarray, omega: float, alpha: float, gamma: float, beta: float) -> np.ndarray:
    """Variância condicional GJR(1,1) de um passo à frente, em %², causal.

    sigma2[t] é a previsão para t+1 feita com informação até t (r_t incluso).
    """
    n = len(r_pct)
    s2 = np.full(n, np.nan)
    valid = np.where(~np.isnan(r_pct))[0]
    if len(valid) == 0:
        return s2
    # inicia pela variância incondicional estimada
    p = alpha + gamma / 2 + beta
    uncond = omega / (1 - p) if p < 1 else np.nanvar(r_pct)
    cur = uncond
    for t in range(valid[0], n):
        x = r_pct[t]
        if np.isnan(x):
            s2[t] = np.nan
            cur = np.nan
            continue
        if np.isnan(cur):
            cur = uncond
        cur = omega + (alpha + gamma * (x < 0)) * x * x + beta * cur
        s2[t] = cur
    return s2


def garch_mean_horizon(sigma2_next_pct: np.ndarray, omega: float, alpha: float, gamma: float,
                       beta: float, horizon: int) -> np.ndarray:
    """Média em %² das variâncias de t+1..t+h a partir de σ²_{t+1} (previsão de 1 passo)."""
    p = alpha + gamma / 2 + beta
    uncond = omega / (1 - p)
    k = np.arange(horizon)
    weights = p ** k  # peso de σ²_{t+1} na previsão de t+1+k
    # E[σ²_{t+1+k}] = U + p^k (σ²_{t+1} − U); média sobre k=0..h-1
    avg = uncond + (sigma2_next_pct[:, None] - uncond) * weights[None, :]
    return avg.mean(axis=1)


def duan_factor(resid: np.ndarray) -> float:
    """Fator de smearing de Duan: média de exp(e)."""
    return float(np.mean(np.exp(resid)))


def purge_cutoff_pos(train_end_pos: int, horizon: int, embargo: int = EMBARGO) -> int:
    """Linhas com posição p ≤ esta podem treinar: rótulo em p+h termina antes de T−embargo."""
    return train_end_pos - embargo - horizon
