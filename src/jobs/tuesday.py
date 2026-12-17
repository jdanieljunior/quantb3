"""
QuantB3 — Negociação de Ordens
Executa as ordens do lote de sinais do pregão B3 anterior com preço triangular simulado.
Gera notas de negociação e notifica.
"""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo
from config.settings import YFINANCE_TICKER_BLACKLIST
from src.data.collector import split_stale_tickers, update_prices
from src.db.repositories import (
    cancel_order,
    fill_order,
    finish_run,
    begin_order_negotiation,
    oldest_pending_execution_date,
    get_prices,
    log_notification,
    start_run,
    upsert_equity,
)
from src.execution.simulator import execute_pending_orders
from src.notify.email_sender import send_trade_notes
from src.notify.telegram_sender import send_report
from src.notify.email_reports import safe_html, trade_notes_html
from src.reporting.signal_report import generate_trade_notes
from src.jobs.trading_calendar import is_b3_trading_day, previous_b3_trading_day

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

BRAZIL_TZ = ZoneInfo("America/Sao_Paulo")



def split_blacklisted_orders(orders):
    """Separa (ordens executáveis, ordens de ticker na blacklist de preços)."""
    kept = [o for o in orders if o["ticker"] not in YFINANCE_TICKER_BLACKLIST]
    blocked = [o for o in orders if o["ticker"] in YFINANCE_TICKER_BLACKLIST]
    return kept, blocked


def _brazil_today() -> date:
    """Data operacional no horário de Brasília, independente do runner UTC."""
    return datetime.now(BRAZIL_TZ).date()


