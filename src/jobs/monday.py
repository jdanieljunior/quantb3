"""
QuantB3 — Geração de Sinais
Gera sinais semanais no primeiro pregão B3 da semana, relatório e notificações.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import date, datetime
from math import isfinite

import pandas as pd

from config.settings import ENABLE_MARKET_EVENT_FEATURES, N_POSITIONS, PORTFOLIO_WEIGHTING
from src.data.collector import IBRX_TICKERS, exclude_blacklisted, split_stale_tickers, update_prices
from src.db.repositories import (
    finish_run,
    get_prices,
    get_confirmed_market_events,
    get_signal_batch,
    get_signal_deliveries,
    claim_signal_delivery,
    finish_signal_delivery,
    has_later_executed_orders,
    has_earlier_pending_orders,
    get_pending_signal_reports,
    oldest_missing_signal_date,
    record_signal_attempt,
    log_notification,
    record_decision_audit,
    save_weekly_plan,
    start_run,
)
from src.audit.decision_log import build_decision_record
from src.model.ranking import prepare_weekly_orders
from src.model.train_predict import QuantB3Model
from src.notify.email_sender import configured_email_recipients, send_email
from src.notify.telegram_sender import send_message, send_report
from src.notify.signal_incidents import report_signal_incident, resolve_signal_incident
from src.notify.email_reports import safe_html, signal_report_html
from src.reporting.signal_report import generate_signal_report
from src.jobs.trading_calendar import (
    is_b3_trading_day,
    is_first_b3_trading_day_of_week,
    next_b3_trading_day,
)
from src.jobs.signal_schedule import (
    BRAZIL_TZ, SIGNAL_TIME, expected_signal_date, latest_weekday_slot,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

def _record_signal_audit(
    signal_date: date,
    top_tickers: list[str],
    signals_list: list[dict],
    orders: list[dict],
    universe,
    log_lines: list[str],
) -> None:
    """Registra sinal, modelo, parâmetros e universo (sql/016_decision_audit.sql).

    Falha de auditoria não bloqueia o envio do sinal, mas fica registrada no log
    do job. Se a migração ainda não estiver aplicada, a mensagem aparece aqui.
    """
    try:
        record = build_decision_record(
            decision_type="signal_plan",
            signal_date=signal_date,
            universe=universe,
            payload={
                "top_tickers": list(top_tickers),
                "orders": [
                    {"ticker": o["ticker"], "side": o["side"], "qty": int(o["qty"])}
                    for o in orders
                ],
                "signals": [
                    {"ticker": s["ticker"], "rank": int(s["rank"]), "action": s["action"],
                     "target_qty": int(s["target_qty"]), "ideal_target_qty": int(s["ideal_target_qty"])}
                    for s in signals_list
                ],
            },
            code_version=os.getenv("GITHUB_SHA") or None,
        )
        inserted = record_decision_audit(record)
        log_lines.append("Auditoria: registrada" if inserted else "Auditoria: já registrada")
    except Exception as e:
        logger.error("Auditoria do sinal não gravada: %s", type(e).__name__)
        log_lines.append(f"Auditoria não gravada: {type(e).__name__}")


def _deliver_report(
    signal_date: date, report: str, log_lines: list[str], email_html: str | None = None,
) -> str:
    date_str = signal_date.strftime("%d/%m/%Y")
    recipients = configured_email_recipients()
    targets = [("telegram", "")] + [("email", email) for email in recipients]
    for channel, recipient in targets:
        if claim_signal_delivery(signal_date, channel, recipient):
            try:
                if channel == "telegram":
                    sent = send_report(report, "signal_report", date_str, raise_on_uncertain=True)
                else:
                    sent = send_email(
                        f"[QuantB3] Sinais {date_str}", report, email_html, to_email=recipient,
                        raise_on_uncertain=True,
                    )
            except Exception:
                # Um envio interrompido fica em "sending" para revisão.
                logger.error("Resultado desconhecido no envio por %s", channel)
                continue
            finish_signal_delivery(signal_date, channel, recipient, report, sent)

    statuses = get_signal_deliveries(signal_date)
    telegram = statuses.get(("telegram", ""), "pending")
    email = [statuses.get(("email", recipient), "pending") for recipient in recipients]
    email_summary = ", ".join(email) if email else "sem destinatários"
    log_lines.extend([f"Telegram: {telegram}", f"E-mail: {email_summary}"])
    return "success" if telegram == "sent" and email and all(s == "sent" for s in email) else "delivery_pending"


def _notify_dropped_tickers(signal_date: date, tickers: list[str]) -> None:
    """Avisa, sem bloquear o lote, que ativos foram deixados de fora por falta de cotação."""
    message = (
        f"⚠️ QuantB3 | Sinais de {signal_date:%d/%m/%Y}\n"
        f"Fora do lote por falta de fechamento: {', '.join(tickers)}.\n"
        "O lote seguiu sem eles. Verifique o universo em config/universo.json."
    )
    try:
        send_message(message, parse_mode="", raise_on_uncertain=False)
    except Exception:
        logger.error("Alerta de ativos fora do lote não entregue")


def run_monday_job(
    signal_date: date | None = None,
    seed: int = 42,
    strict_date: bool = False,
    *,
    started_at: datetime | None = None,
    notify_market_closed: bool = False,
) -> dict:
    """
    Executa a geração semanal no primeiro pregão B3 da semana.

    Args:
        signal_date: Data manual. O agendamento resolve o pregão esperado.
        seed: Semente aleatória
        strict_date: Rejeita uma data sem pregão, para execuções manuais.

    Returns:
        Dict com resultado do job
    """
    started_at = started_at or datetime.now(BRAZIL_TZ)
    scheduled = signal_date is None
    if scheduled:
        signal_date = oldest_missing_signal_date(expected_signal_date(started_at))
    if notify_market_closed and scheduled:
        slot_date = latest_weekday_slot(started_at, SIGNAL_TIME)
        if not is_b3_trading_day(slot_date) and signal_date < slot_date:
            signal_date = slot_date

    run_id = start_run("signal_generation")
    log_lines = [f"Data operacional: {signal_date}", f"Início: {started_at.isoformat()}"]

    def finish(status: str, **details) -> dict:
        if status in ("recovery_required", "delivery_pending", "waiting_for_prices", "waiting_for_dependency", "error"):
            reason = details.get("reason", status)
            report_signal_incident(signal_date, reason, "\n".join(log_lines[-3:]))
        elif status == "success":
            resolve_signal_incident(signal_date)
        finish_run(run_id, status, "\n".join(log_lines))
        return {"status": status, "signal_date": signal_date, **details}

    try:
        logger.info(f"=== GERAÇÃO DE SINAIS: {signal_date} ===")

        if not is_b3_trading_day(signal_date):
            next_session = next_b3_trading_day(signal_date)
            message = (
                f"{signal_date} não é pregão B3; a geração será retomada em "
                f"{next_session}."
            )
            logger.info(message)
            log_lines.append(f"SKIPPED: {message}")
            if strict_date:
                raise ValueError(message)
            finish_run(run_id, "skipped", "\n".join(log_lines))
            notice = (
                "ℹ️ QuantB3 | GeracaoSinais adiada\n"
                f"{signal_date.strftime('%d/%m/%Y')} não é pregão B3.\n"
                f"Próxima tentativa: {next_session.strftime('%d/%m/%Y')}."
            )
            tg_ok = send_message(notice)
            log_notification(
                "telegram", "market_closed", notice,
                "sent" if tg_ok else "failed",
            )
            return {"status": "skipped", "reason": "market_closed", "signal_date": signal_date}

        if not is_first_b3_trading_day_of_week(signal_date):
            message = "Hoje não é o primeiro pregão B3 da semana; não há novo lote de sinais."
            logger.info(message)
            log_lines.append(f"SKIPPED: {message}")
            finish_run(run_id, "skipped", "\n".join(log_lines))
            return {"status": "skipped", "reason": "not_first_trading_day", "signal_date": signal_date}

        for old_batch in get_pending_signal_reports(signal_date):
            old_log = []
            old_status = _deliver_report(old_batch["signal_date"], old_batch["report"], old_log)
            if old_status == "success":
                resolve_signal_incident(old_batch["signal_date"])
            else:
                report_signal_incident(old_batch["signal_date"], old_status, "\n".join(old_log))

        batch = get_signal_batch(signal_date)
        if batch["report"] is not None:
            log_lines.append("Lote existente. Verificando entregas pendentes.")
            return finish(_deliver_report(signal_date, batch["report"], log_lines))
        if batch["has_signals"]:
            log_lines.append("Lote anterior à migração já existe.")
            return finish("skipped", reason="legacy_batch")
        record_signal_attempt(signal_date)
        if has_earlier_pending_orders(signal_date):
            log_lines.append("O lote aguarda a execução das ordens de um ciclo anterior.")
            return finish("waiting_for_dependency", reason="previous_orders_pending")
        if batch["negotiation_started_at"] or has_later_executed_orders(signal_date):
            log_lines.append("O lote possui negociação iniciada ou operações posteriores. Revisão necessária.")
            return finish("recovery_required", reason="later_execution")

        # 1. Atualizar preços
        logger.info("1. Atualizando preços...")
        # A carga inicial progressiva (4 tickers novos por execução) deixava
        # tickers recém-listados sem histórico; o congelamento abaixo então
        # bloqueava o lote. Segunda carrega todos os pendentes de uma vez.
        n_rows = update_prices(
            as_of_date=signal_date,
            max_new_tickers=len(IBRX_TICKERS),
        )
        log_lines.append(f"Preços atualizados: {n_rows} registros")

        # Carteira atual derivada do razão (não de snapshots potencialmente defasados).
        from src.db.repositories import get_orders
        from src.execution.ledger import rebuild_portfolio_from_orders
        cash, ledger_positions, _ = rebuild_portfolio_from_orders(
            get_orders(end_date=signal_date, status="FILLED")
        )

        # Congela o lote só se um ativo com posição ou um benchmark não tem
        # fechamento do pregão: sem ele não há preço para avaliar a carteira.
        # Um código sem cotação que nenhuma posição usa sai do lote com alerta.
        blocking, dropped = split_stale_tickers(signal_date, ledger_positions)
        if blocking:
            raise ValueError(
                f"Lote de {signal_date} congelado: sem fechamento de "
                f"{signal_date} para posição ou benchmark: {', '.join(blocking)}"
            )

        # 2. Carregar dados do banco
        logger.info("2. Carregando dados...")
        prices_df = get_prices(end_date=signal_date)
        # Tickers na blacklist (ex.: RAIZ4.SA) não entram no ranking.
        prices_df = exclude_blacklisted(prices_df)
        if dropped:
            prices_df = prices_df[~prices_df["ticker"].isin(dropped)]
            message = f"Fora do lote sem fechamento de {signal_date}: {', '.join(dropped)}"
            logger.warning(message)
            log_lines.append(message)
            _notify_dropped_tickers(signal_date, dropped)

        if prices_df.empty:
            log_lines.append(f"Sem preços disponíveis até {signal_date}. Nova tentativa necessária.")
            return finish("waiting_for_prices", reason="missing_closes")

        # Pivota para formato wide
        prices = prices_df.pivot(index="date", columns="ticker", values="c")
        highs = prices_df.pivot(index="date", columns="ticker", values="h")
        lows = prices_df.pivot(index="date", columns="ticker", values="l")
        volumes = prices_df.pivot(index="date", columns="ticker", values="v")

        prices.index = pd.to_datetime(prices.index)
        highs.index = pd.to_datetime(highs.index)
        lows.index = pd.to_datetime(lows.index)
        volumes.index = pd.to_datetime(volumes.index)

        # Benchmark BOVA11
        bova_df = prices_df[prices_df["ticker"] == "BOVA11.SA"]
        if not bova_df.empty:
            bova = bova_df.set_index("date")["c"]
            bova.index = pd.to_datetime(bova.index)
        else:
            # Fallback: usa média do universo
            bova = prices.mean(axis=1)

        # Remove benchmarks das ações
        benchmarks = ["BOVA11.SA", "SMAL11.SA", "^BVSP"]
        stock_cols = [c for c in prices.columns if c not in benchmarks]
        prices = prices[stock_cols]
        highs = highs[stock_cols] if all(c in highs.columns for c in stock_cols) else highs
        lows = lows[stock_cols] if all(c in lows.columns for c in stock_cols) else lows
        volumes = volumes[stock_cols] if all(c in volumes.columns for c in stock_cols) else volumes

        logger.info(f"   {prices.shape[0]} dias × {prices.shape[1]} tickers")
        log_lines.append(f"Dados: {prices.shape[0]} dias × {prices.shape[1]} tickers")

        # 3. Treinar modelo e gerar scores
        logger.info("3. Treinando modelo LGBM...")
        signal_ts = pd.Timestamp(signal_date)

        if signal_ts not in prices.index:
            last_price_date = prices.index.max().date()
            log_lines.append(f"Sem fechamento de {signal_date}; último disponível: {last_price_date}.")
            return finish("waiting_for_prices", reason="missing_closes")

        ref_prices = prices.loc[signal_ts]
        valid_closes = int(ref_prices.gt(0).sum())
        if valid_closes < N_POSITIONS:
            message = (
                f"Cobertura insuficiente em {signal_date}: {valid_closes} fechamentos "
                f"válidos para {N_POSITIONS} posições."
            )
            logger.warning(message)
            log_lines.append(message)
            return finish("waiting_for_prices", reason="missing_closes")

        market_events = None
        if ENABLE_MARKET_EVENT_FEATURES:
            market_events = get_confirmed_market_events(signal_date)
            logger.info("   IBRX Model Watch: %s eventos confirmados disponíveis", len(market_events))
            log_lines.append(f"Eventos Watch confirmados até o sinal: {len(market_events)}")

        model = QuantB3Model(
            prices,
            volumes,
            bova,
            market_events=market_events,
            use_market_events=ENABLE_MARKET_EVENT_FEATURES,
        )

        held_closes = ref_prices.reindex(list(ledger_positions))
        missing_held = held_closes.index[~(held_closes.gt(0) & held_closes.map(isfinite))]
        if len(missing_held):
            message = f"Sem fechamento válido para posições em {signal_date}: {', '.join(missing_held)}."
            logger.warning(message)
            log_lines.append(message)
            return finish("waiting_for_prices", reason="missing_closes")
        current_positions = [
            {
                "ticker": ticker,
                "qty": position["qty"],
                "avg_price": position["avg_price"],
                "stop_price": position.get("stop"),
                "take_price": position.get("take"),
            }
            for ticker, position in ledger_positions.items()
        ]
        prev_portfolio = [p["ticker"] for p in current_positions]

        # Score na data do sinal
        scores, top_tickers = model.score_on_date(signal_ts, prev_portfolio)

        if len(top_tickers) < N_POSITIONS or not ref_prices.reindex(top_tickers).gt(0).all():
            raise ValueError(f"Ranking incompleto ou sem fechamentos válidos para {signal_date}")

        logger.info(f"   Top {N_POSITIONS}: {top_tickers}")
        log_lines.append(f"Top {N_POSITIONS}: {', '.join(top_tickers)}")

        # 5. Equity para a alocação: caixa reconstruído + posições a mercado.
        pos_value = sum(
            position["qty"] * float(held_closes[ticker])
            for ticker, position in ledger_positions.items()
        )
        equity = cash + pos_value

        # 6. Gerar ordens e sinais
        exec_date = next_b3_trading_day(signal_date)
        # Volatilidade de 21 pregões (mesma definição de vol_21 do modelo), só se usada.
        volatility = None
        if PORTFOLIO_WEIGHTING == "inv_vol":
            volatility = prices.loc[:signal_ts].pct_change().rolling(21).std().loc[signal_ts]
        orders, signals_list = prepare_weekly_orders(
            top_tickers=top_tickers,
            scores=scores,
            current_positions=current_positions,
            prices=ref_prices,
            equity=equity,
            signal_date=signal_date,
            exec_date=exec_date,
            n_positions=N_POSITIONS,
            cash=cash,
            weighting=PORTFOLIO_WEIGHTING,
            volatility=volatility,
        )

        logger.info("4. Gerando relatório...")
        report = generate_signal_report(
            signal_date=signal_date,
            top_tickers=top_tickers,
            scores=scores,
            signals=signals_list,
            orders=orders,
            current_positions=current_positions,
            equity=equity,
            cash=cash,
            pos_value=pos_value,
        )

        logger.info("5. Persistindo sinais, ordens e relatório...")
        order_ids = save_weekly_plan(signal_date, signals_list, orders, report, None)
        if order_ids is None:
            batch = get_signal_batch(signal_date)
            if batch["report"] is not None:
                return finish(_deliver_report(signal_date, batch["report"], log_lines))
            log_lines.append("Gravação bloqueada. Revisão necessária.")
            return finish("recovery_required", reason="generation_blocked")

        log_lines.append(f"Sinais: {len(signals_list)} | Ordens: {len(order_ids)}")
        _record_signal_audit(
            signal_date, top_tickers, signals_list, orders,
            universe=ref_prices[ref_prices.gt(0)].dropna().index, log_lines=log_lines,
        )
        logger.info("6. Enviando notificações...")
        email_html = safe_html(
            signal_report_html,
            signal_date=signal_date,
            top_tickers=top_tickers,
            scores=scores,
            signals=signals_list,
            orders=orders,
            current_positions=current_positions,
            equity=equity,
            cash=cash,
            pos_value=pos_value,
        )
        status = _deliver_report(signal_date, report, log_lines, email_html)
        return finish(status, top_tickers=top_tickers, n_orders=len(order_ids), report=report)

    except Exception as e:
        logger.error(f"Erro na geração de sinais: {e}", exc_info=True)
        log_lines.append(f"ERRO: {e}")
        log_lines[-1] = "Erro na geração. Consulte o log da execução para detalhes."
        return finish("error", reason=type(e).__name__)
if __name__ == "__main__":
    result = run_monday_job()
    print(result.get("report", "Sem relatório"))
