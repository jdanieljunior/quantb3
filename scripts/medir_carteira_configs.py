"""Mede turnover, custo e retorno líquido de configurações da carteira no backtest purgado.

Uso: python scripts/medir_carteira_configs.py <csv_de_cotacoes> [pasta_saida]

Usa o score LGBM purgado (produção) e varre banda de troca, número de posições e peso.
Serve para medir rotação e custo. NÃO é prova de vantagem de retorno: o próprio
backtest (docs/RESULTADO_BACKTEST_PREGAO_LIMPO_2026-12-13.md) não mostra sinal robusto.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src.backtest.walkforward import (
    build_training_panel,
    build_weights,
    compute_scores,
    load_prices,
    metrics,
    realize,
    signal_dates,
)

HOLDOUT_START = pd.Timestamp("2025-07-01")
SCORE = "lgbm_purged"
BANDS = (0, 4, 8)
SIZES = (8, 15, 20)
WEIGHTINGS = ("equal", "inv_vol")


def main(csv_path: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = load_prices(csv_path)
    panel = build_training_panel(data)
    sigs = signal_dates(data)
    print(f"sinais: {len(sigs)}; painel: {len(panel)} linhas", flush=True)
    scores = compute_scores(data, panel, sigs)
    print(f"scores para {len(scores)} sinais", flush=True)

    rows = []
    for band in BANDS:
        for n in SIZES:
            for weighting in WEIGHTINGS:
                w = build_weights(scores, SCORE, n, weighting=weighting, band=band)
                for mult in (1.0, 2.0):
                    per = realize(w, data, cost_mult=mult)
                    per["signal"] = pd.to_datetime(per["signal"])
                    for label, sub in {
                        "completo": per,
                        "holdout": per[per["signal"] >= HOLDOUT_START],
                    }.items():
                        m = metrics(sub) if len(sub) else {}
                        rows.append(dict(
                            banda=band, n=n, peso=weighting, custo_x=mult, periodo=label,
                            turnover_medio_semana=m.get("turnover_medio"),
                            custo_medio_semana=sub["cost"].mean() if len(sub) else None,
                            custo_total=sub["cost"].sum() if len(sub) else None,
                            retorno_liquido_total=m.get("retorno_total"),
                            max_drawdown=m.get("max_drawdown"),
                            n_periodos=m.get("n_periodos"),
                        ))
                    print(f"banda={band} n={n} peso={weighting} custo_x={mult} feito", flush=True)

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "turnover_custo_configs.csv", index=False)
    pd.set_option("display.width", 250)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "resultados/carteira_configuravel_2026-12-13")
