"""Corpo HTML dos e-mails do QuantB3: sinais, notas, reconciliação e relatório semanal.

Cada função recebe os mesmos dados do gerador de texto correspondente e devolve
um documento HTML completo. O texto simples continua sendo enviado junto, como
alternativa. Os números são calculados aqui com as mesmas fórmulas do texto.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from config.settings import ORDER_CASH_BUFFER_PCT, SIMULATION_LABEL, STOP_PCT, TAKE_RR
from src.jobs.trading_calendar import next_b3_trading_day
from src.model.ranking import estimate_order_cash
from src.notify.email_html import Cell, badge, bullets, callout, kpi_row, page, paragraph, section, spacer, table
from src.reporting.signal_report import format_currency
from src.reporting.weekly_report import _brl, _ic_line, _pct, _pp

logger = logging.getLogger(__name__)

PRODUCT = "QuantB3"
SIDE_LABEL = {"BUY": "COMPRA", "SELL": "VENDA", "STOP": "STOP", "TAKE": "TAKE", "HOLD": "MANTER"}
SIDE_TONE = {"BUY": "pos", "SELL": "neg", "STOP": "neg", "TAKE": "pos", "HOLD": "muted"}


def safe_html(builder: Callable[..., str], **kwargs: Any) -> Optional[str]:
    """Roda um construtor de HTML. Se falhar, registra e devolve None.

    Quando devolve None, o envio usa o texto simples, então um erro de layout
    nunca impede a entrega do relatório.
    """
    try:
        return builder(**kwargs)
    except Exception:
        logger.exception("Falha ao montar o HTML do e-mail; enviando só texto.")
        return None


def _pl_tone(value: float) -> str:
    if value > 0:
        return "pos"
    if value < 0:
        return "neg"
    return "neutral"


def _side_cell(side: str) -> Cell:
    return Cell(SIDE_LABEL.get(side, side), SIDE_TONE.get(side, "neutral"), bold=True)


# ---------------------------------------------------------------- sinais (segunda)

def signal_report_html(
    signal_date: date,
    top_tickers: List[str],
    scores: pd.Series,
    signals: List[Dict[str, Any]],
    orders: List[Dict[str, Any]],
    current_positions: List[Dict[str, Any]],
    equity: float,
    cash: float,
    pos_value: float,
    perf_full: Optional[Dict] = None,
    perf_year: Optional[Dict] = None,
) -> str:
    """Mesmos argumentos de generate_signal_report, para o e-mail de sinais."""
    exec_date = orders[0]["exec_date"] if orders else next_b3_trading_day(signal_date)
    sig_map = {s["ticker"]: s for s in signals}
    prices = pd.Series({t: s["ref_price"] for t, s in sig_map.items()}, dtype=float)
    budget = estimate_order_cash(orders, prices, cash)

    body = [
        kpi_row([
            ("Patrimônio", format_currency(equity), "neutral"),
            ("Posições", format_currency(pos_value), "neutral"),
            ("Caixa atual", format_currency(cash), "neutral"),
            ("Caixa após ordens", format_currency(budget["after"]),
             "pos" if budget["after"] >= 0 else "neg"),
        ]),
    ]

    adjusted = [s for s in signals if s.get("ideal_target_qty", s["target_qty"]) > s["target_qty"]]
    if adjusted:
        body.append(spacer(10))
        body.append(callout(
            ["Alvos reduzidos pelo caixa (teórico → planejado):"]
            + [f"{s['ticker']}: {s['ideal_target_qty']} → {s['target_qty']} ações" for s in adjusted],
            "warn",
        ))

    # Desempenho do modelo (referência do backtest)
    perf_rows: List[List[Any]] = []
    if perf_full:
        perf_rows += [
            ["Período completo (2022-01 → hoje): CAGR", f"{perf_full.get('cagr', 0) * 100:.1f}%"],
            ["Período completo: Sharpe", f"{perf_full.get('sharpe', 0):.2f}"],
            ["Período completo: Máx. drawdown", f"{perf_full.get('max_dd', 0) * 100:.1f}%"],
            ["Período completo: Retorno total", f"{perf_full.get('total_return', 0) * 100:.1f}%"],
        ]
    if perf_year:
        perf_rows += [
            ["Último ano: Retorno", f"{perf_year.get('total_return', 0) * 100:.1f}%"],
            ["Último ano: Sharpe", f"{perf_year.get('sharpe', 0):.2f}"],
            ["Último ano: Máx. drawdown", f"{perf_year.get('max_dd', 0) * 100:.1f}%"],
        ]
    if perf_rows:
        body.append(section("1. Performance do modelo (referência backtest)",
                            table(["Métrica", "Valor"], perf_rows, aligns=["left", "right"])))
    else:
        body.append(section("1. Performance do modelo (referência backtest)",
                            paragraph("Métricas de backtest não disponíveis nesta execução.", muted=True)))

    # Carteira-alvo
    target_rows = []
    for rank, ticker in enumerate(top_tickers, 1):
        sig = sig_map.get(ticker, {})
        ref = sig.get("ref_price", 0)
        qty = sig.get("target_qty", 0)
        pct = (qty * ref / equity * 100) if equity > 0 else 0
        target_rows.append([
            Cell(ticker, bold=True), f"{scores.get(ticker, 0):.4f}", str(rank),
            format_currency(ref), str(qty), f"{pct:.1f}%",
        ])
    body.append(section(
        "2. Carteira-alvo da semana (ajustada ao caixa)",
        table(["Ticker", "Score", "Rank", "Preço ref.", "Qtd", "% capital"], target_rows,
              aligns=["left", "right", "right", "right", "right", "right"]),
    ))

    # Ordens
    order_rows = []
    for o in orders:
        ref = sig_map.get(o["ticker"], {}).get("ref_price", 0)
        note = "com custos estimados" if o["side"] == "BUY" else "venda"
        order_rows.append([_side_cell(o["side"]), Cell(o["ticker"], bold=True), str(o["qty"]),
                           format_currency(ref), format_currency(o["qty"] * ref), note])
    for s in [s for s in signals if s["action"] == "HOLD"]:
        order_rows.append([_side_cell("HOLD"), Cell(s["ticker"], bold=True),
                           str(s.get("target_qty", 0)), "", "", "sem ordem"])
    order_block = [
        table(["Lado", "Ticker", "Qtd", "Ref.", "Valor aprox.", "Obs."], order_rows,
              aligns=["left", "left", "right", "right", "right", "left"])
        if order_rows else paragraph("Nenhuma ordem nesta semana.", muted=True),
        spacer(8),
        table(["Resumo de caixa", "Valor"], [
            ["Vendas líquidas estimadas", format_currency(budget["sells"])],
            ["Compras estimadas, com custos", format_currency(budget["buys"])],
            ["Caixa projetado após as ordens", format_currency(budget["after"])],
        ], aligns=["left", "right"]),
        paragraph(f"Margem de caixa usada no plano: {ORDER_CASH_BUFFER_PCT:.0%}. "
                  "Preços podem variar até a execução.", muted=True),
    ]
    body.append(section("3. Ordens do plano simulado", "".join(order_block)))

    # Risco por posição
    risk_rows = []
    for ticker in top_tickers:
        sig = sig_map.get(ticker, {})
        ref = sig.get("ref_price", 0)
        stop = sig.get("stop_price", 0)
        take = sig.get("take_price", 0)
        qty = sig.get("target_qty", 0)
        risk = qty * (ref - stop) if ref > 0 else 0
        risk_rows.append([Cell(ticker, bold=True), format_currency(ref), format_currency(stop),
                          format_currency(take), Cell(format_currency(risk), "neg")])
    body.append(section("4. Gestão de risco por posição", table(
        ["Ticker", "Ref.", f"Stop ({abs(STOP_PCT) * 100:.0f}%)", f"Take (1:{TAKE_RR})", "Risco"],
        risk_rows, aligns=["left", "right", "right", "right", "right"])))

    # Score negativo
    negative = [s for s in signals if s["action"] == "OUT" and scores.get(s["ticker"], 0) < 0]
    if negative:
        neg_rows = [[Cell(s["ticker"], "neg", bold=True), f"{scores.get(s['ticker'], 0):.4f}"]
                    for s in sorted(negative, key=lambda x: scores.get(x["ticker"], 0))[:10]]
        neg_block = table(["Ticker", "Score"], neg_rows, aligns=["left", "right"])
    else:
        neg_block = paragraph("Nenhuma ação com score negativo relevante.", muted=True)
    body.append(section("5. Ações com sinal negativo / evitar", neg_block))

    body.append(section("6. Observações", bullets([
        f"Stop loss: {abs(STOP_PCT) * 100:.0f}% abaixo do preço de entrada.",
        f"Take profit: relação risco/retorno 1:{TAKE_RR}.",
        "Data prevista: próximo pregão B3. Preços e saldos executados podem divergir do plano.",
        "Preço de referência = fechamento da data do sinal.",
    ])))

    return page(
        title=f"Relatório semanal de sinais: {signal_date:%d/%m/%Y}",
        product=PRODUCT,
        subtitle=f"Execução prevista: {exec_date:%d/%m/%Y}",
        warning=SIMULATION_LABEL,
        body="".join(body),
    )


# ---------------------------------------------------------------- notas (terça)

def trade_notes_html(
    exec_date: date,
    executed_orders: List[Dict[str, Any]],
    cash_after: float,
    pos_value_after: float,
    *,
    cancelled_orders: Optional[List[Dict[str, Any]]] = None,
    status: str = "success",
) -> str:
    cancelled_orders = cancelled_orders or []
    partial = [o for o in executed_orders if o["qty"] < o.get("requested_qty", o["qty"])]
    labels = {"success": ("COMPLETA", "pos"), "partial": ("PARCIAL", "warn"),
              "not_executed": ("NÃO EXECUTADA", "neg")}
    status_label, status_tone = labels.get(status, (status.upper(), "neutral"))

    total_buy = total_sell = 0.0
    rows = []
    for o in executed_orders:
        side = o.get("side", "?")
        price = o.get("price", 0) or 0
        volume = o.get("qty", 0) * price
        if side == "BUY":
            total_buy += volume
        elif side in ("SELL", "STOP", "TAKE"):
            total_sell += volume
        rows.append([_side_cell(side), Cell(o.get("ticker", "?"), bold=True), str(o.get("qty", 0)),
                     format_currency(price), format_currency(volume),
                     format_currency(o.get("cost", 0) or 0)])

    body = [
        f"<div style=\"padding-bottom:10px;\">{badge(f'Execução: {status_label}', status_tone)}</div>",
        kpi_row([
            ("Patrimônio", format_currency(cash_after + pos_value_after), "neutral"),
            ("Caixa após", format_currency(cash_after), "neutral"),
            ("Posições após", format_currency(pos_value_after), "neutral"),
        ]),
        section("Ordens executadas", table(
            ["Lado", "Ticker", "Qtd", "Preço", "Volume", "Custo"], rows,
            aligns=["left", "left", "right", "right", "right", "right"]) if rows
            else paragraph("Nenhuma ordem executada.", muted=True)),
    ]
    if partial or cancelled_orders:
        lines = ["Ordens parciais ou canceladas:"]
        lines += [f"{o['ticker']} {o['side']}: {o['qty']}/{o['requested_qty']} ações "
                  f"({o.get('partial_reason', 'Quantidade ajustada na execução')})" for o in partial]
        lines += [f"{o['ticker']} {o['side']}: 0/{o['qty']} ações "
                  f"({o.get('reason', 'Não executada')})" for o in cancelled_orders]
        body.append(spacer(10))
        body.append(callout(lines, "warn"))

    body.append(section("Totais", table(["Item", "Valor"], [
        [Cell("Total de compras", "neg" if total_buy else None), Cell(format_currency(total_buy), "neg" if total_buy else None)],
        [Cell("Total de vendas", "pos" if total_sell else None), Cell(format_currency(total_sell), "pos" if total_sell else None)],
        ["Caixa após", format_currency(cash_after)],
        ["Posições após", format_currency(pos_value_after)],
    ], aligns=["left", "right"])))

    return page(
        title=f"Notas de negociação: {exec_date:%d/%m/%Y}",
        product=PRODUCT,
        subtitle=f"Execução: {exec_date:%d/%m/%Y}",
        warning=SIMULATION_LABEL,
        body="".join(body),
    )


# ---------------------------------------------------------------- reconciliação (quarta)

def reconcile_html(
    reconcile_date: date,
    positions: Dict[str, Dict],
    prices_close: Dict[str, float],
    equity: float,
    cash: float,
    pos_value: float,
    n_filled: int,
) -> str:
    rows = []
    total_pl = 0.0
    for ticker, pos in sorted(positions.items()):
        qty = pos["qty"]
        avg = pos["avg_price"]
        current = prices_close.get(ticker, avg)
        pl = qty * (current - avg)
        pl_pct = (current / avg - 1) * 100 if avg > 0 else 0
        total_pl += pl
        tone = _pl_tone(pl)
        rows.append([Cell(ticker, bold=True), str(qty), format_currency(avg),
                     format_currency(current), Cell(format_currency(pl), tone),
                     Cell(f"{pl_pct:+.1f}%".replace(".", ","), tone)])

    body = [
        kpi_row([
            ("Patrimônio", format_currency(equity), "neutral"),
            ("Caixa", format_currency(cash), "neutral"),
            ("Posições", format_currency(pos_value), "neutral"),
            ("P&L total", format_currency(total_pl), _pl_tone(total_pl)),
        ]),
        paragraph(f"Ordens executadas na terça: {n_filled}. Posições ativas: {len(positions)}.", muted=True),
        section("Posições", table(
            ["Ticker", "Qtd", "P. médio", "P. atual", "P&L", "P&L %"], rows,
            aligns=["left", "right", "right", "right", "right", "right"])
            if rows else paragraph("Nenhuma posição ativa.", muted=True)),
    ]
    return page(
        title=f"Reconciliação de carteira: {reconcile_date:%d/%m/%Y}",
        product=PRODUCT,
        subtitle=f"Data: {reconcile_date:%d/%m/%Y}",
        warning=SIMULATION_LABEL,
        body="".join(body),
    )


# ---------------------------------------------------------------- relatório semanal (segunda)

def weekly_report_html(dados: dict) -> str:
    """Mesmos números de build_weekly_report, em tabelas e indicadores."""
    semana = dados["semana"]
    ops = dados["custos_ops"]
    canc = dados["cancelamento"]
    erros: pd.DataFrame = dados["erros"]
    patrimonio = dados["patrimonio"]

    body = [kpi_row([
        ("Patrimônio", _brl(patrimonio), "neutral"),
        ("Retorno na semana", _pct(semana.get("ret_patrimonio")) if not semana.get("erro") else "—",
         _pl_tone(semana.get("ret_patrimonio") or 0) if not semana.get("erro") else "neutral"),
        ("Taxa de cancelamento", _pct(canc.get("taxa"), signed=False), "neutral"),
    ])]

    if semana.get("erro"):
        body.append(spacer(10))
        body.append(callout([f"Comparação com BOVA11 e CDI indisponível: {semana['erro']}"], "warn"))
    else:
        body.append(section(
            f"Patrimônio x benchmarks ({pd.Timestamp(semana['inicio']):%d/%m} a {pd.Timestamp(semana['fim']):%d/%m})",
            table(["Ativo", "Retorno", "Diferença vs. patrimônio", "Pior drawdown"], [
                [Cell("Patrimônio", bold=True), Cell(_pct(semana["ret_patrimonio"]),
                 _pl_tone(semana["ret_patrimonio"] or 0)), "—", _pct(semana["mdd_patrimonio"], signed=False)],
                ["BOVA11", _pct(semana["ret_bova11"]), _pp(semana["vs_bova11"]),
                 _pct(semana["mdd_bova11"], signed=False)],
                ["CDI (aprox.)", _pct(semana["ret_cdi"]), _pp(semana["vs_cdi"]), "—"],
            ], aligns=["left", "right", "right", "right"]),
        ))

    body.append(section("Operações da semana", table(["Indicador", "Valor"], [
        ["Ordens executadas", str(ops["ordens_executadas"])],
        ["Volume negociado", _brl(ops["volume_negociado"])],
        ["Turnover", _pct(ops["turnover"], signed=False)],
        ["Custos", f"{_brl(ops['custos'])} ({_pct(ops['custos_pct_patrimonio'], signed=False)} do patrimônio)"],
        ["Ordens canceladas", f"{canc['canceladas']} de {canc['executadas'] + canc['canceladas']} com desfecho"],
    ], aligns=["left", "right"])))

    if erros.empty:
        jobs_block = callout(["Nenhum job com erro na semana."], "pos")
    else:
        lines = []
        for _, row in erros.iterrows():
            quando = pd.Timestamp(row["started_at"]).strftime("%d/%m %H:%M")
            lines.append(f"Erro: {row['job']} em {quando}")
        jobs_block = callout(lines, "neg")
    body.append(section("Saúde dos jobs", jobs_block))

    body.append(section("Qualidade do sinal (IC de Spearman, score vs. retorno realizado)", bullets([
        f"Sinais desta semana: {_ic_line(dados['ic_semana'])}",
        f"Histórico recente: IC {_ic_line(dados['ic_historico'])}",
    ])))
    body.append(paragraph("CDI é aproximação fixa de 14,5% a.a., não a série oficial do BCB.", muted=True))

    return page(
        title=f"Relatório semanal até {dados['data_ref']:%d/%m/%Y}",
        product=PRODUCT,
        subtitle="Operação simulada, sem capital real",
        body="".join(body),
    )
