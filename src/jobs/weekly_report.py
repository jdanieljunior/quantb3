"""
QuantB3 — Relatório semanal (somente leitura no banco).

Lê patrimônio, ordens, sinais e jobs, calcula as métricas da semana e envia o
texto por Telegram e e-mail. Não grava nada no banco: não usa start_run,
finish_run, log_notification nem qualquer INSERT/UPDATE.
"""

from __future__ import annotations

import html
import logging
import sys
from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from src.jobs.signal_schedule import BRAZIL_TZ
from src.reporting.performance import (
    cancel_rate,
    compare_period,
    realized_ic,
    runs_errors,
    turnover_and_costs,
    window_from,
)
from src.reporting.weekly_report import build_weekly_report

logger = logging.getLogger(__name__)

BENCHMARK = "BOVA11.SA"
HISTORICO_DIAS = 182  # ~26 semanas para o IC de referência
HORIZONTE = 10
JANELA_PRECOS_DIAS = 30  # folga para o horizonte do IC


def _series_by_date(df: pd.DataFrame, column: str) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    return pd.Series(df[column].astype(float).values, index=pd.to_datetime(df["date"]).values).sort_index()


def montar_dados_semana(
    today: date,
    equity_df: pd.DataFrame,
    prices_long: pd.DataFrame,
    orders_df: pd.DataFrame,
    signals_df: pd.DataFrame,
    runs_df: pd.DataFrame,
) -> dict:
    """Calcula todas as seções do relatório a partir de tabelas já lidas (sem banco)."""
    hoje = pd.Timestamp(today)
    semana_ini = hoje - pd.Timedelta(days=7)
    hist_ini = hoje - pd.Timedelta(days=HISTORICO_DIAS)

    # Patrimônio e comparação com BOVA11/CDI na semana
    eq = pd.Series(
        equity_df["equity"].astype(float).values,
        index=pd.to_datetime(equity_df["date"]).values,
    ).sort_index() if not equity_df.empty else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    eq_semana = window_from(eq, semana_ini) if not eq.empty else eq
    bova = _series_by_date(prices_long[prices_long["ticker"] == BENCHMARK], "c") if not prices_long.empty else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    bova_semana = window_from(bova, semana_ini) if not bova.empty else bova
    semana = compare_period(eq_semana, bova_semana) if not eq_semana.empty else {
        "n_dias": 0, "erro": "Sem snapshot de patrimônio na semana.",
    }

    # Ordens da semana (por data de execução)
    orders = orders_df.copy()
    if not orders.empty:
        orders["exec_date"] = pd.to_datetime(orders["exec_date"])
        orders = orders[(orders["exec_date"] >= semana_ini) & (orders["exec_date"] <= hoje)]
    filled = orders[orders["status"] == "FILLED"] if not orders.empty else orders
    custos_ops = turnover_and_costs(filled, eq_semana)
    cancelamento = cancel_rate(orders)

    # Preços em formato largo para o IC realizado
    if prices_long.empty:
        closes = pd.DataFrame()
    else:
        recorte = prices_long[pd.to_datetime(prices_long["date"]) >= hist_ini - pd.Timedelta(days=JANELA_PRECOS_DIAS)]
        closes = recorte.pivot(index="date", columns="ticker", values="c").sort_index()
        closes.index = pd.to_datetime(closes.index)

    sinais = signals_df.copy()
    if not sinais.empty:
        sinais["signal_date"] = pd.to_datetime(sinais["signal_date"])
        sinais = sinais[sinais["signal_date"] <= hoje]
    ic_semana = realized_ic(sinais[sinais["signal_date"] >= semana_ini] if not sinais.empty else sinais, closes, HORIZONTE)
    ic_historico = realized_ic(sinais[sinais["signal_date"] >= hist_ini] if not sinais.empty else sinais, closes, HORIZONTE)

    erros = runs_errors(runs_df, semana_ini, hoje)

    if eq.empty:
        patrimonio, patrimonio_data = None, None
    else:
        patrimonio, patrimonio_data = float(eq.iloc[-1]), eq.index[-1].date()

    return {
        "data_ref": today,
        "patrimonio": patrimonio,
        "patrimonio_data": patrimonio_data,
        "semana": semana,
        "custos_ops": custos_ops,
        "cancelamento": cancelamento,
        "erros": erros,
        "ic_semana": ic_semana,
        "ic_historico": ic_historico,
    }


def coletar_dados_semana(today: date) -> dict:
    """Lê o banco em modo somente leitura e monta os dados do relatório."""
    from src.db.repositories import get_equity_curve, get_orders, get_prices, get_runs, get_signals_between

    inicio = today - timedelta(days=HISTORICO_DIAS + JANELA_PRECOS_DIAS)
    equity_df = get_equity_curve()
    prices_long = get_prices(start_date=inicio, end_date=today)
    orders_df = pd.DataFrame(get_orders(start_date=today - timedelta(days=7), end_date=today))
    signals_df = pd.DataFrame(get_signals_between(today - timedelta(days=HISTORICO_DIAS), today))
    runs_df = pd.DataFrame(get_runs(limit=300))
    return montar_dados_semana(today, equity_df, prices_long, orders_df, signals_df, runs_df)


def run_weekly_report(today: Optional[date] = None) -> int:
    """Gera o relatório e envia por Telegram e e-mail. Retorna 0 se algum canal entregou."""
    from src.notify.email_reports import safe_html, weekly_report_html
    from src.notify.email_sender import send_email
    from src.notify.telegram_sender import send_message

    today = today or datetime.now(BRAZIL_TZ).date()
    dados = coletar_dados_semana(today)
    texto = build_weekly_report(dados)
    print(texto)

    ok_telegram = send_message(html.escape(texto), parse_mode="HTML")
    ok_email = send_email(
        f"[QuantB3] Relatório semanal {today:%d/%m/%Y}", texto, safe_html(weekly_report_html, dados=dados),
    )
    if not (ok_telegram or ok_email):
        logger.error("Relatório semanal não foi entregue por nenhum canal.")
        return 1
    if not ok_telegram:
        logger.warning("Telegram não confirmou o relatório semanal.")
    if not ok_email:
        logger.warning("E-mail não confirmou o relatório semanal.")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(run_weekly_report())
