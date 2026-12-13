"""Estratégias alternativas (pré-registro de 13/12/2026): baixa vol, momentum 12-1, baixo beta e defensiva com CDI.

Uso: python scripts/run_estrategias_alternativas.py <csv> <pasta_saida>
Regras em docs/PREREGISTRO_ESTRATEGIAS_ALTERNATIVAS_2026-12-13.md. Sem treino de modelo.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from config.settings import LIQ_PERCENTILE
from src.backtest.walkforward import (
    BENCHMARK, CDI_RATE_YEAR, COST_PER_SIDE, BacktestData, load_prices, metrics, select_portfolio, signal_dates,
)
from src.features.engineering import liquidity_threshold_by_date

HOLDOUT_START = pd.Timestamp("2025-07-01")
STRESS_START, STRESS_END = pd.Timestamp("2026-10-26"), pd.Timestamp("2026-10-30")
N_POS, BAND = 8, 4
CANDIDATAS = ["C1 baixa vol", "C2 mom 12-1", "C3 baixo beta", "C4 defensiva CDI"]


def cash_weight_pass(w: dict) -> float:
    return 1.0 - sum(w.values())


def scores_at(data: BacktestData, s: pd.Timestamp, vol21: pd.DataFrame, thr: pd.Series) -> pd.DataFrame:
    """Métricas causais no sinal s (só usa preços até s)."""
    close = data.close.loc[:s]
    rets = close.pct_change().iloc[-252:]
    bench_r = data.bench_close.loc[:s].pct_change().iloc[-252:]
    vol = rets.std()
    beta = rets.apply(lambda c: c.cov(bench_r)) / bench_r.var()
    mom = close.iloc[-22] / close.iloc[-253] - 1  # de t-252 até t-21
    df = pd.DataFrame({"vol_252": vol, "beta_252": beta, "mom_12_1": mom, "vol_21": vol21.loc[s]})
    df = df[(rets.count() >= 200)]
    df = df[vol21.loc[s].reindex(df.index) >= thr.loc[s]]
    return df.dropna()


def build_weights(data: BacktestData, sigs: list) -> dict:
    vol21 = data.volumes.rolling(21).mean()
    thr = liquidity_threshold_by_date(vol21, LIQ_PERCENTILE)
    bench_ma200 = data.bench_close.rolling(200).mean()
    out = {name: {} for name in CANDIDATAS}
    prev = {name: [] for name in CANDIDATAS}
    for s in sigs:
        df = scores_at(data, s, vol21, thr)
        if df.empty:
            for name in CANDIDATAS:
                out[name][s] = {}
                prev[name] = []
            continue
        picks = {
            "C1 baixa vol": -df["vol_252"],
            "C2 mom 12-1": df["mom_12_1"],
            "C3 baixo beta": -df["beta_252"],
        }
        for name, score in picks.items():
            w = select_portfolio(score, prev[name], N_POS, BAND)
            out[name][s] = w
            prev[name] = list(w)
        # C4: C1 com caixa em CDI quando BOVA11 está abaixo da média de 200 pregões
        in_risk_off = data.bench_close.loc[s] < bench_ma200.loc[s]
        w4 = {} if in_risk_off else out["C1 baixa vol"][s]
        out["C4 defensiva CDI"][s] = w4
        prev["C4 defensiva CDI"] = list(w4)
    return out


def realize(weights: dict, data: BacktestData, cost_mult: float = 1.0) -> pd.DataFrame:
    """Mesma convenção de walkforward.realize, com o peso restante em CDI (sem custo na troca com caixa)."""
    cal, cal_pos = data.cal, data.cal_pos
    opens = data.opens.ffill()
    sigs = sorted(weights)
    rows, prev_w = [], {}
    for k in range(len(sigs) - 1):
        s, s_next = sigs[k], sigs[k + 1]
        e, e_next = cal[cal_pos[s] + 1], cal[cal_pos[s_next] + 1]
        w = weights[s]
        names = set(w) | set(prev_w)
        turnover = sum(abs(w.get(t, 0.0) - prev_w.get(t, 0.0)) for t in names)
        cost = turnover * COST_PER_SIDE * cost_mult
        o0, o1 = opens.loc[e], opens.loc[e_next]
        days = (e_next - e).days
        cdi = (1 + CDI_RATE_YEAR) ** (days / 365) - 1
        gross = sum(wt * (o1[t] / o0[t] - 1) for t, wt in w.items()) + cash_weight_pass(w) * cdi
        bench = o1[BENCHMARK] / o0[BENCHMARK] - 1
        rows.append(dict(signal=s, exec=e, next_exec=e_next, days=days, gross=gross, cost=cost,
                         net=gross - cost, turnover=turnover, n_pos=len(w), bench=bench, cdi=cdi))
        prev_w = w
    per = pd.DataFrame(rows).set_index("exec")
    per.index.name = "exec"
    return per


def overlaps_stress(per: pd.DataFrame) -> pd.Series:
    return (per.index <= STRESS_END) & (per["next_exec"] >= STRESS_START)


def row(label: str, sub: pd.DataFrame) -> dict:
    m = metrics(sub)
    b = metrics(sub.assign(net=sub["bench"]))
    return dict(periodo=label, ret_liq=m.get("retorno_total"), bova11=b.get("retorno_total"),
                mdd=m.get("max_drawdown"), mdd_bova11=b.get("max_drawdown"),
                sharpe_cdi=m.get("sharpe_cdi"), turnover_medio=m.get("turnover_medio"),
                n_periodos=m.get("n_periodos"))


def main(csv_path: str, out_dir: str) -> None:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    sigs = signal_dates(data)
    print(f"ações: {data.close.shape[1]}; sinais {sigs[0].date()} a {sigs[-1].date()}; cal até {data.cal[-1].date()}", flush=True)
    weights = build_weights(data, sigs)

    rows, tables = [], []
    for name in CANDIDATAS:
        for mult in (1.0, 2.0):
            per = realize(weights[name], data, cost_mult=mult)
            per["signal"] = pd.to_datetime(per["signal"])
            per["carteira"], per["custo_x"] = name, mult
            tables.append(per.reset_index())
            if mult == 2.0:
                # só o custo 2x entra como linha própria no resumo abaixo
                ho2 = per[per["signal"] >= HOLDOUT_START]
                rows.append(dict(carteira=name, custo_x=2.0, **row("holdout inteiro", ho2)))
                continue
            st = overlaps_stress(per)
            ho = per[per["signal"] >= HOLDOUT_START]
            rows.append(dict(carteira=name, custo_x=1.0, **row("holdout inteiro (veredito)", ho)))
            rows.append(dict(carteira=name, custo_x=1.0, **row("holdout sem janela 26-30/10", ho[~st.loc[ho.index].values])))
            rows.append(dict(carteira=name, custo_x=1.0, **row("janela 26-30/10 isolada", per[st])))
            rows.append(dict(carteira=name, custo_x=1.0, **row("desenvolvimento 2023-01 a 2025-06", per[per["signal"] < HOLDOUT_START])))
            for y in range(2023, 2027):
                sub = per[per["signal"].dt.year == y]
                if not sub.empty:
                    rows.append(dict(carteira=name, custo_x=1.0, **row(f"ano sinal {y}", sub)))

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "estrategias_resumo.csv", index=False)
    pd.concat(tables).to_csv(out / "estrategias_retornos_por_periodo.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
