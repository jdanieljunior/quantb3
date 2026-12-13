"""
QuantB3 — Texto do relatório semanal (somente formatação).

Recebe um dicionário já calculado pelo job e devolve texto em português.
Não consulta banco nem envia nada.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Optional

import pandas as pd

HORIZON_PREGOES = 10


def _brl(value: Optional[float]) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    formatted = f"{abs(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if value < 0 else ''}R$ {formatted}"


def _pct(value: Optional[float], signed: bool = True) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    text = f"{value * 100:+.2f}%" if signed else f"{value * 100:.1f}%"
    return text.replace(".", ",")


def _pp(value: Optional[float]) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value * 100:+.2f}".replace(".", ",") + " p.p."


def _date(value: Any) -> str:
    return pd.Timestamp(value).strftime("%d/%m/%Y") if value is not None else "—"


def _ic_line(ic: dict) -> str:
    if ic.get("ic_medio") is None:
        return (
            f"aguardando {HORIZON_PREGOES} pregões após o sinal "
            f"({ic.get('sinais_pendentes', 0)} sinais pendentes)"
        )
    return (
        f"{ic['ic_medio']:.3f}".replace(".", ",")
        + f" em {ic['n_datas']} datas ({ic['sinais_avaliados']} sinais avaliados, "
        + f"{ic.get('sinais_pendentes', 0)} pendentes)"
    )


def build_weekly_report(dados: dict) -> str:
    """Monta o texto do relatório semanal a partir dos números já calculados."""
    semana = dados["semana"]
    ops = dados["custos_ops"]
    canc = dados["cancelamento"]
    erros: pd.DataFrame = dados["erros"]

    linhas = [
        f"QuantB3 — Relatório semanal (até {_date(dados['data_ref'])})",
        "Operação simulada, sem capital real.",
        "",
        "PATRIMÔNIO",
        f"Patrimônio em {_date(dados['patrimonio_data'])}: {_brl(dados['patrimonio'])}",
    ]

    if semana.get("erro"):
        linhas.append(f"Comparação com BOVA11 e CDI indisponível: {semana['erro']}")
    else:
        linhas += [
            f"Na semana ({_date(semana['inicio'])} a {_date(semana['fim'])}): "
            f"patrimônio {_pct(semana['ret_patrimonio'])}",
            f"BOVA11 {_pct(semana['ret_bova11'])} | CDI aprox. {_pct(semana['ret_cdi'])}",
            f"Diferença: {_pp(semana['vs_bova11'])} vs BOVA11 | {_pp(semana['vs_cdi'])} vs CDI",
            f"Pior drawdown no período: patrimônio {_pct(semana['mdd_patrimonio'], signed=False)}, "
            f"BOVA11 {_pct(semana['mdd_bova11'], signed=False)}",
        ]

    linhas += [
        "",
        "OPERAÇÕES DA SEMANA",
        f"Ordens executadas: {ops['ordens_executadas']} | volume {_brl(ops['volume_negociado'])}",
        f"Turnover: {_pct(ops['turnover'], signed=False)} | custos {_brl(ops['custos'])} "
        f"({_pct(ops['custos_pct_patrimonio'], signed=False)} do patrimônio)",
        f"Ordens canceladas: {canc['canceladas']} de {canc['executadas'] + canc['canceladas']} "
        f"com desfecho (taxa {_pct(canc['taxa'], signed=False)})",
        "",
        "SAÚDE DOS JOBS",
    ]

    if erros.empty:
        linhas.append("Nenhum job com erro na semana.")
    else:
        for _, row in erros.iterrows():
            quando = pd.Timestamp(row["started_at"]).strftime("%d/%m %H:%M")
            linhas.append(f"Erro: {row['job']} em {quando}")

    linhas += [
        "",
        "QUALIDADE DO SINAL (IC de Spearman, score vs retorno forward realizado)",
        f"Sinais desta semana: {_ic_line(dados['ic_semana'])}",
        f"Histórico recente: IC {_ic_line(dados['ic_historico'])}",
        "",
        "CDI é aproximação fixa de 14,5% a.a., não a série oficial do BCB.",
    ]
    return "\n".join(linhas)
