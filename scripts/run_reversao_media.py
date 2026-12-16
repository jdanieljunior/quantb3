"""Reversão à média de curto prazo (pré-registro de 16/12/2026).

Uso: python scripts/run_reversao_media.py <csv_cotacoes> <pasta_saida> <csv_estrategias_retornos>

Regras em docs/PREREGISTRO_REVERSAO_MEDIA_2026-12-16.md. Diário, sem treino de modelo.
Simulação só de pesquisa: nenhuma ordem real é enviada.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import CAPITAL, LIQ_PERCENTILE
from src.backtest.walkforward import BENCHMARK, CDI_RATE_YEAR, COST_PER_SIDE, load_prices
from src.features.engineering import liquidity_threshold_by_date

N_POS = 8
MAX_HOLD = 10
TAX_RATE = 0.15
ISENCAO_LIMITE = 20_000.0
CDI_DAILY = (1 + CDI_RATE_YEAR) ** (1 / 252) - 1
HOLDOUT_BASE = pd.Timestamp("2025-06-30")   # último pregão antes do holdout
STRESS_BASE = pd.Timestamp("2026-10-23")    # último pregão antes da janela 26-30/10
STRESS_END = pd.Timestamp("2026-10-30")
DEV_BASE = pd.Timestamp("2022-12-30")
C2_NAME = "C2 mom 12-1"
CANDIDATAS = ["R1 RSI2 Connors", "R2 Bollinger 20"]


def signals(data):
    """Sinais diários, todos com dados até o fechamento de cada data."""
    close, vol = data.close, data.volumes
    d = close.diff()
    gain = d.clip(lower=0).rolling(2).mean()
    loss = (-d.clip(upper=0)).rolling(2).mean()
    rsi2 = 100 - 100 / (1 + gain / loss)          # loss 0 gives RSI 100
    ma5 = close.rolling(5).mean()
    ma20 = close.rolling(20).mean()
    lower = ma20 - 2 * close.rolling(20).std()
    vol21 = vol.rolling(21).mean()
    thr = liquidity_threshold_by_date(vol21, LIQ_PERCENTILE)
    elig = vol21.ge(thr, axis=0).fillna(False)
    return {
        "R1 RSI2 Connors": dict(entry=rsi2 < 10, score=rsi2, exit=close > ma5, elig=elig),
        "R2 Bollinger 20": dict(entry=close < lower, score=close / lower - 1, exit=close > ma20, elig=elig),
    }


def simulate(data, sig, tax_mode: str = "base", cost_mult: float = 1.0):
    """Simula a carteira diária. Sinal no fechamento i, execução na abertura i+1.

    tax_mode: "base" (15% sobre lucro realizado do mês), "isencao" (só paga se vendas do mês
    passarem de R$ 20 mil na escala CAPITAL) ou "none" (sem imposto).
    Caixa rende CDI diário. Imposto mensal é pago do caixa; se faltar caixa, vende-se
    proporcionalmente (sem custo e sem imposto sobre essa venda; simplificação declarada).
    """
    cols = list(data.close.columns)
    O = data.opens[cols].ffill().fillna(data.close[cols]).values
    C = data.close[cols].values
    E = sig["entry"][cols].fillna(False).values.astype(bool)
    X = sig["exit"][cols].fillna(False).values.astype(bool)
    S = sig["score"][cols].values
    EL = sig["elig"][cols].values.astype(bool)
    cal = data.close.index
    n, nt = C.shape
    cost = COST_PER_SIDE * cost_mult

    cash, pos = 1.0, {}
    pend_exit, pend_entry = [], []
    mreal = msales = 0.0
    eq = np.full(n, np.nan)
    npos = np.zeros(n)
    expo = np.zeros(n)
    trades, taxes = [], 0.0
    start = 25

    for i in range(start, n):
        o = O[i]
        for k in pend_exit:
            if k not in pos:
                continue
            p = pos.pop(k)
            proceeds = p["units"] * o[k]
            c = proceeds * cost
            cash += proceeds - c
            pnl = proceeds - c - p["basis"]
            mreal += pnl
            msales += proceeds
            trades.append(dict(ticker=cols[k], entrada=cal[p["entry_i"]], saida=cal[i],
                               dias=i - p["entry_i"], ret_liq_custo=pnl / p["basis"]))
        pend_exit = []
        eq_open = cash + sum(p["units"] * o[k] for k, p in pos.items())
        for k in pend_entry:
            if len(pos) >= N_POS:
                break
            if k in pos or not o[k] > 0:
                continue
            v = min(eq_open / N_POS, cash / (1 + cost))
            if v <= 0:
                break
            c = v * cost
            cash -= v + c
            pos[k] = dict(units=v / o[k], basis=v + c, entry_i=i)
        pend_entry = []

        cash *= 1 + CDI_DAILY
        c_close = C[i]
        mv = sum(p["units"] * c_close[k] for k, p in pos.items())

        if i == n - 1 or cal[i + 1].month != cal[i].month:
            applies = tax_mode == "base" or (tax_mode == "isencao" and msales * CAPITAL > ISENCAO_LIMITE)
            tax = TAX_RATE * max(0.0, mreal) if (applies and tax_mode != "none") else 0.0
            if tax > 0:
                taxes += tax
                if tax > cash and mv > 0:
                    frac = min(1.0, (tax - cash) / mv)
                    for k, p in pos.items():
                        sold = p["units"] * frac
                        cash += sold * c_close[k]
                        p["units"] -= sold
                        p["basis"] *= 1 - frac
                    mv = sum(p["units"] * c_close[k] for k, p in pos.items())
                cash -= tax
            mreal = msales = 0.0

        eq[i] = cash + mv
        npos[i] = len(pos)
        expo[i] = mv / eq[i] if eq[i] > 0 else 0.0

        if i < n - 1:
            pend_exit = [k for k, p in pos.items() if X[i, k] or (i - p["entry_i"] >= MAX_HOLD)]
            cand = [k for k in range(nt) if E[i, k] and EL[i, k] and k not in pos and np.isfinite(S[i, k])]
            pend_entry = sorted(cand, key=lambda k: S[i, k])

    eq[:start] = 1.0
    out = pd.Series(eq, index=cal, name="eq")
    return out, pd.DataFrame(dict(n_pos=npos, exposicao=expo), index=cal), pd.DataFrame(trades), taxes


def bench_liquidated(data, base: pd.Timestamp, stop: pd.Timestamp | None = None) -> pd.Series:
    """BOVA11 comprado no início e vendido no fim: 15% sobre o ganho (IR de ETF, sem isenção)."""
    b = data.bench_close.loc[base:stop] if stop is not None else data.bench_close.loc[base:]
    g = b / b.iloc[0] - 1
    return (1 + g - TAX_RATE * g.clip(lower=0)).rename("bova11")


def c2_series(rows: pd.DataFrame, tax: bool) -> pd.Series:
    """Momentum C2 semanal, com imposto mensal aproximado sobre os períodos semanais."""
    eq, mg, pts = 1.0, 0.0, {}
    rows = rows.reset_index(drop=True)
    for j, r in rows.iterrows():
        g = eq * r["net"]
        eq += g
        mg += g
        last = j == len(rows) - 1 or rows.loc[j + 1, "next_exec"].month != r["next_exec"].month
        if last:
            if tax:
                eq -= TAX_RATE * max(0.0, mg)
            mg = 0.0
        pts[r["next_exec"]] = eq
    return pd.Series(pts).sort_index()


def daily_from_points(points: pd.Series, cal: pd.DatetimeIndex) -> pd.Series:
    return points.reindex(cal.union(points.index)).ffill().reindex(cal).fillna(1.0)


def stats(v: pd.Series) -> dict:
    v = v.dropna()
    r = v.pct_change().dropna()
    sd = r.std()
    return dict(
        retorno=v.iloc[-1] / v.iloc[0] - 1,
        mdd=(v / v.cummax() - 1).min(),
        vol_anual=sd * np.sqrt(252),
        sharpe_cdi=(r - CDI_DAILY).mean() / sd * np.sqrt(252) if sd > 0 else np.nan,
    )


def window(v: pd.Series, a: pd.Timestamp, b: pd.Timestamp | None = None) -> pd.Series:
    s = v.loc[a:] if b is None else v.loc[a:b]
    return s / s.iloc[0]


def main(csv_path: str, out_dir: str, est_path: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    cal = data.close.index
    sig = signals(data)

    est = pd.read_csv(est_path, parse_dates=["exec", "next_exec"])
    c2_rows = est[(est["carteira"] == C2_NAME) & (est["custo_x"] == 1.0)].sort_values("exec")
    c2_points = c2_series(c2_rows, tax=True)
    c2_notax = c2_series(c2_rows, tax=False)
    c2_daily = daily_from_points(c2_points, cal)
    c2_nt_daily = daily_from_points(c2_notax, cal)
    c2_2x = c2_series(est[(est["carteira"] == C2_NAME) & (est["custo_x"] == 2.0)].sort_values("exec"), tax=True)
    c2_2x_daily = daily_from_points(c2_2x, cal)

    series, trade_tables, daily = {}, {}, {}
    for name in CANDIDATAS:
        eq, det, tr, taxes = simulate(data, sig[name], tax_mode="base")
        series[name] = eq
        daily[name] = eq
        daily[f"{name} | exposicao"] = det["exposicao"]
        daily[f"{name} | n_pos"] = det["n_pos"]
        trade_tables[name] = tr
        series[f"{name} | sem imposto"] = simulate(data, sig[name], tax_mode="none")[0]
        series[f"{name} | custo 2x"] = simulate(data, sig[name], tax_mode="base", cost_mult=2.0)[0]
        series[f"{name} | isencao"] = simulate(data, sig[name], tax_mode="isencao")[0]
        series[f"{name} | imposto total"] = pd.Series(taxes, index=[cal[-1]])

    series["BOVA11 (liquidado no fim, IR 15%)"] = data.bench_close.loc[cal[0]:]
    series[f"{C2_NAME} (IR mensal aproximado)"] = c2_daily
    series[f"{C2_NAME} (sem imposto)"] = c2_nt_daily
    series[f"{C2_NAME} (custo 2x)"] = c2_2x_daily
    series["CDI (bruto, fixo 14,5%)"] = pd.Series((1 + CDI_DAILY) ** np.arange(len(cal)), index=cal)

    periods = {
        "holdout inteiro (veredito)": (HOLDOUT_BASE, None),
        "janela 26-30/10 isolada": (STRESS_BASE, STRESS_END),
        "desenvolvimento 2023-01 a 2025-06": (DEV_BASE, HOLDOUT_BASE),
        "ano 2023": (DEV_BASE, pd.Timestamp("2023-12-29")),
        "ano 2024": (pd.Timestamp("2023-12-29"), pd.Timestamp("2024-12-31")),
        "ano 2025": (pd.Timestamp("2024-12-31"), pd.Timestamp("2025-12-31")),
        "ano 2026 (ate 11/12)": (pd.Timestamp("2025-12-31"), None),
    }

    rows = []
    for label, (a, b) in periods.items():
        a = cal[cal.get_indexer([a], method="pad")[0]] if a not in cal else a
        for sname, v in series.items():
            if "imposto total" in sname:
                continue
            base_v = v.loc[a:] if b is None else v.loc[a:b]
            if base_v.empty:
                continue
            if sname.startswith("BOVA11"):
                w = bench_liquidated(data, a, b)
                s = stats(w)
            elif sname.startswith("CDI"):
                s = stats(window(v, a, b))
            else:
                s = stats(window(v, a, b))
            if len(base_v) < 120:  # janelas curtas: volatilidade e Sharpe anualizados não têm sentido
                s["vol_anual"] = np.nan
                s["sharpe_cdi"] = np.nan
            rows.append(dict(periodo=label, serie=sname, **s))
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "reversao_resumo.csv", index=False)

    daily_df = pd.DataFrame({k: v for k, v in daily.items()}, index=cal)
    daily_df.to_csv(out / "reversao_diario.csv", index_label="data")
    pd.concat([t.assign(carteira=k) for k, t in trade_tables.items()]).to_csv(out / "reversao_trades.csv", index=False)

    # Correlação com momentum nos períodos semanais C2 (sem imposto, mesmo calendário).
    c2_ret = c2_rows.set_index("next_exec")["net"]
    corr_rows = []
    for name in CANDIDATAS:
        nt_eq = simulate(data, sig[name], tax_mode="none")[0]
        for label, mask in [("holdout", c2_ret.index >= HOLDOUT_BASE), ("tudo", c2_ret.index >= DEV_BASE)]:
            idx = c2_ret.index[mask]
            ex = c2_rows.set_index("next_exec")["exec"].reindex(idx)
            rr = [nt_eq.loc[e2] / nt_eq.loc[e1] - 1 for e1, e2 in zip(ex, idx)]
            corr = np.corrcoef(rr, c2_ret.loc[idx].values)[0, 1] if len(idx) > 2 else np.nan
            corr_rows.append(dict(carteira=name, janela=label, n_periodos=len(idx),
                                  corr_com_momentum_C2=corr))
        bret = data.bench_close.pct_change()
        rr = nt_eq.pct_change()
        hold = rr.loc[HOLDOUT_BASE:].dropna()
        both = pd.concat([hold, bret.loc[hold.index]], axis=1).dropna()
        corr_rows.append(dict(carteira=name, janela="holdout diario x BOVA11 diario",
                              n_periodos=len(both),
                              corr_com_momentum_C2=np.corrcoef(both.iloc[:, 0], both.iloc[:, 1])[0, 1]))
    pd.DataFrame(corr_rows).to_csv(out / "reversao_correlacao.csv", index=False)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(pd.DataFrame(corr_rows).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    for name in CANDIDATAS:
        t = trade_tables[name]
        ho = t[t["saida"] >= HOLDOUT_BASE]
        print(name, "trades total", len(t), "holdout", len(ho),
              "acerto holdout", round((ho["ret_liq_custo"] > 0).mean(), 3) if len(ho) else None,
              "dias medios", round(ho["dias"].mean(), 2) if len(ho) else None,
              "imposto total (fracao do capital inicial)", round(series[f"{name} | imposto total"].iloc[0], 4))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
