"""Corpo HTML dos e-mails: tabelas reais, cores de compra/venda, escape e fallback."""

from datetime import date

import pandas as pd

from src.notify import email_html as eh
from src.notify import email_reports as er


def test_todo_dado_e_escapado_nas_tabelas():
    html = eh.table(["Ticker"], [["<img src=x onerror=alert(1)>"]])
    assert "<img" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_compra_e_venda_tem_cores_distintas():
    trade = er.trade_notes_html(
        exec_date=date(2026, 12, 15),
        executed_orders=[
            {"side": "BUY", "ticker": "PETR4", "qty": 100, "price": 30.0, "cost": 1.0},
            {"side": "SELL", "ticker": "VALE3", "qty": 50, "price": 60.0, "cost": 1.0},
        ],
        cash_after=5000.0,
        pos_value_after=20000.0,
    )
    assert "<table" in trade and "<th" in trade
    assert f"color:{eh.TONES['pos'][0]}" in trade  # COMPRA em verde
    assert f"color:{eh.TONES['neg'][0]}" in trade  # VENDA em vermelho
    assert "COMPRA" in trade and "VENDA" in trade
    assert "R$ 25.000,00" in trade  # patrimônio = caixa + posições
    assert "SIMULAÇÃO" not in trade or "SEM CAPITAL REAL" in trade
    assert "<!DOCTYPE html>" in trade
    assert "<script" not in trade


def test_notas_parciais_aparecem_em_aviso():
    trade = er.trade_notes_html(
        exec_date=date(2026, 12, 15),
        executed_orders=[{"side": "BUY", "ticker": "ITUB4", "qty": 10, "requested_qty": 20, "price": 40.0, "cost": 0.5,
                          "partial_reason": "caixa insuficiente"}],
        cash_after=100.0,
        pos_value_after=400.0,
        status="partial",
    )
    assert "PARCIAL" in trade
    assert "10/20 ações" in trade and "caixa insuficiente" in trade


def test_reconciliacao_colore_lucro_e_prejuizo():
    html = er.reconcile_html(
        reconcile_date=date(2026, 12, 16),
        positions={
            "PETR4": {"qty": 100, "avg_price": 30.0},
            "VALE3": {"qty": 10, "avg_price": 70.0},
        },
        prices_close={"PETR4": 33.0, "VALE3": 60.0},
        equity=12000.0,
        cash=1000.0,
        pos_value=11000.0,
        n_filled=2,
    )
    assert "P&amp;L total" in html or "P&L total" in html
    assert eh.TONES["pos"][0] in html and eh.TONES["neg"][0] in html
    assert "R$ 300,00" in html  # lucro PETR4
    assert "R$ -100,00" in html or "-R$ 100,00" in html  # prejuízo VALE3


def test_sinais_html_traz_tabelas_de_ordens_e_risco():
    signals = [
        {"ticker": "PETR4", "action": "BUY", "ref_price": 30.0, "target_qty": 100,
         "stop_price": 28.5, "take_price": 35.0},
        {"ticker": "VALE3", "action": "HOLD", "ref_price": 60.0, "target_qty": 20,
         "stop_price": 57.0, "take_price": 70.0},
        {"ticker": "ITUB4", "action": "OUT", "ref_price": 40.0, "target_qty": 0,
         "stop_price": 38.0, "take_price": 45.0},
    ]
    scores = pd.Series({"PETR4": 0.5, "VALE3": 0.3, "ITUB4": -0.2})
    orders = [{"side": "BUY", "ticker": "PETR4", "qty": 100, "exec_date": date(2026, 12, 16)}]
    html = er.signal_report_html(
        signal_date=date(2026, 12, 14),
        top_tickers=["PETR4", "VALE3"],
        scores=scores,
        signals=signals,
        orders=orders,
        current_positions=[],
        equity=10000.0,
        cash=7000.0,
        pos_value=3000.0,
        perf_full={"cagr": 0.1, "sharpe": 1.0, "max_dd": -0.2, "total_return": 0.3},
    )
    assert "COMPRA" in html and "MANTER" in html
    assert "ITUB4" in html and "-0,2000" not in html  # score negativo com ponto decimal
    assert "Carteira-alvo" in html and "Gestão de risco" in html
    assert "16/12/2026" in html
    assert eh.TONES["pos"][0] in html


def test_relatorio_semanal_html_usa_mesmos_numeros_do_texto():
    dados = {
        "data_ref": date(2026, 12, 14),
        "patrimonio": 10500.0,
        "patrimonio_data": date(2026, 12, 11),
        "semana": {
            "inicio": pd.Timestamp("2026-12-04"),
            "fim": pd.Timestamp("2026-12-11"),
            "ret_patrimonio": 0.02,
            "ret_bova11": 0.01,
            "ret_cdi": 0.001,
            "vs_bova11": 0.01,
            "vs_cdi": 0.019,
            "mdd_patrimonio": -0.05,
            "mdd_bova11": -0.03,
        },
        "custos_ops": {"ordens_executadas": 4, "volume_negociado": 8000.0, "turnover": 0.5,
                       "custos": 12.0, "custos_pct_patrimonio": 0.001},
        "cancelamento": {"canceladas": 1, "executadas": 3, "taxa": 0.25},
        "erros": pd.DataFrame(),
        "ic_semana": {"ic_medio": None, "sinais_pendentes": 3},
        "ic_historico": {"ic_medio": 0.05, "n_datas": 10, "sinais_avaliados": 40, "sinais_pendentes": 2},
    }
    html = er.weekly_report_html(dados)
    assert "+2,00%" in html  # mesmo formato do texto
    assert "R$ 10.500,00" in html
    assert "Nenhum job com erro na semana." in html
    assert eh.TONES["pos"][0] in html


def test_falha_do_html_nao_impede_envio_em_texto():
    def quebra(**_):
        raise ValueError("boom")

    assert er.safe_html(quebra, a=1) is None
    assert er.safe_html(lambda **k: "<html>ok</html>") == "<html>ok</html>"


def test_html_de_componentes_nao_depende_de_css_externo():
    html = er.reconcile_html(
        reconcile_date=date(2026, 12, 16), positions={}, prices_close={},
        equity=1.0, cash=1.0, pos_value=0.0, n_filled=0,
    )
    assert "<style" not in html and "<link" not in html
    assert "display:flex" not in html and "display:grid" not in html
