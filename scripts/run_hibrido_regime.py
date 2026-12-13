"""Modelo híbrido por regime (pré-registro de 13/12/2026, docs/PREREGISTRO_HIBRIDO_REGIME_2026-12-13.md).

Uso: python scripts/run_hibrido_regime.py <csv> <pasta_saida>
Regime causal pelo BOVA11 (MM200 e MM50). Sem treino de modelo.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_estrategias_alternativas import (  # noqa: E402
    HOLDOUT_START, N_POS, BAND, overlaps_stress, realize, row, scores_at,
)
from config.settings import LIQ_PERCENTILE  # noqa: E402
from src.backtest.walkforward import BacktestData, load_prices, signal_dates, select_portfolio  # noqa: E402
from src.features.engineering import liquidity_threshold_by_date  # noqa: E402

CANDIDATAS = ["H1 regime puro", "H2 protecao parcial", "H3 lateral reduzida"]
MM_LONG, MM_SHORT, GAP = 200, 50, 1.03


def regime_at(bench: pd.Series, s: pd.Timestamp) -> str:
    """Regime no sinal s, só com BOVA11 até s."""
    b = bench.loc[:s]
    if len(b) < MM_LONG:
        return "sem_dados"
    mm_long = b.iloc[-MM_LONG:].mean()
    mm_short = b.iloc[-MM_SHORT:].mean()
    if b.iloc[-1] < mm_long:
        return "baixa"
    if mm_short >= GAP * mm_long:
        return "alta"
    return "lateral"


def build_weights(data: BacktestData, sigs: list) -> tuple[dict, pd.DataFrame]:
    vol21 = data.volumes.rolling(21).mean()
    thr = liquidity_threshold_by_date(vol21, LIQ_PERCENTILE)
    out = {name: {} for name in CANDIDATAS}
    prev = {name: [] for name in CANDIDATAS}
    reg_rows = []
    for s in sigs:
        reg = regime_at(data.bench_close, s)
        reg_rows.append(dict(signal=s, regime=reg))
        df = scores_at(data, s, vol21, thr)
        plan = {
            "H1 regime puro": {"alta": ("mom", 1.0), "lateral": ("vol", 1.0), "baixa": (None, 0.0)},
            "H2 protecao parcial": {"alta": ("mom", 1.0), "lateral": ("vol", 1.0), "baixa": ("vol", 0.5)},
            "H3 lateral reduzida": {"alta": ("mom", 1.0), "lateral": ("vol", 0.5), "baixa": (None, 0.0)},
        }
        if df.empty:
            for name in CANDIDATAS:
                out[name][s] = {}
                prev[name] = []
            continue
        ranked_mom = df["mom_12_1"]
        ranked_vol = -df["vol_252"]
        for name in CANDIDATAS:
            kind, frac = plan[name][reg]
            if kind is None:  # 100% em CDI: zera a carteira e a banda
                out[name][s] = {}
                prev[name] = []
                continue
            score = ranked_mom if kind == "mom" else ranked_vol
            full = select_portfolio(score, prev[name], N_POS, BAND)  # lista cheia de 8 ações
            # fração em ações; o resto fica em CDI (cash_weight_pass no realize)
            out[name][s] = {t: v * frac for t, v in full.items()}
            prev[name] = list(full)
    return out, pd.DataFrame(reg_rows)


def main(csv_path: str, out_dir: str) -> None:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    sigs = signal_dates(data)
    print(f"ações: {data.close.shape[1]}; sinais {sigs[0].date()} a {sigs[-1].date()}", flush=True)
    weights, regimes = build_weights(data, sigs)
    regimes.to_csv(out / "regimes_por_sinal.csv", index=False)

    rows, tables = [], []
    for name in CANDIDATAS:
        for mult in (1.0, 2.0):
            per = realize(weights[name], data, cost_mult=mult)
            per["signal"] = pd.to_datetime(per["signal"])
            per["carteira"], per["custo_x"] = name, mult
            tables.append(per.reset_index())
            ho = per[per["signal"] >= HOLDOUT_START]
            if mult == 2.0:
                rows.append(dict(carteira=name, custo_x=2.0, **row("holdout inteiro", ho)))
                continue
            st = overlaps_stress(per)
            rows.append(dict(carteira=name, custo_x=1.0, **row("holdout inteiro (veredito)", ho)))
            rows.append(dict(carteira=name, custo_x=1.0, **row("holdout sem janela 26-30/10", ho[~st.loc[ho.index].values])))
            rows.append(dict(carteira=name, custo_x=1.0, **row("janela 26-30/10 isolada", per[st])))
            rows.append(dict(carteira=name, custo_x=1.0, **row("desenvolvimento 2023-01 a 2025-06", per[per["signal"] < HOLDOUT_START])))
            for y in range(2023, 2027):
                sub = per[per["signal"].dt.year == y]
                if not sub.empty:
                    rows.append(dict(carteira=name, custo_x=1.0, **row(f"ano sinal {y}", sub)))

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "hibrido_resumo.csv", index=False)
    pd.concat(tables).to_csv(out / "hibrido_retornos_por_periodo.csv", index=False)
    ho_reg = regimes[regimes["signal"] >= HOLDOUT_START]["regime"].value_counts().rename("sinais_holdout")
    all_reg = regimes["regime"].value_counts().rename("sinais_total")
    print(pd.concat([all_reg, ho_reg], axis=1).fillna(0).astype(int).to_string(), flush=True)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
