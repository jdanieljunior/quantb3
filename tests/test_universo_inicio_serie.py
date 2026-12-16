from datetime import date

from src.data.collector import IBRX_TICKERS, inicio_efetivo


def test_natu3_nao_comeca_antes_da_listagem_real():
    # 26/06 a 01/07/2025 é preço fixo sem volume; o primeiro pregão real é 02/07.
    assert inicio_efetivo("NATU3.SA", date(2022, 1, 1)) == date(2025, 7, 2)


def test_ticker_sem_regra_mantem_inicio_original():
    assert inicio_efetivo("VALE3.SA", date(2022, 1, 1)) == date(2022, 1, 1)


def test_inicio_posterior_ao_corte_e_preservado():
    assert inicio_efetivo("NATU3.SA", date(2026, 1, 1)) == date(2026, 1, 1)


def test_universo_tem_mbrf3_e_nao_tem_brfs3_nem_ntco3():
    assert "MBRF3.SA" in IBRX_TICKERS
    assert "BRFS3.SA" not in IBRX_TICKERS
    assert "NTCO3.SA" not in IBRX_TICKERS
    assert "MRFG3.SA" not in IBRX_TICKERS
