"""
QuantB3 — Métricas de performance do comparativo (patrimônio vs BOVA11 e CDI).

Funções puras: não acessam banco nem rede. Quem carrega os dados é o chamador
(dashboard ou job semanal), sempre com consultas somente leitura.

Convenções:
- Retornos são frações (0,10 = 10%); drawdowns são negativos.
- CDI é aproximação fixa (CDI_RATE_YEAR), igual ao backtest; não é série oficial do BCB.
- Turnover = (compras + vendas) / 2 / patrimônio médio do período.
- O IC realizado usa como base o último fechamento ANTERIOR à data do sinal,
  e o retorno até `horizon` pregões depois. Sinais sem horizonte completo ficam pendentes.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

CDI_RATE_YEAR = 0.145  # aproximação fixa; a série oficial do BCB não é usada aqui


def drawdown(values: pd.Series) -> pd.Series:
    """Queda em relação ao pico anterior (ou ao próprio ponto), como fração negativa."""
    if values.empty:
        return pd.Series(dtype=float, index=values.index)
    return values / values.cummax() - 1.0


def max_drawdown(values: pd.Series) -> float:
    """Pior drawdown do período, como fração negativa (0 se vazio)."""
    dd = drawdown(values)
    return float(dd.min()) if not dd.empty else 0.0


def cdi_curve(index: pd.DatetimeIndex, rate_year: float = CDI_RATE_YEAR) -> pd.Series:
    """Índice de CDI aproximado, base 1,0 no primeiro dia, capitalizado por dias corridos."""
    if len(index) == 0:
        return pd.Series(dtype=float)
    days = np.asarray((index - index[0]).days, dtype=float)
    return pd.Series((1.0 + rate_year) ** (days / 365.0), index=index)


def compare_period(equity: pd.Series, benchmark_close: pd.Series) -> dict:
    """
    Compara o patrimônio com BOVA11 e CDI no mesmo período.

    `equity` e `benchmark_close` são séries indexadas por data. O BOVA11 é alinhado
    ao calendário do patrimônio com forward fill (feriado sem cotação). Dias antes
    da primeira cotação do BOVA11 ficam de fora.
    """
    equity = equity.sort_index().astype(float)
    benchmark_close = benchmark_close.sort_index().astype(float)
    union = equity.index.union(benchmark_close.index)
    bova = benchmark_close.reindex(union).ffill().reindex(equity.index)
    common = equity.index[bova.notna().to_numpy()]
    eq = equity.loc[common]
    bv = bova.loc[common]

    if len(common) == 0:
        return {"n_dias": 0, "curvas": pd.DataFrame(), "erro": "Sem cotações do BOVA11 no período."}

    cdi = cdi_curve(pd.DatetimeIndex(common))
    curvas = pd.DataFrame(
        {
            "patrimonio": eq / eq.iloc[0] * 100.0,
            "bova11": bv / bv.iloc[0] * 100.0,
            "cdi": cdi.values * 100.0,
            "dd_patrimonio": drawdown(eq),
            "dd_bova11": drawdown(bv),
        },
        index=common,
    )

    ret_p = float(eq.iloc[-1] / eq.iloc[0] - 1.0)
    ret_b = float(bv.iloc[-1] / bv.iloc[0] - 1.0)
    ret_c = float(cdi.iloc[-1] - 1.0)
    return {
        "n_dias": int(len(common)),
        "inicio": common[0],
        "fim": common[-1],
        "ret_patrimonio": ret_p,
        "ret_bova11": ret_b,
        "ret_cdi": ret_c,
        "vs_bova11": ret_p - ret_b,
        "vs_cdi": ret_p - ret_c,
        "mdd_patrimonio": max_drawdown(eq),
        "mdd_bova11": max_drawdown(bv),
        "curvas": curvas,
        "erro": None,
    }


def turnover_and_costs(filled: pd.DataFrame, equity: pd.Series) -> dict:
    """Volume negociado, turnover e custos sobre ordens executadas no período."""
    if filled.empty:
        return {
            "volume_negociado": 0.0,
            "turnover": 0.0,
            "custos": 0.0,
            "custos_pct_patrimonio": 0.0,
            "ordens_executadas": 0,
        }
    avg_equity = float(equity.mean()) if not equity.empty else math.nan
    qty = filled["qty"].astype(float)
    price = filled["price"].astype(float)
    traded = float((qty * price).sum())
    costs = float(filled["cost"].fillna(0.0).astype(float).sum())
    return {
        "volume_negociado": traded,
        "turnover": traded / 2.0 / avg_equity if avg_equity else math.nan,
        "custos": costs,
        "custos_pct_patrimonio": costs / avg_equity if avg_equity else math.nan,
        "ordens_executadas": int(len(filled)),
    }


def cancel_rate(orders: pd.DataFrame) -> dict:
    """Taxa de cancelamento sobre ordens com desfecho (executadas ou canceladas)."""
    statuses = orders["status"] if not orders.empty else pd.Series(dtype=str)
    executadas = int((statuses == "FILLED").sum())
    canceladas = int((statuses == "CANCELLED").sum())
    terminal = executadas + canceladas
    return {
        "executadas": executadas,
        "canceladas": canceladas,
        "taxa": canceladas / terminal if terminal else math.nan,
    }


def realized_ic(signals: pd.DataFrame, closes: pd.DataFrame, horizon: int = 10) -> dict:
    """
    IC de Spearman entre o score do sinal e o retorno forward realizado.

    `signals` tem colunas signal_date, ticker, score. `closes` é largo: índice de
    datas, uma coluna por ticker. Um sinal só entra quando o horizonte completo
    já está nos dados; os demais são contados como pendentes.
    """
    por_data = []
    pendentes = 0
    if signals.empty or closes.empty:
        return _ic_result(por_data, pendentes)

    index = pd.DatetimeIndex(closes.index)
    for signal_date, grupo in signals.groupby("signal_date"):
        ts = pd.Timestamp(signal_date)
        pos = int(index.searchsorted(ts, side="left")) - 1
        if pos < 0 or pos + horizon >= len(index):
            pendentes += len(grupo)
            continue
        base = closes.iloc[pos]
        fwd = closes.iloc[pos + horizon] / base - 1.0
        scores = grupo.set_index("ticker")["score"].astype(float)
        juntos = pd.concat([scores.rename("score"), fwd.rename("fwd")], axis=1, join="inner").dropna()
        pendentes += len(grupo) - len(juntos)
        if len(juntos) < 3:
            continue
        ic = juntos["score"].corr(juntos["fwd"], method="spearman")
        if ic is not None and not math.isnan(ic):
            por_data.append({"signal_date": ts.date(), "ic": float(ic), "n": int(len(juntos))})
    return _ic_result(por_data, pendentes)


def _ic_result(por_data: list[dict], pendentes: int) -> dict:
    ics = [item["ic"] for item in por_data]
    return {
        "ic_medio": float(np.mean(ics)) if ics else None,
        "n_datas": len(ics),
        "sinais_avaliados": int(sum(item["n"] for item in por_data)),
        "sinais_pendentes": int(pendentes),
        "por_data": por_data,
    }


def runs_errors(runs: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Jobs com status de erro iniciados entre start (incl.) e end (incl., dia inteiro)."""
    cols = ["job", "started_at", "status"]
    if runs.empty:
        return pd.DataFrame(columns=cols)
    started = pd.to_datetime(runs["started_at"])
    mask = (
        (runs["status"] == "error")
        & (started >= pd.Timestamp(start))
        & (started < pd.Timestamp(end) + pd.Timedelta(days=1))
    )
    out = runs.loc[mask, cols].copy()
    out["started_at"] = pd.to_datetime(out["started_at"])
    return out.sort_values("started_at").reset_index(drop=True)


def window_from(series: pd.Series, start: pd.Timestamp) -> pd.Series:
    """Recorte a partir de `start`, mantendo o último ponto anterior como base."""
    series = series.sort_index()
    before = series[series.index < pd.Timestamp(start)]
    after = series[series.index >= pd.Timestamp(start)]
    return pd.concat([before.tail(1), after])
