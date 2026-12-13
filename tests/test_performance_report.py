"""Métricas do comparativo de performance e do relatório semanal (somente leitura)."""

import math

import numpy as np
import pandas as pd
import pytest

from src.reporting.performance import (
    CDI_RATE_YEAR,
    cancel_rate,
    cdi_curve,
    compare_period,
    drawdown,
    max_drawdown,
    realized_ic,
    runs_errors,
    turnover_and_costs,
)


def test_drawdown_uses_running_peak():
    s = pd.Series([100.0, 120.0, 96.0, 130.0])
    dd = drawdown(s)
    assert dd.iloc[2] == pytest.approx(-0.2)
    assert dd.iloc[3] == pytest.approx(0.0)


def test_max_drawdown_handles_empty_series():
    assert max_drawdown(pd.Series(dtype=float)) == 0.0
    assert max_drawdown(pd.Series([1.0, 2.0, 1.0])) == pytest.approx(-0.5)


def test_cdi_curve_compounds_by_calendar_days():
    idx = pd.to_datetime(["2026-01-01", "2026-12-31"])
    curve = cdi_curve(idx)
    assert curve.iloc[0] == pytest.approx(1.0)
    expected = (1 + CDI_RATE_YEAR) ** (364 / 365)
    assert curve.iloc[1] == pytest.approx(expected)


def test_compare_period_rebases_and_reports_excess_return():
    idx = pd.to_datetime(["2026-01-02", "2026-01-09", "2026-01-16"])
    equity = pd.Series([2000.0, 2200.0, 2400.0], index=idx)
    bova = pd.Series([100.0, 100.0, 110.0], index=idx)
    res = compare_period(equity, bova)
    assert res["ret_patrimonio"] == pytest.approx(0.2)
    assert res["ret_bova11"] == pytest.approx(0.1)
    assert res["vs_bova11"] == pytest.approx(0.1)
    assert res["n_dias"] == 3
    assert res["curvas"]["patrimonio"].iloc[0] == pytest.approx(100.0)
    assert res["curvas"]["bova11"].iloc[-1] == pytest.approx(110.0)


def test_compare_period_forward_fills_benchmark_gaps():
    idx = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    equity = pd.Series([100.0, 101.0, 102.0], index=idx)
    bova = pd.Series([50.0, 55.0], index=pd.to_datetime(["2026-01-02", "2026-01-06"]))
    res = compare_period(equity, bova)
    assert res["n_dias"] == 3
    assert res["ret_bova11"] == pytest.approx(0.1)


def test_compare_period_drawdown_of_portfolio():
    idx = pd.bdate_range("2026-01-02", periods=4)
    equity = pd.Series([100.0, 80.0, 90.0, 100.0], index=idx)
    bova = pd.Series([100.0, 100.0, 100.0, 100.0], index=idx)
    res = compare_period(equity, bova)
    assert res["mdd_patrimonio"] == pytest.approx(-0.2)
    assert res["mdd_bova11"] == pytest.approx(0.0)


def test_turnover_and_costs_use_average_equity():
    filled = pd.DataFrame(
        {
            "side": ["BUY", "SELL"],
            "qty": [10, 10],
            "price": [10.0, 12.0],
            "cost": [1.0, 2.0],
        }
    )
    equity = pd.Series([100.0, 200.0])  # média 150
    res = turnover_and_costs(filled, equity)
    traded = 10 * 10.0 + 10 * 12.0  # 220
    assert res["volume_negociado"] == pytest.approx(traded)
    assert res["turnover"] == pytest.approx(traded / 2 / 150.0)
    assert res["custos"] == pytest.approx(3.0)
    assert res["custos_pct_patrimonio"] == pytest.approx(3.0 / 150.0)


def test_turnover_and_costs_empty_orders_return_zero():
    res = turnover_and_costs(pd.DataFrame(columns=["side", "qty", "price", "cost"]), pd.Series(dtype=float))
    assert res["turnover"] == 0.0
    assert res["custos"] == 0.0


def test_cancel_rate_counts_only_terminal_orders():
    orders = pd.DataFrame({"status": ["FILLED", "FILLED", "CANCELLED", "PENDING"]})
    res = cancel_rate(orders)
    assert res["canceladas"] == 1
    assert res["executadas"] == 2
    assert res["taxa"] == pytest.approx(1 / 3)


def test_cancel_rate_without_terminal_orders_is_nan():
    res = cancel_rate(pd.DataFrame({"status": ["PENDING"]}))
    assert math.isnan(res["taxa"])


