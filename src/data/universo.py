"""Universo de coleta e mapa de sucessores de tickers (movimentos societários).

A lista de tickers e o mapa de sucessores ficam em ``config/universo.json``.
Trocar um código do universo é uma edição de dados, sem mexer em código.

Um ticker deixa de ter cotação no Yahoo quando a empresa muda de código
(fusão, incorporação, troca de nome). Cada sucessor traz a evidência usada.
Tickers sem cotação recente são reportados para revisão.

Para incluir um movimento novo: confirme no Yahoo que o sucessor tem série
viva e adicione uma entrada em ``sucessores`` com a evidência. A data efetiva
é o primeiro pregão real do sucessor quando conhecida; ``null`` significa que
o código antigo já não tem cotação e o sucessor vale desde a execução.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

UNIVERSO_PATH = Path(__file__).resolve().parents[2] / "config" / "universo.json"


def carregar_universo(
    path: Path = UNIVERSO_PATH,
) -> Tuple[List[str], Dict[str, Tuple[str, Optional[date], str]]]:
    """Lê tickers do universo e sucessores. Falha cedo se o arquivo for inconsistente."""
    dados = json.loads(path.read_text(encoding="utf-8"))
    tickers = list(dados["tickers"])
    if len(tickers) != len(set(tickers)):
        raise ValueError("config/universo.json: ticker repetido em 'tickers'")

    sucessores: Dict[str, Tuple[str, Optional[date], str]] = {}
    for item in dados["sucessores"]:
        antigo, novo = item["antigo"], item["novo"]
        if antigo in tickers:
            raise ValueError(f"config/universo.json: {antigo} é sucessor e não pode estar em 'tickers'")
        if novo not in tickers:
            raise ValueError(f"config/universo.json: sucessor {novo} precisa estar em 'tickers'")
        if not item.get("evidencia"):
            raise ValueError(f"config/universo.json: {antigo} sem evidência")
        efetiva = date.fromisoformat(item["efetiva"]) if item.get("efetiva") else None
        sucessores[antigo] = (novo, efetiva, item["evidencia"])
    return tickers, sucessores


UNIVERSO_IBRX, SUCESSORES = carregar_universo()


def resolver_tickers(tickers: Iterable[str]) -> List[str]:
    """Troca códigos antigos pelo sucessor e remove duplicatas, mantendo a ordem."""
    vistos = set()
    saida: List[str] = []
    for t in tickers:
        novo = SUCESSORES[t][0] if t in SUCESSORES else t
        if novo not in vistos:
            vistos.add(novo)
            saida.append(novo)
    return saida


def inicio_serie_sucessores() -> Dict[str, date]:
    """Primeiro pregão real do sucessor, quando o movimento o conhece."""
    return {novo: data for (novo, data, _) in SUCESSORES.values() if data is not None}


def tickers_sem_cotacao_recente(
    tickers: Iterable[str],
    ultima_data: Dict[str, Optional[date]],
    referencia: date,
    tolerancia_dias: int = 5,
) -> List[str]:
    """Tickers sem fechamento nos últimos ``tolerancia_dias`` dias: candidatos a sucessão."""
    saida = []
    for t in tickers:
        ultima = ultima_data.get(t)
        if ultima is None or (referencia - ultima).days > tolerancia_dias:
            saida.append(t)
    return sorted(saida)
