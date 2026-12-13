"""
Backtest walk-forward do LightGBM Fwd10 com purga e embargo.

Regras (ver docs/BACKTEST_PREREGISTRO_PREGAO_LIMPO.md):
- sinal no primeiro pregão da semana, decisão com preços até o fechamento do sinal;
- execução na abertura do pregão seguinte; carteira mantida até a próxima execução;
- alvo = retorno forward de 10 pregões da ação menos o do BOVA11;
- treino só com linhas cujo rótulo termina ``EMBARGO_DAYS`` pregões antes do sinal;
- custos por lado (emolumentos + slippage) aplicados ao volume negociado.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd
import lightgbm as lgb

from config.settings import FEATURE_NAMES, FORWARD_DAYS, LGBM_PARAMS, LIQ_PERCENTILE, TRAIN_MIN_DAYS
from src.features.engineering import build_features, build_panel, liquidity_threshold_by_date

BENCHMARK = "BOVA11.SA"
NON_STOCKS = ("BOVA11.SA", "SMAL11.SA", "^BVSP")
PURGE_DAYS = FORWARD_DAYS  # 10 pregões: rótulo que termina depois do sinal sai do treino
EMBARGO_DAYS = 10          # margem extra de 10 pregões antes do sinal
BAND = 4                   # banda de troca: mantém nomes até o posto N + BAND
COST_PER_SIDE = 0.0003 + 0.0005  # emolumentos 0,03% + slippage 0,05% por lado
CDI_RATE_YEAR = 0.145      # aproximação fixa; a série oficial do BCB não estava acessível
MIN_TRAIN_ROWS = 1000


@dataclass
class BacktestData:
    close: pd.DataFrame        # ações (datas x tickers), fechamento ajustado
    opens: pd.DataFrame       # aberturas, inclui BOVA11
    volumes: pd.DataFrame     # ações
    bench_close: pd.Series    # BOVA11 fechamento

    @property
    def cal(self) -> pd.DatetimeIndex:
        return self.close.index

    @property
    def cal_pos(self) -> Dict[pd.Timestamp, int]:
        return {d: i for i, d in enumerate(self.cal)}


def load_prices(csv_path: str) -> BacktestData:
    """Lê o CSV longo (Data, ticker, O, H, L, C, V) e separa ações e benchmark."""
    df = pd.read_csv(csv_path, parse_dates=["Data"])

    def wide(col: str) -> pd.DataFrame:
        return df.pivot(index="Data", columns="ticker", values=col).sort_index()

    close, opens, volumes = wide("C"), wide("O"), wide("V")
    stocks = [c for c in close.columns if c not in NON_STOCKS]
    return BacktestData(
        close=close[stocks],
        opens=opens[stocks + [BENCHMARK]],
        volumes=volumes[stocks],
        bench_close=close[BENCHMARK],
    )


# ---------------------------------------------------------------------------
# Purga e embargo
# ---------------------------------------------------------------------------

def purge_cutoff_position(signal_pos: int, horizon: int = PURGE_DAYS, embargo: int = EMBARGO_DAYS) -> int:
    """Linhas com posição estritamente menor que este valor podem entrar no treino.

    A linha na posição p tem rótulo que termina na posição p + horizon. Exigir
    p < signal_pos - horizon - embargo garante que o rótulo termina pelo menos
    ``embargo`` pregões antes do sinal.
    """
    return signal_pos - horizon - embargo


def training_mask(row_pos: np.ndarray, signal_pos: int, purged: bool = True,
                  horizon: int = PURGE_DAYS, embargo: int = EMBARGO_DAYS) -> np.ndarray:
    """Máscara das linhas de treino para um sinal.

    ``purged=False`` reproduz o código atual (``Data < sinal``), que deixa rótulos
    ainda não realizados no treino. Serve só como referência do viés.
    """
    if purged:
        return row_pos < purge_cutoff_position(signal_pos, horizon, embargo)
    return row_pos < signal_pos


# ---------------------------------------------------------------------------
# Painel e features
# ---------------------------------------------------------------------------

def build_training_panel(data: BacktestData) -> pd.DataFrame:
    """Painel longo com features, fwd_10, excesso sobre BOVA11 e posição no calendário."""
    feats = build_features(data.close, data.volumes, data.bench_close)
    fwd = data.close.pct_change(FORWARD_DAYS).shift(-FORWARD_DAYS)
    bfwd = data.bench_close.pct_change(FORWARD_DAYS).shift(-FORWARD_DAYS)
    panel = build_panel(feats, fwd)
    panel["excess"] = panel["fwd_10"] - panel["Data"].map(bfwd)
    panel = panel.dropna(subset=["excess"]).reset_index(drop=True)
    panel["pos"] = panel["Data"].map(data.cal_pos).astype(int)
    return panel


def signal_dates(data: BacktestData, min_history_days: int = TRAIN_MIN_DAYS) -> List[pd.Timestamp]:
    """Primeiro pregão de cada semana, após o histórico mínimo de treino."""
    cal = data.cal
    start = cal[0] + pd.Timedelta(days=min_history_days)
    weeks = pd.Series(cal, index=cal).groupby(cal.to_period("W-SUN")).first()
    return [pd.Timestamp(d) for d in weeks.values if pd.Timestamp(d) >= start]


# ---------------------------------------------------------------------------
# Scores por sinal
# ---------------------------------------------------------------------------

def _snapshot(feats: Dict[str, pd.DataFrame], vol21: pd.DataFrame, thr: pd.Series,
              s: pd.Timestamp, stocks: Iterable[str]) -> pd.DataFrame:
    X = pd.DataFrame({n: feats[n].loc[s] for n in FEATURE_NAMES})
    X = X.reindex(list(stocks))
    X["vol_ma21"] = vol21.loc[s].reindex(X.index)
    X = X[X["vol_ma21"] >= thr.loc[s]]
    return X.dropna(subset=FEATURE_NAMES)


def compute_scores(data: BacktestData, panel: pd.DataFrame,
                   signals: List[pd.Timestamp], embargo: int = EMBARGO_DAYS,
                   fit_fn=None) -> Dict[pd.Timestamp, pd.DataFrame]:
    """Score de cada ação em cada sinal, para LGBM purgado, LGBM sem purga e baseline."""
    feats = build_features(data.close, data.volumes, data.bench_close)
    vol21 = data.volumes.rolling(21).mean()
    thr = liquidity_threshold_by_date(vol21, LIQ_PERCENTILE)
    stocks = list(data.close.columns)
    cal_pos = data.cal_pos
    out: Dict[pd.Timestamp, pd.DataFrame] = {}

    for s in signals:
        X = _snapshot(feats, vol21, thr, s, stocks)
        if X.empty:
            continue
        sp = cal_pos[s]
        scores = pd.DataFrame(index=X.index)
        for purged, name in [(True, "lgbm_purged"), (False, "lgbm_unpurged")]:
            mask = training_mask(panel["pos"].values, sp, purged=purged, embargo=embargo)
            train = panel.loc[mask]
            if len(train) < MIN_TRAIN_ROWS:
                continue
            model = lgb.LGBMRegressor(**LGBM_PARAMS).fit(train[FEATURE_NAMES].values, train["excess"].values)
            scores[name] = model.predict(X[FEATURE_NAMES].values)
        scores["base_mom_vol"] = X["mom_63"].rank(pct=True) + (-X["vol_21"]).rank(pct=True)
        scores["vol_21"] = X["vol_21"]
        out[s] = scores
    return out


# ---------------------------------------------------------------------------
# Carteira
# ---------------------------------------------------------------------------

def select_portfolio(scores: pd.Series, prev: List[str], n: int, band: int = BAND,
                     vol: Optional[pd.Series] = None, weighting: str = "equal") -> Dict[str, float]:
    """Escolhe até ``n`` ações com banda de troca e aplica pesos.

    Um nome já na carteira só sai se cair para o posto ``n + band`` ou abaixo.
    """
    ranked = scores.dropna().sort_values(ascending=False).index.tolist()
    rank = {t: i for i, t in enumerate(ranked)}
    keep = sorted((t for t in prev if t in rank and rank[t] < n + band), key=lambda t: rank[t])[:n]
    chosen = list(keep)
    for t in ranked:
        if len(chosen) >= n:
            break
        if t not in chosen:
            chosen.append(t)
    if not chosen:
        return {}
    if weighting == "inv_vol":
        inv = 1.0 / vol.reindex(chosen)
        w = inv / inv.sum()
        return w.to_dict()
    return {t: 1.0 / len(chosen) for t in chosen}


def build_weights(scores_by_signal: Dict[pd.Timestamp, pd.DataFrame], column: str, n: int,
                  weighting: str = "equal", band: int = BAND) -> Dict[pd.Timestamp, Dict[str, float]]:
    weights: Dict[pd.Timestamp, Dict[str, float]] = {}
    prev: List[str] = []
    for s in sorted(scores_by_signal):
        sc = scores_by_signal[s]
        if column not in sc:
            weights[s] = {}
            prev = []
            continue
        w = select_portfolio(sc[column], prev, n, band, sc["vol_21"], weighting)
        weights[s] = w
        prev = list(w)
    return weights


# ---------------------------------------------------------------------------
# Retornos realizados
# ---------------------------------------------------------------------------

def realize(weights: Dict[pd.Timestamp, Dict[str, float]], data: BacktestData,
            cost_mult: float = 1.0) -> pd.DataFrame:
    """Retorno líquido por período, da execução de um sinal até a próxima.

    Trades ocorrem na abertura do pregão seguinte ao sinal. Não há reajuste de
    pesos pelo drift entre rebalanceamentos (aproximação declarada).
    """
    cal, cal_pos = data.cal, data.cal_pos
    opens = data.opens.ffill()
    sigs = sorted(weights)
    rows = []
    prev_w: Dict[str, float] = {}
    for k in range(len(sigs) - 1):
        s, s_next = sigs[k], sigs[k + 1]
        e = cal[cal_pos[s] + 1]
        e_next = cal[cal_pos[s_next] + 1]
        w = weights[s]
        names = set(w) | set(prev_w)
        turnover = sum(abs(w.get(t, 0.0) - prev_w.get(t, 0.0)) for t in names)
        cost = turnover * COST_PER_SIDE * cost_mult
        o0, o1 = opens.loc[e], opens.loc[e_next]
        gross = sum(wt * (o1[t] / o0[t] - 1) for t, wt in w.items())
        bench = o1[BENCHMARK] / o0[BENCHMARK] - 1
        days = (e_next - e).days
        rows.append(dict(signal=s, exec=e, next_exec=e_next, days=days,
                         gross=gross, cost=cost, net=gross - cost,
                         turnover=turnover, n_pos=len(w), bench=bench,
                         cdi=(1 + CDI_RATE_YEAR) ** (days / 365) - 1))
        prev_w = w
    return pd.DataFrame(rows).set_index("exec")


def metrics(per: pd.DataFrame, col: str = "net") -> Dict[str, float]:
    """Métricas de um conjunto de períodos (retorno, drawdown, risco e turnover)."""
    r = per[col].astype(float)
    if r.empty:
        return {}
    eq = (1 + r).cumprod()
    years = per["days"].sum() / 365
    total = eq.iloc[-1] - 1
    dd = eq / eq.cummax() - 1
    ppy = len(r) / years if years > 0 else 52
    excess = r - per["cdi"]
    sd = r.std()
    return dict(
        retorno_total=total,
        cagr=(1 + total) ** (1 / years) - 1 if years > 0 and eq.iloc[-1] > 0 else np.nan,
        max_drawdown=dd.min(),
        vol_anual=sd * np.sqrt(ppy),
        sharpe_cdi=excess.mean() / sd * np.sqrt(ppy) if sd > 0 else np.nan,
        turnover_medio=per["turnover"].mean() / 2,
        n_periodos=len(r),
    )
