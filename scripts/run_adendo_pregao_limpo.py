"""Adendo de 13/12/2026: holdout estendido, janela de estresse 26-30/10/2026 e baseline em dados novos.

Uso: python scripts/run_adendo_pregao_limpo.py <csv_novo> <pasta_saida>
Regras escritas antes em docs/ADENDO_PREREGISTRO_DADOS_NOVOS_2026-12-13.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src.backtest.walkforward import (
    build_training_panel, build_weights, compute_scores, load_prices, metrics, realize, signal_dates,
)

HOLDOUT_START = pd.Timestamp("2025-07-01")
NEW_DATA_START = pd.Timestamp("2026-08-03")
STRESS_START, STRESS_END = pd.Timestamp("2026-10-26"), pd.Timestamp("2026-10-30")


def overlaps_stress(per: pd.DataFrame) -> pd.Series:
    return (per.index <= STRESS_END) & (per["next_exec"] >= STRESS_START)


def line(label: str, m: dict, b: dict, c: dict) -> dict:
    return dict(
        periodo=label,
        liq_retorno_total=m.get("retorno_total"), liq_max_drawdown=m.get("max_drawdown"),
        bova11_retorno_total=b.get("retorno_total"), bova11_max_drawdown=b.get("max_drawdown"),
        cdi_aprox_retorno_total=c.get("retorno_total"), n_periodos=m.get("n_periodos"),
    )


def main(csv_path: str, out_dir: str) -> None:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    panel = build_training_panel(data)
    sigs = signal_dates(data)
    print(f"sinais {len(sigs)} ({sigs[0].date()} a {sigs[-1].date()}), cal até {data.cal[-1].date()}", flush=True)
    scores = compute_scores(data, panel, sigs)

    rows, tables = [], []
    for name, col, n, weighting in [
        ("LGBM purgado N=8 igual (primária)", "lgbm_purged", 8, "equal"),
        ("Baseline mom63+(-vol21) N=8 igual", "base_mom_vol", 8, "equal"),
    ]:
        w = build_weights(scores, col, n, weighting=weighting)
        for mult in (1.0, 2.0):
            per = realize(w, data, cost_mult=mult)
            per["signal"] = pd.to_datetime(per["signal"])
            per["carteira"], per["custo_x"] = name, mult
            per.index.name = "exec"
            tables.append(per.reset_index())
            stress = pd.Series(overlaps_stress(per), index=per.index)
            ho = per[per["signal"] >= HOLDOUT_START]
            views = {
                "holdout estendido (com janela)": ho,
                "holdout sem janela 26-30/10": ho[~stress.loc[ho.index].values],
                "dados novos (sinais >= 03/08/2026)": per[per["signal"] >= NEW_DATA_START],
            }
            for label, sub in views.items():
                if sub.empty:
                    continue
                m = metrics(sub); b = metrics(sub.assign(net=sub["bench"])); c = metrics(sub.assign(net=sub["cdi"]))
                rows.append(dict(carteira=name, custo_x=mult, **line(label, m, b, c)))

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "adendo_resumo.csv", index=False)
    pd.concat(tables).to_csv(out / "adendo_retornos_por_periodo.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    # Períodos da janela de estresse, para informação
    p = pd.concat(tables)
    p = p[(p.custo_x == 1.0) & p.carteira.str.startswith("LGBM")]
    print(p[overlaps_stress(p.set_index("exec"))][["exec", "next_exec", "net", "bench"]].to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
