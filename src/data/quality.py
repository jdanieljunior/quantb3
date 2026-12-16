"""Validação de séries de preço antes da gravação no banco.

Um salto diário compatível com desdobramento/grupamento que sobrevive ao
ajuste do provedor indica série quebrada (por exemplo, emenda entre dois
códigos do mesmo ativo). Nesses casos o ticker é colocado em quarentena:
nada é gravado e a falha aparece no relatório da execução.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import pandas as pd

MOVE_THRESHOLD = 0.40  # |r - 1| acima disso é considerado salto
SPLIT_TOLERANCE = 0.03  # distância relativa máxima para casar com fator inteiro
MAX_SPLIT_FACTOR = 100


@dataclass(frozen=True)
class Discontinuity:
    ticker: str
    date: object
    previous_close: float
    close: float
    ratio: float
    split_factor: Optional[float]

    def describe(self) -> str:
        fator = (
            f"compatível com fator {self.split_factor:g}"
            if self.split_factor is not None
            else "sem fator inteiro"
        )
        return (
            f"{self.ticker} {self.date}: {self.previous_close:.4f} -> "
            f"{self.close:.4f} (r={self.ratio:.4f}, {fator})"
        )


def _split_factor(ratio: float) -> Optional[float]:
    """Fator inteiro (ou seu inverso) mais próximo da razão, dentro da tolerância."""
    best: Optional[float] = None
    best_error = SPLIT_TOLERANCE
    for k in range(2, MAX_SPLIT_FACTOR + 1):
        for factor in (float(k), 1.0 / k):
            error = abs(ratio / factor - 1)
            if error <= best_error:
                best, best_error = factor, error
    return best


def find_discontinuities(df: pd.DataFrame) -> List[Discontinuity]:
    """Procura saltos de fechamento dia a dia em um DataFrame longo.

    ``df`` precisa ter as colunas ``date``, ``ticker`` e ``c``. Linhas com
    fechamento não positivo são ignoradas.
    """
    if df.empty:
        return []

    found: List[Discontinuity] = []
    valid = df[["date", "ticker", "c"]].copy()
    valid = valid[valid["c"].gt(0)].sort_values(["ticker", "date"])
    for ticker, group in valid.groupby("ticker", sort=True):
        closes = group["c"].astype(float).tolist()
        dates = group["date"].tolist()
        for i in range(1, len(closes)):
            previous, current = closes[i - 1], closes[i]
            ratio = current / previous
            if abs(ratio - 1) <= MOVE_THRESHOLD:
                continue
            found.append(Discontinuity(
                ticker=ticker,
                date=dates[i],
                previous_close=previous,
                close=current,
                ratio=ratio,
                split_factor=_split_factor(ratio),
            ))
    return found


def recortar_placeholder_inicial(df: pd.DataFrame) -> pd.DataFrame:
    """Remove dias iniciais sem negociação (volume zero) antes do primeiro pregão real.

    O provedor preenche o período anterior à listagem com preço fixo e volume
    zero (ex.: NATU3 a 36,86 antes de 02/07/2025). Esses dias não são
    cotação e fariam a quarentena bloquear um ativo novo. Só as linhas
    iniciais são removidas; zeros no meio da série continuam sendo dado.
    Se nunca houve volume, a série fica como está e a validação decide.
    """
    if df.empty or "v" not in df.columns:
        return df
    ordenado = df.sort_values("date")
    negociado = ordenado[ordenado["v"].fillna(0).gt(0)]
    if negociado.empty:
        return df
    primeiro = negociado["date"].min()
    return df[df["date"] >= primeiro]
