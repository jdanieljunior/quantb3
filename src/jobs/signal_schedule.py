"""Datas operacionais para a geração e recuperação semanal de sinais."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.jobs.trading_calendar import next_b3_trading_day

BRAZIL_TZ = ZoneInfo("America/Sao_Paulo")
SIGNAL_TIME = time(18, 30)
RECOVERY_CUTOFF = time(9, 30)


def expected_signal_date(now: datetime) -> date:
    """Retorna o pregão do lote mais recente cujo horário já chegou."""
    local = now.astimezone(BRAZIL_TZ)
    monday = local.date() - timedelta(days=local.weekday())
    first_session = next_b3_trading_day(monday - timedelta(days=1))
    if local >= datetime.combine(first_session, SIGNAL_TIME, BRAZIL_TZ):
        return first_session
    return next_b3_trading_day(monday - timedelta(days=8))


def signal_deadline(signal_date: date) -> datetime:
    """Encerra a recuperação automática antes da negociação do lote."""
    return datetime.combine(
        next_b3_trading_day(signal_date), RECOVERY_CUTOFF, BRAZIL_TZ
    )


def scheduled_order_date(now: datetime) -> date:
    """Resolve o último horário de negociação agendado em dia útil."""
    return latest_weekday_slot(now, time(18, 45))


def latest_weekday_slot(now: datetime, scheduled_time: time) -> date:
    local = now.astimezone(BRAZIL_TZ)
    day = local.date()
    if local.time() < scheduled_time:
        day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day
