"""Alvos de volatilidade realizada e funções de liquidez causal."""
from __future__ import annotations

import numpy as np
import pandas as pd

LIQ_WINDOW = 63
MIN_HISTORY = 252
MIN_ADTV = 2_000_000.0


def log_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Log-retornos diários; sem preenchimento de lacunas."""
    return np.log(prices).diff()


def forward_rv(returns: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """Variância diária média realizada nos próximos ``horizon`` pregões.

    Valor em t usa r_{t+1..t+h}. Só serve como rótulo, nunca como feature.
    """
    sq = returns ** 2
    # soma dos próximos h valores: rolling forward = rolling para trás deslocado
    fwd = sq[::-1].rolling(horizon, min_periods=horizon).sum()[::-1].shift(-1)
    return fwd / horizon


def adtv(prices: pd.DataFrame, volumes: pd.DataFrame, window: int = LIQ_WINDOW) -> pd.DataFrame:
    """Mediana do volume financeiro dos últimos ``window`` pregões até t (causal)."""
    return (prices * volumes).rolling(window, min_periods=window // 2).median()


def eligible_mask(prices: pd.DataFrame, liquidity: pd.DataFrame,
                  min_history: int = MIN_HISTORY, min_adtv: float = MIN_ADTV) -> pd.DataFrame:
    """Elegibilidade em t: histórico suficiente e liquidez mínima, só com dados até t."""
    history = prices.notna().astype(int).cumsum()
    return (history >= min_history) & (liquidity >= min_adtv) & prices.notna()


def liquidity_band(liquidity: pd.DataFrame, eligible: pd.DataFrame) -> pd.DataFrame:
    """Faixa por data: 'Alta' (topo 1/3), 'Media', 'Baixa' entre os elegíveis do dia."""
    out = pd.DataFrame(index=liquidity.index, columns=liquidity.columns, dtype=object)
    for t in liquidity.index:
        row = liquidity.loc[t].where(eligible.loc[t])
        valid = row.dropna()
        if len(valid) == 0:
            continue
        ranks = valid.rank(pct=True, method="average")
        labels = np.where(ranks > 2 / 3, "Alta", np.where(ranks > 1 / 3, "Media", "Baixa"))
        out.loc[t, valid.index] = labels
    return out
