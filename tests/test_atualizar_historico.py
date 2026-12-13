"""Atualização do histórico oficial: esquema, exclusões, continuidade com a base e saída versionada."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("atualizar_historico", ROOT / "scripts" / "atualizar_historico.py")
ah = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ah)


def barras(rows):
    """rows: (data, ticker, C). O/H/L = C, V fixo."""
    df = pd.DataFrame(rows, columns=["Data", "ticker", "C"])
    df["Data"] = pd.to_datetime(df["Data"])
    df["O"] = df["H"] = df["L"] = df["C"]
    df["V"] = 1000
    return df[ah.COLUNAS]


def escrever(df, path):
    out = df.copy()
    out["Data"] = out["Data"].dt.strftime("%Y-%m-%d")
    out.to_csv(path, index=False)
    return path


def test_validar_detecta_duplicata_nulo_e_ohlc_inconsistente():
    df = barras([("2026-12-01", "PETR4.SA", 10.0), ("2026-12-01", "PETR4.SA", 10.0)])
    df.loc[1, "H"] = 9.0  # H < L/C
    erros = ah.validar(df)
    assert any("duplicadas" in e for e in erros)
    assert any("OHLC" in e for e in erros)
    df2 = barras([("2026-12-01", "PETR4.SA", 10.0)])
    df2.loc[0, "V"] = None
    assert any("nulos" in e for e in ah.validar(df2))


def test_excluir_remove_tickers_pedidos_e_conta_linhas():
    df = barras([("2026-12-01", "RAIZ4.SA", 1.0), ("2026-12-01", "PETR4.SA", 10.0), ("2026-12-02", "RAIZ4.SA", 1.1)])
    out, removidos = ah.excluir(df, ("RAIZ4.SA", "HAPV3.SA"))
    assert list(out.ticker) == ["PETR4.SA"]
    assert removidos == {"RAIZ4.SA": 2}


def test_base_com_razao_constante_preenche_dias_faltantes_reescalados():
    # Mesma série, base em outra vintage de ajuste (fator 0,5); base tem um dia a mais.
    novo = barras([("2026-12-01", "VALE3.SA", 20.0), ("2026-12-02", "VALE3.SA", 21.0)])
    base = barras([("2026-12-01", "VALE3.SA", 10.0), ("2026-12-02", "VALE3.SA", 10.5), ("2026-12-03", "VALE3.SA", 11.0)])
    comp = ah.comparar_base(novo, base)
    assert comp["nao_proporcional"].empty
    out = ah.unir(novo, base, comp)
    assert len(out) == 3
    dia3 = out[out.Data == pd.Timestamp("2026-12-03")].iloc[0]
    assert dia3["C"] == pytest.approx(22.0)  # 11,0 × razão 2,0


def test_ticker_com_razao_nao_constante_fica_fora_da_uniao():
    novo = barras([("2026-12-01", "XPTO3.SA", 10.0), ("2026-12-02", "XPTO3.SA", 10.0)])
    base = barras([("2026-12-01", "XPTO3.SA", 10.0), ("2026-12-02", "XPTO3.SA", 5.0), ("2026-12-03", "XPTO3.SA", 5.0)])
    comp = ah.comparar_base(novo, base)
    assert list(comp["nao_proporcional"]["ticker"]) == ["XPTO3.SA"]
    assert len(ah.unir(novo, base, comp)) == 2


def test_saltos_sao_classificados_sem_esconder_nenhum():
    rows = [("2026-10-23", "ASAI3.SA", 10.0), ("2026-10-26", "ASAI3.SA", 5.7),   # evento documentado
            ("2026-10-23", "ABCD3.SA", 10.0), ("2026-10-26", "ABCD3.SA", 2.5),   # fator 4 sem evento
            ("2026-10-30", "WXYZ3.SA", 10.0), ("2026-11-02", "WXYZ3.SA", 5.5)]   # sem fator, sem evento
    status = [s for _, s in ah.checar_saltos(barras(rows))]
    assert len(status) == 3
    assert sum(s.startswith("mantido") for s in status) == 1
    assert sum(s.startswith("VERIFICAR") for s in status) == 2


def test_main_grava_arquivo_versionado_sem_sobrescrever(tmp_path):
    novo = escrever(barras([("2026-12-01", "PETR4.SA", 10.0), ("2026-12-02", "PETR4.SA", 10.2),
                            ("2026-12-02", "RAIZ4.SA", 1.0)]), tmp_path / "novo.csv")
    saida = tmp_path / "saida"
    assert ah.main(["--novo", str(novo), "--saida-dir", str(saida)]) == 0
    arquivos = sorted(p.name for p in saida.iterdir())
    assert "cotacoes_ibrx_ohlcv_ate_2026-12-02.csv" in arquivos
    assert "relatorio_atualizacao_2026-12-02.md" in arquivos
    lido = pd.read_csv(saida / "cotacoes_ibrx_ohlcv_ate_2026-12-02.csv")
    assert "RAIZ4.SA" not in set(lido.ticker)  # exclusão padrão
    assert ah.main(["--novo", str(novo), "--saida-dir", str(saida)]) == 3  # não sobrescreve
    assert "RAIZ4.SA (3 linhas removidas)" not in (saida / "relatorio_atualizacao_2026-12-02.md").read_text(encoding="utf-8")


def test_main_reprova_esquema_sem_gravar(tmp_path):
    df = barras([("2026-12-01", "PETR4.SA", 10.0), ("2026-12-01", "PETR4.SA", 10.0)])
    novo = escrever(df, tmp_path / "ruim.csv")
    saida = tmp_path / "saida"
    assert ah.main(["--novo", str(novo), "--saida-dir", str(saida)]) == 2
    assert not saida.exists()
