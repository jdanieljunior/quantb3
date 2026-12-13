import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_estrategias_alternativas import realize  # noqa: E402
from src.backtest.walkforward import BENCHMARK, CDI_RATE_YEAR, BacktestData  # noqa: E402


def _data(n=12):
    cal = pd.bdate_range("2024-01-01", periods=n)
    flat = pd.DataFrame(100.0, index=cal, columns=["AAA3.SA", BENCHMARK])
    return BacktestData(close=flat[["AAA3.SA"]], opens=flat, volumes=flat[["AAA3.SA"]],
                        bench_close=flat[BENCHMARK])


def test_caixa_rende_cdi_sem_custo():
    data = _data()
    cal = data.cal
    sigs = [cal[0], cal[5], cal[10]]
    weights = {s: {} for s in sigs}
    per = realize(weights, data)
    expected = (1 + CDI_RATE_YEAR) ** (per["days"] / 365) - 1
    assert per["cost"].abs().max() == pytest.approx(0.0)
    assert per["net"].to_list() == pytest.approx(expected.to_list())


def test_acao_flat_sem_caixa_so_paga_custo_de_entrada():
    data = _data()
    cal = data.cal
    sigs = [cal[0], cal[5], cal[10]]
    weights = {cal[0]: {"AAA3.SA": 1.0}, cal[5]: {"AAA3.SA": 1.0}, cal[10]: {"AAA3.SA": 1.0}}
    per = realize(weights, data)
    assert per["gross"].abs().max() == pytest.approx(0.0)
    # primeiro período: compra de 100% = turnover 1,0 (custo por lado) e depois nada
    assert per["cost"].iloc[0] == pytest.approx(0.0008)
    assert per["cost"].iloc[1] == pytest.approx(0.0)
