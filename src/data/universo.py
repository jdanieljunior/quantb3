"""Universo de coleta e mapa de sucessores de tickers (movimentos societários).

Um ticker deixa de ter cotação no Yahoo quando a empresa muda de código
(fusão, incorporação, troca de nome). Este módulo mantém o mapa explícito de
sucessores, com a evidência usada, e resolve qualquer lista de tickers para o
código vigente. Tickers sem cotação recente são reportados para revisão.

Para incluir um movimento novo: confirme no Yahoo que o sucessor tem série
viva e adicione uma entrada em ``SUCESSORES`` com a evidência. A data efetiva
é o primeiro pregão real do sucessor quando conhecida; ``None`` significa que
o código antigo já não tem cotação e o sucessor vale desde a execução.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

# antigo -> (sucessor, data efetiva ou None, evidência verificada)
SUCESSORES: Dict[str, Tuple[str, Optional[date], str]] = {
    "MRFG3.SA": ("MBRF3.SA", None,
                 "Marfrig fundida à BRF; MBRF3 com série viva (fech. 18,82 em 15/12/2026); "
                 "MRFG3 sem símbolo no Yahoo"),
    "BRFS3.SA": ("MBRF3.SA", None,
                 "BRF com código MBRF3 após a fusão; BRFS3 sem símbolo no Yahoo"),
    "NTCO3.SA": ("NATU3.SA", date(2025, 7, 2),
                 "Natura: NATU3 com volume a partir de 02/07/2025; NTCO3 sem símbolo no Yahoo"),
    "SOMA3.SA": ("AZZA3.SA", None,
                 "Soma incorporada pela Arezzo/Azzas (AZZA3 com série viva); SOMA3 sem dados no Yahoo"),
    "RRRP3.SA": ("BRAV3.SA", None,
                 "3R Petroleum e Brava; BRAV3 com série viva; RRRP3 sem dados no Yahoo"),
    "PETZ3.SA": ("AUAU3.SA", date(2026, 1, 5),
                 "Petz/Cobasi: AUAU3 com volume a partir de 05/01/2026; PETZ3 sem dados no Yahoo"),
}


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
