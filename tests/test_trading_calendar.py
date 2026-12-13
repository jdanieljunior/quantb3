"""Calendário de pregões da B3: vésperas de Natal e Ano Novo não são pregão."""

from datetime import date

import pytest

from src.jobs.trading_calendar import (
    is_b3_trading_day,
    next_b3_trading_day,
    previous_b3_trading_day,
)


@pytest.mark.parametrize("day", [date(2026, 12, 24), date(2026, 12, 31)])
def test_christmas_and_new_year_eves_are_not_trading_days(day):
    # Calendário oficial B3 2026: nos dias 24 e 31/12 não há sessão de negociação.
    assert not is_b3_trading_day(day)


def test_regular_days_around_year_end_remain_trading_days():
    assert is_b3_trading_day(date(2026, 12, 23))
    assert is_b3_trading_day(date(2026, 12, 30))


def test_next_trading_day_skips_christmas_eve_and_christmas():
    assert next_b3_trading_day(date(2026, 12, 23)) == date(2026, 12, 28)


def test_previous_trading_day_skips_new_year_eve_and_new_year():
    assert previous_b3_trading_day(date(2027, 1, 4)) == date(2026, 12, 30)


def test_new_year_eve_is_skipped_by_next_trading_day_from_previous_session():
    assert next_b3_trading_day(date(2026, 12, 30)) == date(2027, 1, 4)
