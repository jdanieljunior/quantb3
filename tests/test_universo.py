from datetime import date

from src.data.collector import IBRX_TICKERS, inicio_efetivo
from src.data.universo import (
    SUCESSORES,
    inicio_serie_sucessores,
    resolver_tickers,
    tickers_sem_cotacao_recente,
)


def test_codigos_antigos_viram_sucessor():
    assert resolver_tickers(["PETZ3.SA", "SOMA3.SA", "RRRP3.SA", "NTCO3.SA", "MRFG3.SA"]) == [
        "AUAU3.SA", "AZZA3.SA", "BRAV3.SA", "NATU3.SA", "MBRF3.SA",
    ]


def test_dedup_quando_dois_antigos_apontam_ao_mesmo_sucessor():
    assert resolver_tickers(["MRFG3.SA", "BRFS3.SA", "VALE3.SA"]) == ["MBRF3.SA", "VALE3.SA"]


def test_ticker_sem_entrada_no_mapa_fica_igual():
    assert resolver_tickers(["VALE3.SA", "ITUB4.SA"]) == ["VALE3.SA", "ITUB4.SA"]


def test_universo_base_ja_usa_codigos_vigentes():
    assert resolver_tickers(IBRX_TICKERS) == IBRX_TICKERS
    for antigo in SUCESSORES:
        assert antigo not in IBRX_TICKERS
    for novo, _ in [(v[0], v[1]) for v in SUCESSORES.values()]:
        assert novo in IBRX_TICKERS


def test_sucessores_com_data_efetiva_definem_inicio_da_serie():
    datas = inicio_serie_sucessores()
    assert datas == {"NATU3.SA": date(2025, 7, 2), "AUAU3.SA": date(2026, 1, 5)}
    assert inicio_efetivo("AUAU3.SA", date(2022, 1, 1)) == date(2026, 1, 5)
    assert inicio_efetivo("VALE3.SA", date(2022, 1, 1)) == date(2022, 1, 1)


def test_sem_cotacao_recente_gera_candidatos_a_sucessao():
    ref = date(2026, 12, 15)
    ultimas = {"VALE3.SA": date(2026, 12, 14), "ZZZZ3.SA": date(2026, 11, 1)}
    assert tickers_sem_cotacao_recente(["VALE3.SA", "ZZZZ3.SA", "NOVO3.SA"], ultimas, ref) == [
        "NOVO3.SA", "ZZZZ3.SA",
    ]