def _closes(n_days=30, tickers=("A", "B", "C", "D")):
    idx = pd.bdate_range("2026-01-05", periods=n_days)
    rng = np.random.default_rng(1)
    base = 10 + rng.normal(0, 0.01, size=(n_days, len(tickers))).cumsum(axis=0)
    return pd.DataFrame(base, index=idx, columns=list(tickers))


def test_realized_ic_matches_spearman_on_matured_signal():
    closes = _closes()
    signal_date = closes.index[10].date()  # sinal no dia 10; base = fechamento do dia 9
    fwd = closes.iloc[9 + 10] / closes.iloc[9] - 1
    ranks = fwd.rank()
    signals = pd.DataFrame(
        {"signal_date": [signal_date] * 4, "ticker": list(closes.columns), "score": ranks.values}
    )
    res = realized_ic(signals, closes, horizon=10)
    assert res["ic_medio"] == pytest.approx(1.0)
    assert res["sinais_avaliados"] == 4
    assert res["sinais_pendentes"] == 0


def test_realized_ic_marks_unmatured_signals_as_pending():
    closes = _closes(n_days=12)
    signal_date = closes.index[9].date()
    signals = pd.DataFrame(
        {"signal_date": [signal_date] * 4, "ticker": list(closes.columns), "score": [1, 2, 3, 4]}
    )
    res = realized_ic(signals, closes, horizon=10)
    assert res["ic_medio"] is None
    assert res["sinais_pendentes"] == 4


def test_runs_errors_filters_window_and_error_status():
    runs = pd.DataFrame(
        {
            "job": ["monday", "daily_prices", "tuesday", "wednesday"],
            "started_at": pd.to_datetime(
                ["2026-12-08 22:00", "2026-12-10 22:30", "2026-12-11 21:45", "2026-11-01 22:00"]
            ),
            "status": ["success", "error", "error", "error"],
        }
    )
    res = runs_errors(runs, pd.Timestamp("2026-12-07"), pd.Timestamp("2026-12-13"))
    assert list(res["job"]) == ["daily_prices", "tuesday"]
    assert len(res) == 2


# --- relatório semanal -------------------------------------------------------

from src.reporting.weekly_report import build_weekly_report


def _dados_semana(**over):
    idx = pd.to_datetime(["2026-12-07", "2026-12-11"])
    comparacao = {
        "n_dias": 2,
        "inicio": pd.Timestamp("2026-12-07"),
        "fim": pd.Timestamp("2026-12-11"),
        "ret_patrimonio": 0.05,
        "ret_bova11": 0.02,
        "ret_cdi": 0.003,
        "vs_bova11": 0.03,
        "vs_cdi": 0.047,
        "mdd_patrimonio": -0.12,
        "mdd_bova11": -0.08,
        "curvas": pd.DataFrame({"patrimonio": [100.0, 105.0]}, index=idx),
        "erro": None,
    }
    base = {
        "data_ref": pd.Timestamp("2026-12-11").date(),
        "patrimonio": 2100.0,
        "patrimonio_data": pd.Timestamp("2026-12-11").date(),
        "semana": comparacao,
        "custos_ops": {"volume_negociado": 1000.0, "turnover": 0.25, "custos": 1.5,
                       "custos_pct_patrimonio": 0.0007, "ordens_executadas": 4},
        "cancelamento": {"executadas": 4, "canceladas": 1, "taxa": 0.2},
        "erros": pd.DataFrame(columns=["job", "started_at", "status"]),
        "ic_semana": {"ic_medio": None, "n_datas": 0, "sinais_avaliados": 0, "sinais_pendentes": 8},
        "ic_historico": {"ic_medio": 0.02, "n_datas": 12, "sinais_avaliados": 300, "sinais_pendentes": 8},
    }
    base.update(over)
    return base


def test_weekly_report_contains_core_numbers_in_portuguese():
    texto = build_weekly_report(_dados_semana())
    assert "11/12/2026" in texto
    assert "R$ 2.100,00" in texto
    assert "07/12/2026 a 11/12/2026" in texto
    assert "+5,00%" in texto  # patrimônio na semana
    assert "+2,00%" in texto  # BOVA11 na semana
    assert "+3,00 p.p." in texto  # vs BOVA11
    assert "20,0%" in texto  # taxa de cancelamento
    assert "Nenhum job com erro" in texto


