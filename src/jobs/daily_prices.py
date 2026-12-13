"""
QuantB3 — Preços e Marcação Diária a Mercado
Mantém preços, posições e patrimônio atualizados no fechamento B3.

Executado via GitHub Actions todo dia útil às 19h30 BRT.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import date, datetime

from src.data.collector import collect_prices
from src.db.repositories import finish_run, get_latest_price_date, get_prices, start_run
from src.jobs.daily_mark_to_market import mark_portfolio_to_market
from src.jobs.signal_schedule import BRAZIL_TZ, scheduled_prices_date
from src.jobs.trading_calendar import is_b3_trading_day

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def run_daily_prices_job(
    operational_date: date | None = None,
    *,
    started_at: datetime | None = None,
) -> dict:
    """Atualiza OHLCV e registra o snapshot diário pelo fechamento B3."""
    run_id = start_run("daily_prices")
    log_lines = []

    try:
        if operational_date is None:
            operational_date = scheduled_prices_date(started_at or datetime.now(BRAZIL_TZ))
        logger.info(f"=== PREÇOS E MARCAÇÃO DIÁRIA: {operational_date} ===")
        log_lines.append(f"Data operacional: {operational_date}")

        if not is_b3_trading_day(operational_date):
            log_lines.append("SKIPPED: Data operacional sem pregão B3.")
            finish_run(run_id, "skipped", "\n".join(log_lines))
            return {"status": "skipped", "reason": "market_closed", "operational_date": operational_date}

        latest = get_latest_price_date()
        log_lines.append(f"Última data no banco: {latest}")
        logger.info(f"Última data no banco: {latest}")

        report = collect_prices(as_of_date=operational_date)
        n_rows = report.rows
        log_lines.append(f"Registros atualizados: {n_rows}")
        logger.info(f"Registros atualizados: {n_rows}")
        if report.missing_close:
            log_lines.append(f"Sem fechamento na coleta: {', '.join(report.missing_close)}")
        if report.quarantined:
            log_lines.append(f"Quarentena (quebra de série): {', '.join(report.quarantined)}")
            log_lines.extend(report.quarantine_details)
            logger.error("Quarentena de preços: %s", report.quarantined)

        latest_after_update = get_latest_price_date()
        current_prices = get_prices(start_date=operational_date, end_date=operational_date)
        if current_prices.empty:
            message = (
                "Sem fechamento novo para marcação a mercado em "
                f"{operational_date}; último disponível: {latest_after_update}."
            )
            logger.info(message)
            log_lines.append(f"SKIPPED: {message}")
            finish_run(run_id, "skipped", "\n".join(log_lines))
            return {
                "status": "skipped",
                "reason": "no_current_close",
                "n_rows": n_rows,
                "latest_price_date": latest_after_update,
            }

        snapshot = mark_portfolio_to_market(operational_date)
        log_lines.append(
            "Snapshot: "
            f"equity=R$ {snapshot['equity']:.2f}; "
            f"caixa=R$ {snapshot['cash']:.2f}; "
            f"posições={snapshot['n_positions']}"
        )
        logger.info("Snapshot diário concluído: %s", snapshot)

        finish_run(run_id, "success", "\n".join(log_lines))
        return {"status": "success", "n_rows": n_rows, **snapshot}

    except Exception as e:
        logger.error(f"Erro no job de preços: {e}", exc_info=True)
        log_lines.append(f"ERRO: {e}")
        finish_run(run_id, "error", "\n".join(log_lines))
        raise


if __name__ == "__main__":
    manual = os.environ.get("MANUAL_RUN", "").lower() == "true"
    date_input = os.environ.get("OPERATIONAL_DATE", "")
    operational_date = date.fromisoformat(date_input) if date_input else None
    if manual and operational_date is None:
        operational_date = datetime.now(BRAZIL_TZ).date()
    result = run_daily_prices_job(operational_date=operational_date)
    print(f"Resultado: {result}")
