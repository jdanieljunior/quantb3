"""Registro de auditoria das decisões: sinal, parâmetros, modelo e universo.

Cada plano semanal gera um registro com impressão digital (SHA-256) do
modelo, dos parâmetros de estratégia e do universo elegível. O mesmo
conteúdo gera o mesmo hash, então regravar um plano idêntico não duplica
a linha (ver sql/016_decision_audit.sql).
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from typing import Any, Dict, Iterable, Optional

import numpy as np
import pandas as pd

from config import settings

AUDIT_SCHEMA_VERSION = 1
DECISION_TYPES = ("signal_plan", "execution", "reconciliation")


def _default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (pd.Series, pd.Index)):
        return list(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Tipo não serializável na auditoria: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """JSON determinístico: chaves ordenadas, sem espaços, floats via repr."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=_default,
                      ensure_ascii=False)


def fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def model_fingerprint() -> str:
    """Impressão digital do modelo: hiperparâmetros, variáveis e horizonte."""
    return fingerprint({
        "lgbm_params": settings.LGBM_PARAMS,
        "feature_names": settings.FEATURE_NAMES,
        "forward_days": settings.FORWARD_DAYS,
        "train_min_days": settings.TRAIN_MIN_DAYS,
        "liq_percentile": settings.LIQ_PERCENTILE,
        "sticky_buffer": settings.STICKY_BUFFER,
    })


def strategy_params() -> Dict[str, Any]:
    """Parâmetros de execução e risco que afetam as ordens geradas."""
    return {
        "n_positions": settings.N_POSITIONS,
        "stop_pct": settings.STOP_PCT,
        "take_rr": settings.TAKE_RR,
        "slippage_entry": settings.SLIPPAGE_ENTRY,
        "slippage_stop": settings.SLIPPAGE_STOP,
        "slippage_take": settings.SLIPPAGE_TAKE,
        "cost_pct": settings.COST_PCT,
        "order_cash_buffer_pct": settings.ORDER_CASH_BUFFER_PCT,
    }


def build_decision_record(
    *,
    decision_type: str,
    signal_date: date,
    payload: Dict[str, Any],
    universe: Iterable[str],
    params: Optional[Dict[str, Any]] = None,
    model_fp: Optional[str] = None,
    code_version: Optional[str] = None,
) -> Dict[str, Any]:
    """Monta o registro de auditoria. Não toca no banco."""
    if decision_type not in DECISION_TYPES:
        raise ValueError(f"Tipo de decisão desconhecido: {decision_type}")
    universe_list = sorted({str(t).strip() for t in universe if str(t).strip()})
    params = strategy_params() if params is None else params
    model_fp = model_fingerprint() if model_fp is None else model_fp
    universe_hash = fingerprint(universe_list)
    content = {
        "decision_type": decision_type,
        "signal_date": signal_date,
        "model_fingerprint": model_fp,
        "params": params,
        "universe_hash": universe_hash,
        "payload": payload,
    }
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "decision_type": decision_type,
        "signal_date": signal_date,
        "model_fingerprint": model_fp,
        "code_version": code_version,
        "params": params,
        "universe": universe_list,
        "universe_hash": universe_hash,
        "payload": payload,
        "content_hash": fingerprint(content),
    }