def test_weekly_report_lists_failed_jobs():
    erros = pd.DataFrame(
        {
            "job": ["daily_prices"],
            "started_at": pd.to_datetime(["2026-12-10 22:30"]),
            "status": ["error"],
        }
    )
    texto = build_weekly_report(_dados_semana(erros=erros))
    assert "daily_prices" in texto
    assert "10/12 22:30" in texto


def test_weekly_report_marks_pending_ic_honestly():
    texto = build_weekly_report(_dados_semana())
    assert "aguardando 10 pregões" in texto
    assert "8 sinais" in texto
    assert "0,020" in texto  # IC histórico


def test_weekly_report_states_benchmark_failure():
    semana = _dados_semana()["semana"] | {"n_dias": 0, "erro": "Sem cotações do BOVA11 no período."}
    texto = build_weekly_report(_dados_semana(semana=semana))
    assert "Sem cotações do BOVA11" in texto


def test_window_from_keeps_last_point_before_start_as_base():
    from src.reporting.performance import window_from

    s = pd.Series([1.0, 2.0, 3.0, 4.0], index=pd.to_datetime(["2026-12-01", "2026-12-04", "2026-12-08", "2026-12-11"]))
    w = window_from(s, pd.Timestamp("2026-12-07"))
    assert list(w.values) == [2.0, 3.0, 4.0]
    assert w.index[0] == pd.Timestamp("2026-12-04")


# --- montagem dos dados do job (sem banco) ----------------------------------

from datetime import date as _date

from src.jobs.weekly_report import montar_dados_semana


def _entradas():
    dias = pd.bdate_range("2026-12-01", "2026-12-11")
    equity = pd.DataFrame(
        {"date": dias, "equity": np.linspace(2000, 2100, len(dias)), "cash": 100.0,
         "pos_value": 0.0, "n_positions": 0}
    )
    prices = []
    for d in dias:
        prices.append({"date": d, "ticker": "BOVA11.SA", "c": 100.0 + (d.day - 1)})
        for t, base in (("AAAA3.SA", 10.0), ("BBBB4.SA", 20.0), ("CCCC3.SA", 30.0), ("DDDD3.SA", 40.0)):
            prices.append({"date": d, "ticker": t, "c": base + d.day * 0.01 * (ord(t[0]) - 65 + 1)})
    orders = pd.DataFrame(
        {
            "exec_date": pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10"]),
            "side": ["BUY", "SELL", "BUY"],
            "qty": [10, 10, 5],
            "price": [10.0, 11.0, 12.0],
            "cost": [0.1, 0.1, 0.05],
            "status": ["FILLED", "FILLED", "CANCELLED"],
        }
    )
    signals = pd.DataFrame(
        {
            "signal_date": [_date(2026, 12, 7)] * 4,
            "ticker": ["AAAA3.SA", "BBBB4.SA", "CCCC3.SA", "DDDD3.SA"],
            "score": [0.1, 0.2, 0.3, 0.4],
        }
    )
    runs = pd.DataFrame(
        {
            "job": ["daily_prices"],
            "started_at": pd.to_datetime(["2026-12-10 22:30"]),
            "status": ["error"],
        }
    )
    return equity, pd.DataFrame(prices), orders, signals, runs


def test_montar_dados_semana_assembles_all_sections():
    equity, prices, orders, signals, runs = _entradas()
    dados = montar_dados_semana(_date(2026, 12, 11), equity, prices, orders, signals, runs)
    assert dados["patrimonio"] == pytest.approx(equity["equity"].iloc[-1])
    assert dados["semana"]["erro"] is None
    assert dados["semana"]["n_dias"] >= 5
    assert dados["cancelamento"] == {"executadas": 2, "canceladas": 1, "taxa": pytest.approx(1 / 3)}
    assert dados["custos_ops"]["ordens_executadas"] == 2
    assert len(dados["erros"]) == 1
    # sinais da semana (07/12) ainda sem horizonte completo de 10 pregões
    assert dados["ic_semana"]["sinais_pendentes"] == 4
    assert dados["ic_semana"]["ic_medio"] is None


def test_montar_dados_semana_without_benchmark_reports_error():
    equity, prices, orders, signals, runs = _entradas()
    prices = prices[prices["ticker"] != "BOVA11.SA"]
    dados = montar_dados_semana(_date(2026, 12, 11), equity, prices, orders, signals, runs)
    assert dados["semana"]["erro"]
