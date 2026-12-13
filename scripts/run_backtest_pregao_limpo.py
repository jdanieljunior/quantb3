"""Roda o backtest walk-forward com purga, custos e banda, e grava os resultados.

Uso: python scripts/run_backtest_pregao_limpo.py <caminho_do_csv> [pasta_saida]
Regra de sucesso e desenho: docs/BACKTEST_PREREGISTRO_PREGAO_LIMPO.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src.backtest.walkforward import (
    BENCHMARK,
    build_training_panel,
    build_weights,
    compute_scores,
    load_prices,
    metrics,
    realize,
    signal_dates,
)

HOLDOUT_START = pd.Timestamp("2025-07-01")

PORTFOLIOS = [
    # (nome, coluna do score, n, pesos)  — a primeira é a candidata da regra de sucesso
    ("LGBM purgado N=8 igual", "lgbm_purged", 8, "equal"),
    ("LGBM sem purga N=8 igual", "lgbm_unpurged", 8, "equal"),
    ("LGBM purgado N=8 inv-vol", "lgbm_purged", 8, "inv_vol"),
    ("LGBM purgado N=15 igual", "lgbm_purged", 15, "equal"),
    ("LGBM purgado N=20 igual", "lgbm_purged", 20, "equal"),
    ("LGBM purgado N=15 inv-vol", "lgbm_purged", 15, "inv_vol"),
    ("LGBM purgado N=20 inv-vol", "lgbm_purged", 20, "inv_vol"),
    ("Baseline mom63+(-vol21) N=8 igual", "base_mom_vol", 8, "equal"),
    ("Baseline mom63+(-vol21) N=15 inv-vol", "base_mom_vol", 15, "inv_vol"),
]


def ic_summary(panel: pd.DataFrame, scores_by_signal: dict, column: str) -> dict:
    ics = []
    for s, sc in scores_by_signal.items():
        if column not in sc:
            continue
        g = panel[panel["Data"] == s].set_index("ticker")
        common = sc.index.intersection(g.index)
        if len(common) < 20:
            continue
        ics.append(spearmanr(sc.loc[common, column], g.loc[common, "excess"]).correlation)
    s = pd.Series(ics).dropna()
    return dict(IC_medio=s.mean(), IC_t=s.mean() / (s.std() / np.sqrt(len(s))), n=len(s))


def main(csv_path: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    panel = build_training_panel(data)
    sigs = signal_dates(data)
    print(f"sinais: {len(sigs)} ({sigs[0].date()} a {sigs[-1].date()}); painel: {len(panel)} linhas", flush=True)

    scores = compute_scores(data, panel, sigs)
    print(f"scores calculados para {len(scores)} sinais", flush=True)

    rows, per_all = [], []
    for name, col, n, weighting in PORTFOLIOS:
        w = build_weights(scores, col, n, weighting=weighting)
        for mult in (1.0, 2.0):
            per = realize(w, data, cost_mult=mult)
            per["signal"] = pd.to_datetime(per["signal"])
            per["portfolio"], per["cost_mult"] = name, mult
            per_all.append(per.reset_index())
            periods = {
                "completo": per,
                "desenvolvimento": per[per["signal"] < HOLDOUT_START],
                "holdout": per[per["signal"] >= HOLDOUT_START],
            }
            for label, sub in periods.items():
                m = metrics(sub)
                b = metrics(sub.assign(net=sub["bench"]))
                c = metrics(sub.assign(net=sub["cdi"]))
                rows.append(dict(
                    carteira=name, custo_x=mult, periodo=label,
                    **{f"liq_{k}": v for k, v in m.items()},
                    bova11_retorno_total=b.get("retorno_total"),
                    bova11_max_drawdown=b.get("max_drawdown"),
                    cdi_retorno_total=c.get("retorno_total"),
                ))

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "resumo_metricas.csv", index=False)
    pd.concat(per_all).to_csv(out / "retornos_por_periodo.csv", index=False)

    ic_rows = []
    for col, nm in [("lgbm_purged", "LGBM purgado"), ("lgbm_unpurged", "LGBM sem purga"), ("base_mom_vol", "Baseline mom63+(-vol21)")]:
        ic_rows.append(dict(modelo=nm, **ic_summary(panel, scores, col)))
    pd.DataFrame(ic_rows).to_csv(out / "ic_por_sinal.csv", index=False)

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    show = summary[["carteira", "custo_x", "periodo", "liq_retorno_total", "liq_cagr", "liq_max_drawdown",
                    "liq_sharpe_cdi", "liq_turnover_medio", "bova11_retorno_total", "bova11_max_drawdown",
                    "cdi_retorno_total", "liq_n_periodos"]]
    print(show.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(pd.DataFrame(ic_rows).to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "resultados/backtest_pregao_limpo_2026-12-13")
