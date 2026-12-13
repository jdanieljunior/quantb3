"""Registro de auditoria das decisões: hashes estáveis e sensíveis ao conteúdo."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from config import settings
from src.audit.decision_log import (
    AUDIT_SCHEMA_VERSION,
    build_decision_record,
    canonical_json,
    model_fingerprint,
)

SIGNAL = date(2026, 12, 4)


def _payload(**extra):
    base = {"top": ["A", "B"], "orders": [{"ticker": "A", "side": "BUY", "qty": 3}]}
    base.update(extra)
    return base


def _rec(**kw):
    args = dict(decision_type="signal_plan", signal_date=SIGNAL,
                payload=_payload(), universe=["B", "A"])
    args.update(kw)
    return build_decision_record(**args)


def test_mesmo_conteudo_gera_mesmo_hash():
    assert _rec()["content_hash"] == _rec()["content_hash"]


def test_ordem_do_universo_nao_muda_o_hash():
    a = _rec(universe=["A", "B", "C"])
    b = _rec(universe=["C", "A", "B", "A"])
    assert a["universe"] == ["A", "B", "C"]
    assert a["universe_hash"] == b["universe_hash"]
    assert a["content_hash"] == b["content_hash"]


def test_mudanca_de_parametro_muda_o_hash():
    base = _rec()
    changed = _rec(params={**base["params"], "stop_pct": -0.04})
    assert changed["content_hash"] != base["content_hash"]


def test_mudanca_de_universo_muda_o_hash_do_universo():
    assert _rec(universe=["A", "B"])["universe_hash"] != _rec(universe=["A", "C"])["universe_hash"]


def test_mudanca_de_ordem_muda_o_hash_da_decisao():
    other = _payload(orders=[{"ticker": "A", "side": "SELL", "qty": 3}])
    assert _rec(payload=other)["content_hash"] != _rec()["content_hash"]


def test_tipos_numpy_e_datas_sao_serializados():
    payload = {"score": np.float64(0.25), "rank": np.int64(1), "when": SIGNAL,
               "flag": np.bool_(True), "series": pd.Series({"A": 1.0})}
    text = canonical_json(payload)
    assert '"score":0.25' in text and '"when":"2026-12-04"' in text


def test_tipo_desconhecido_e_recusado():
    with pytest.raises(ValueError):
        _rec(decision_type="ordem_manual")


def test_fingerprint_do_modelo_reage_a_hiperparametros(monkeypatch):
    before = model_fingerprint()
    monkeypatch.setitem(settings.LGBM_PARAMS, "learning_rate", 0.5)
    assert model_fingerprint() != before


def test_registro_tem_versao_de_esquema_e_campos_do_banco():
    rec = _rec(code_version="abc1234")
    assert rec["schema_version"] == AUDIT_SCHEMA_VERSION
    assert rec["code_version"] == "abc1234"
    assert len(rec["model_fingerprint"]) == 64
    assert len(rec["content_hash"]) == 64
    assert {"signal_date", "decision_type", "params", "universe", "payload"} <= rec.keys()