def run_tuesday_job(
    exec_date: date | None = None,
    seed: int = 42,
    strict_date: bool = False,
    *,
    recover_pending: bool = False,
) -> dict:
    """
    Executa as ordens somente no pregão seguinte ao lote de sinais.

    Args:
        exec_date: Data operacional (default: hoje)
        seed: Semente aleatória para preço triangular
        strict_date: Rejeita uma data sem pregão, para execuções manuais.

    Returns:
        Dict com resultado do job
    """
    if exec_date is None:
        exec_date = _brazil_today()
    if recover_pending:
        exec_date = oldest_pending_execution_date(exec_date)

    run_id = start_run("order_negotiation")
    log_lines = []

    try:
        logger.info(f"=== NEGOCIAÇÃO DE ORDENS: {exec_date} ===")
        log_lines.append(f"Data operacional: {exec_date}")

        if not is_b3_trading_day(exec_date):
            message = f"{exec_date} não é pregão B3; não há negociação a executar."
            logger.info(message)
            log_lines.append(f"SKIPPED: {message}")
            if strict_date:
                raise ValueError(message)
            finish_run(run_id, "skipped", "\n".join(log_lines))
            return {"status": "skipped", "reason": "market_closed", "exec_date": exec_date}

        # 1. Só negocia o lote criado no pregão imediatamente anterior.
        # Esta verificação vem antes da coleta externa: em dias sem lote
        # dependente (como a segunda-feira local), o job termina corretamente
        # como ignorado e não depende do Yahoo Finance.
        logger.info("1. Carregando ordens pendentes do pregão anterior...")
        signal_date = previous_b3_trading_day(exec_date)
        pending = begin_order_negotiation(signal_date)
        # Ordens de ticker na blacklist (ex.: RAIZ4.SA) são canceladas, sem execução.
        pending, blacklisted_orders = split_blacklisted_orders(pending)
        for order in blacklisted_orders:
            cancel_order(order["id"], "ticker na blacklist de preços")
            logger.warning("Ordem %s (%s) cancelada: ticker na blacklist", order["id"], order["ticker"])
        if blacklisted_orders:
            log_lines.append(
                "Canceladas (blacklist): " + ", ".join(o["ticker"] for o in blacklisted_orders)
            )

        if not pending:
            message = f"Sem ordens pendentes do lote {signal_date}; nenhuma negociação é necessária."
            logger.info(message)
            log_lines.append(f"SKIPPED: {message}")
            finish_run(run_id, "skipped", "\n".join(log_lines))
            return {"status": "skipped", "reason": "no_pending_dependency", "n_executed": 0}

        logger.info(f"   {len(pending)} ordens pendentes")
        log_lines.append(f"Ordens pendentes: {len(pending)}")

        # 2. Atualizar preços até a data operacional B3. Não use a data UTC do
        # runner, pois após 21:00 UTC ela já pertence ao dia seguinte no Linux.
        logger.info("2. Atualizando preços...")
        n_rows = update_prices(as_of_date=exec_date)
        log_lines.append(f"Preços atualizados: {n_rows} registros")

        # Reconstruir estado a partir do razão, nunca do último snapshot.
        from src.db.repositories import get_orders
        from src.execution.ledger import rebuild_portfolio_from_orders
        cash, positions, _ = rebuild_portfolio_from_orders(
            get_orders(end_date=exec_date, status="FILLED")
        )

        # Congela a execução só se uma ordem pendente, uma posição ou um
        # benchmark estiver sem fechamento do dia: não negociar com preço
        # defasado. Ativos sem ordem nem posição não impedem a execução.
        protected = [o["ticker"] for o in pending] + list(positions)
        blocking, dropped = split_stale_tickers(exec_date, protected)
        if blocking:
            raise ValueError(
                f"Execução de {exec_date} congelada: sem fechamento de "
                f"{exec_date} para ordem, posição ou benchmark: {', '.join(blocking)}"
            )
        if dropped:
            message = f"Sem fechamento de {exec_date} e sem ordem ou posição: {', '.join(dropped)}"
            logger.warning(message)
            log_lines.append(message)

        # 3. Carregar OHLCV do dia de execução
        logger.info("3. Carregando OHLCV do dia...")
        prices_df = get_prices(
            start_date=exec_date,
            end_date=exec_date,
        )

        if prices_df.empty:
            raise ValueError(f"Sem dados OHLCV para {exec_date}")

        # 5. Executar ordens
        logger.info("4. Executando ordens...")
        new_cash, new_positions, executed, notes, cancelled = execute_pending_orders(
            pending_orders=pending,
            prices_day=prices_df,
            exec_date=exec_date,
            cash=cash,
            positions=positions,
            seed=seed,
        )

        # 6. Atualizar ordens no banco
        for order_filled in executed:
            order_id = order_filled.get("id")
            if order_id:
                fill_order(
                    order_id,
                    order_filled["price"],
                    order_filled["cost"],
                    exec_date,
                    order_filled["qty"],
                )

        for order_cancelled in cancelled:
            order_id = order_cancelled.get("id")
            if order_id:
                cancel_order(order_id, order_cancelled["reason"])

        # 7. Calcular novo valor das posições
        prices_close = prices_df.set_index("ticker")["c"]
        new_pos_value = sum(
            pos["qty"] * float(prices_close.get(ticker, pos["avg_price"]))
            for ticker, pos in new_positions.items()
        )
        new_equity = new_cash + new_pos_value

        # 8. Registrar equity provisório (será confirmado na quarta)
        upsert_equity(
            date_val=exec_date,
            equity=new_equity,
            cash=new_cash,
            pos_value=new_pos_value,
            n_positions=len(new_positions),
        )

        n_partial = sum(o["qty"] < o.get("requested_qty", o["qty"]) for o in executed)
        n_full = len(executed) - n_partial
        status = "not_executed" if not executed else (
            "partial" if cancelled or n_partial else "success"
        )
        execution_summary = (
            f"Execução {status}: {len(pending)} ordens previstas | "
            f"{n_full} completas | {n_partial} parciais | {len(cancelled)} canceladas"
        )
        logger.info(execution_summary)
        log_lines.append(execution_summary)
        for order in executed:
            if order["qty"] < order.get("requested_qty", order["qty"]):
                log_lines.append(
                    f"{order['ticker']} {order['side']}: {order['qty']}/{order['requested_qty']} "
                    f"ações ({order['partial_reason']})"
                )
        for order in cancelled:
            log_lines.append(f"{order['ticker']} {order['side']}: {order['reason']}")
        log_lines.append(f"Equity após execução: R$ {new_equity:.2f}")

        # 9. Gerar notas de negociação
        logger.info("5. Gerando notas de negociação...")
        trade_notes = generate_trade_notes(
            exec_date=exec_date,
            executed_orders=executed,
            cash_after=new_cash,
            pos_value_after=new_pos_value,
            cancelled_orders=cancelled,
            status=status,
        )

        # 10. Enviar notificações
        logger.info("6. Enviando notificações...")
        date_str = exec_date.strftime("%d/%m/%Y")

        tg_ok = send_report(trade_notes, "trade_notes", date_str)
        log_notification("telegram", "trade_notes", trade_notes[:500],
                         "sent" if tg_ok else "failed")

        email_ok = send_trade_notes(
            trade_notes, date_str,
            body_html=safe_html(
                trade_notes_html,
                exec_date=exec_date,
                executed_orders=executed,
                cash_after=new_cash,
                pos_value_after=new_pos_value,
                cancelled_orders=cancelled,
                status=status,
            ),
        )
        log_notification("email", "trade_notes", trade_notes[:500],
                         "sent" if email_ok else "failed")

        log_lines.append(f"Telegram: {'OK' if tg_ok else 'FALHOU'}")
        log_lines.append(f"E-mail: {'OK' if email_ok else 'FALHOU'}")

        logger.info("=== NEGOCIAÇÃO DE ORDENS CONCLUÍDA ===")
        finish_run(run_id, status, "\n".join(log_lines))

        return {
            "status": status,
            "exec_date": exec_date,
            "n_planned": len(pending),
            "n_executed": len(executed),
            "n_full": n_full,
            "n_partial": n_partial,
            "n_cancelled": len(cancelled),
            "new_equity": new_equity,
            "notes": trade_notes,
        }

    except Exception as e:
        logger.error(f"Erro na negociação de ordens: {e}", exc_info=True)
        log_lines.append(f"ERRO: {e}")
        finish_run(run_id, "error", "\n".join(log_lines))
        raise
if __name__ == "__main__":
    result = run_tuesday_job()
    print(result.get("notes", "Sem notas"))
