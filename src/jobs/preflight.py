"""QuantB3 — Checagem prévia do universo, aos domingos.

Roda antes da semana de sinais e só lê o provedor: não grava no banco nem
muda o lote. Procura o que faria a coleta de segunda falhar ou sair da
quarentena: ticker sem fechamento no último pregão, série curta demais e
salto de preço que a quarentena bloquearia. O resultado vai por Telegram
com antecedência, para haver tempo de corrigir o universo.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd

from config.settings import YFINANCE_TICKER_BLACKLIST
from src.data.collector import (
    IBRX_TICKERS,
    INITIAL_HISTORY_START,
    _download_with_retry,
    _market_wide_dates,
    _parse_yfinance_data,
    inicio_efetivo,
)
from src.data.quality import find_discontinuities, recortar_placeholder_inicial
from src.jobs.signal_schedule import BRAZIL_TZ
from src.jobs.trading_calendar import previous_b3_trading_day
from src.notify.telegram_sender import send_message

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

MIN_HISTORY_OBS = 120  # ~6 meses de pregões; abaixo disso a série é curta demais
JUMP_LOOKBACK_DAYS = 60  # saltos recentes são os que a coleta de segunda enfrentaria


@dataclass
class PreflightReport:
    as_of: date
    checked: int = 0
    sem_fechamento: List[str] = field(default_factory=list)
    sem_dados: List[str] = field(default_factory=list)
    serie_curta: Dict[str, int] = field(default_factory=dict)
    saltos: Dict[str, List[str]] = field(default_factory=dict)

    @property
    def problemas(self) -> bool:
        return bool(self.sem_fechamento or self.sem_dados or self.saltos)

    def to_text(self) -> str:
        linhas = [f"QuantB3 | Checagem do universo ({self.as_of:%d/%m/%Y})",
                  f"{self.checked} ativos verificados."]
        if self.sem_dados:
            linhas.append("Sem dados no provedor: " + ", ".join(self.sem_dados))
        if self.sem_fechamento:
            linhas.append(f"Sem fechamento em {self.as_of:%d/%m}: " + ", ".join(self.sem_fechamento))
        for ticker, obs in sorted(self.serie_curta.items()):
            linhas.append(f"Série curta: {ticker} com {obs} pregões.")
        for ticker, eventos in sorted(self.saltos.items()):
            linhas.append(f"Salto que a quarentena bloquearia em {ticker}: " + "; ".join(eventos))
        if not self.problemas:
            linhas.append("Nenhum problema que bloqueie a coleta de segunda.")
        else:
            linhas.append("Revise config/universo.json antes da segunda.")
        return "\n".join(linhas)


def analisar_ativo(
    ticker: str,
    df: pd.DataFrame,
    as_of: date,
    report: PreflightReport,
) -> None:
    """Classifica um ativo. ``df`` é a série longa do provedor (date, c, v...)."""
    if df.empty:
        report.sem_dados.append(ticker)
        return
    df = recortar_placeholder_inicial(df.dropna(subset=["c"]))
    fechado = df[(df["date"] == as_of) & df["c"].gt(0)]
    if fechado.empty:
        report.sem_fechamento.append(ticker)
    obs = int(df["c"].gt(0).sum())
    if obs < MIN_HISTORY_OBS:
        report.serie_curta[ticker] = obs


def analisar_universo(
    series: Dict[str, pd.DataFrame],
    as_of: date,
) -> PreflightReport:
    """Monta o relatório a partir das séries já baixadas (sem rede, sem banco)."""
    report = PreflightReport(as_of=as_of)
    ativos = [t for t in series if t not in YFINANCE_TICKER_BLACKLIST]
    report.checked = len(ativos)

    tratadas = {}
    for ticker in ativos:
        analisar_ativo(ticker, series[ticker], as_of, report)
        if not series[ticker].empty:
            tratadas[ticker] = recortar_placeholder_inicial(series[ticker].dropna(subset=["c"]))

    limite = as_of - timedelta(days=JUMP_LOOKBACK_DAYS)
    pares = [(t, df, None) for t, df in tratadas.items()]
    mercado_amplo = _market_wide_dates(pares)
    for ticker, df in tratadas.items():
        bloqueantes = [
            item for item in find_discontinuities(df)
            if item.date >= limite
            and not (item.split_factor is None and item.date in mercado_amplo)
        ]
        if bloqueantes:
            report.saltos[ticker] = [item.describe() for item in bloqueantes]
    return report


def baixar_universo(as_of: date, tickers: Optional[List[str]] = None) -> Dict[str, pd.DataFrame]:
    """Baixa o histórico de cada ativo do universo, como a coleta faria, sem gravar."""
    tickers = tickers or IBRX_TICKERS
    end = (as_of + timedelta(days=1)).isoformat()
    series: Dict[str, pd.DataFrame] = {}
    for ticker in tickers:
        if ticker in YFINANCE_TICKER_BLACKLIST:
            continue
        start = inicio_efetivo(ticker, INITIAL_HISTORY_START).isoformat()
        raw = _download_with_retry(ticker, start, end)
        if raw is None or raw.empty:
            series[ticker] = pd.DataFrame(columns=["date", "ticker", "o", "h", "l", "c", "v"])
            continue
        series[ticker] = _parse_yfinance_data(raw, [ticker]).assign(ticker=ticker)
    return series


def run_preflight_job(now: Optional[datetime] = None) -> PreflightReport:
    """Checagem de domingo: pregão de referência é o último pregão já encerrado."""
    now = (now or datetime.now(BRAZIL_TZ)).astimezone(BRAZIL_TZ)
    as_of = previous_b3_trading_day(now.date() + timedelta(days=1))
    series = baixar_universo(as_of)
    report = analisar_universo(series, as_of)
    texto = report.to_text()
    logger.info(texto)
    try:
        send_message(texto, parse_mode="", raise_on_uncertain=False)
    except Exception:
        logger.error("Relatório da checagem prévia não entregue")
    return report


if __name__ == "__main__":
    run_preflight_job()
