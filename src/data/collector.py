"""
QuantB3 — Coletor de dados OHLCV via yfinance
Atualiza a tabela prices no Supabase com dados do universo IBRX.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, List, Optional

import pandas as pd
import yfinance as yf

from config.settings import (
    BENCHMARKS,
    BOVA_TICKER,
    MIN_OBS_PCT,
    YFINANCE_RETRY_ATTEMPTS,
    YFINANCE_RETRY_DELAY,
    YFINANCE_TICKER_BLACKLIST,
    YFINANCE_TIMEOUT,
    YFINANCE_INITIAL_TICKERS_PER_RUN,
)
from src.data.quality import find_discontinuities
from src.data.universo import inicio_serie_sucessores, resolver_tickers, tickers_sem_cotacao_recente
from src.db.repositories import get_latest_price_dates, upsert_prices
from src.jobs.trading_calendar import is_b3_trading_day

logger = logging.getLogger(__name__)

# Universo IBRX (~86 tickers líquidos) + benchmarks
IBRX_TICKERS = [
    "AUAU3.SA", "AZZA3.SA", "BRAV3.SA",  # sucessores de PETZ3, SOMA3 e RRRP3 (ver universo.py)
    "ABEV3.SA", "ALOS3.SA", "ALPA4.SA", "AMER3.SA", "ASAI3.SA",
    "AZUL4.SA", "B3SA3.SA", "BBAS3.SA", "BBDC3.SA", "BBDC4.SA",
    "BBSE3.SA", "BEEF3.SA", "BPAC11.SA", "BRAP4.SA",
    "BRKM5.SA", "CASH3.SA", "CCRO3.SA", "CIEL3.SA", "CMIG4.SA",
    "COGN3.SA", "CPFE3.SA", "CPLE6.SA", "CRFB3.SA", "CSAN3.SA",
    "CSNA3.SA", "CVCB3.SA", "CYRE3.SA", "DXCO3.SA", "ECOR3.SA",
    "EGIE3.SA", "ELET3.SA", "ELET6.SA", "EMBR3.SA", "ENEV3.SA",
    "ENGI11.SA", "EQTL3.SA", "EZTC3.SA", "FLRY3.SA", "GGBR4.SA",
    "GOAU4.SA", "GOLL4.SA", "HAPV3.SA", "HYPE3.SA", "IGTI11.SA",
    "INTB3.SA", "IRBR3.SA", "ITSA4.SA", "ITUB4.SA", "JBSS3.SA",
    "JHSF3.SA", "KLBN11.SA", "LREN3.SA", "LWSA3.SA", "MGLU3.SA",
    "MBRF3.SA", "MRVE3.SA", "MULT3.SA", "NATU3.SA", "PCAR3.SA",
    "PETR3.SA", "PETR4.SA", "PRIO3.SA", "QUAL3.SA",
    "RADL3.SA", "RAIL3.SA", "RAIZ4.SA", "RDOR3.SA", "RENT3.SA",
    "SANB11.SA", "SBSP3.SA", "SLCE3.SA", "SMTO3.SA",
    "SUZB3.SA", "TAEE11.SA", "TIMS3.SA", "TOTS3.SA",
    "UGPA3.SA", "USIM5.SA", "VALE3.SA", "VBBR3.SA", "VIVT3.SA",
    "WEGE3.SA", "YDUQ3.SA",
] + BENCHMARKS

# Rebaixa uma janela recente para corrigir eventuais lacunas do Yahoo Finance.
# Ela é maior que a maior janela de feature (63 pregões).
REPAIR_LOOKBACK_DAYS = 100
INITIAL_HISTORY_START = date(2022, 1, 1)
# Primeiro pregão real de séries que o Yahoo preenche com preço fixo e volume
# zero antes da listagem (NATU3: 36,86 de 26/06 a 01/07/2025, depois 10,19 em
# 02/07). Sem este corte, a quarentena bloqueia o ticker novo.
INICIO_SERIE_POR_TICKER = inicio_serie_sucessores()


def inicio_efetivo(ticker: str, ticker_start: date) -> date:
    """Data de início da coleta, respeitando o primeiro pregão real do ticker."""
    return max(ticker_start, INICIO_SERIE_POR_TICKER.get(ticker, ticker_start))


@dataclass
class PriceUpdateReport:
    """Resultado de uma coleta: o que foi gravado, o que ficou sem fechamento
    e o que foi colocado em quarentena por quebra de série."""

    reference_date: Optional[date] = None
    rows: int = 0
    missing_close: List[str] = field(default_factory=list)
    quarantined: List[str] = field(default_factory=list)
    quarantine_details: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing_close and not self.quarantined


def exclude_blacklisted(prices_df: pd.DataFrame) -> pd.DataFrame:
    """Remove da base de preços os tickers da blacklist (ex.: RAIZ4.SA)."""
    if prices_df.empty:
        return prices_df
    return prices_df[~prices_df["ticker"].isin(YFINANCE_TICKER_BLACKLIST)]


MARKET_WIDE_MIN_TICKERS = 3


def _market_wide_dates(pending) -> set:
    """Datas em que ao menos ``MARKET_WIDE_MIN_TICKERS`` ativos tiveram salto."""
    counts: dict = {}
    for _ticker, df, _last in pending:
        seen = {item.date for item in find_discontinuities(df)}
        for day in seen:
            counts[day] = counts.get(day, 0) + 1
    return {day for day, n in counts.items() if n >= MARKET_WIDE_MIN_TICKERS}


def find_stale_tickers(
    as_of_date: date,
    tickers: Optional[List[str]] = None,
) -> List[str]:
    """Tickers do universo ativo sem fechamento gravado em ``as_of_date``."""
    if tickers is None:
        tickers = resolver_tickers(IBRX_TICKERS)
    active = [t for t in tickers if t not in YFINANCE_TICKER_BLACKLIST]
    latest = get_latest_price_dates(active)
    return sorted(t for t in active if latest.get(t) is None or latest[t] < as_of_date)


def split_stale_tickers(
    as_of_date: date,
    protected: Iterable[str],
) -> tuple[List[str], List[str]]:
    """Separa os tickers sem fechamento em ``as_of_date`` em dois grupos.

    ``bloqueantes``: têm posição, ordem pendente ou são benchmark. Sem preço
    do dia, o lote ou a execução não pode seguir com segurança.
    ``descartaveis``: nada depende deles hoje. Saem do lote com alerta, em vez
    de travar a carteira inteira por um código sem cotação.
    """
    protected_set = set(protected) | set(BENCHMARKS)
    stale = find_stale_tickers(as_of_date)
    blocking = [t for t in stale if t in protected_set]
    dropped = [t for t in stale if t not in protected_set]
    return blocking, dropped


def _download_with_retry(
    ticker: str,
    start: str,
    end: str,
    attempts: int = YFINANCE_RETRY_ATTEMPTS,
    delay: int = YFINANCE_RETRY_DELAY,
) -> Optional[pd.DataFrame]:
    """Baixa um ativo por vez com timeout e retry automático."""
    for attempt in range(attempts):
        try:
            logger.info(
                "yfinance: %s, tentativa %s/%s (timeout=%ss)",
                ticker,
                attempt + 1,
                attempts,
                YFINANCE_TIMEOUT,
            )
            data = yf.download(
                ticker,
                start=start,
                end=end,
                auto_adjust=True,
                progress=False,
                threads=False,
                timeout=YFINANCE_TIMEOUT,
            )
            if data is not None and not data.empty:
                return data
            logger.warning("%s: yfinance retornou vazio", ticker)
        except Exception as e:
            logger.warning("%s: erro yfinance: %s", ticker, e)
        if attempt < attempts - 1:
            time.sleep(delay)

    return None


def _parse_yfinance_data(raw: pd.DataFrame, tickers: List[str]) -> pd.DataFrame:
    """
    Converte o DataFrame multi-level do yfinance para formato longo:
    date, ticker, o, h, l, c, v
    """
    records = []

    if isinstance(raw.columns, pd.MultiIndex):
        # Múltiplos tickers: MultiIndex (field, ticker)
        for ticker in tickers:
            try:
                sub = raw.xs(ticker, axis=1, level=1)
                sub = sub.rename(columns={
                    "Open": "o", "High": "h", "Low": "l",
                    "Close": "c", "Volume": "v"
                })
                sub = sub[["o", "h", "l", "c", "v"]].dropna(how="all")
                sub["ticker"] = ticker
                sub.index.name = "date"
                sub = sub.reset_index()
                records.append(sub)
            except KeyError:
                logger.debug(f"Ticker {ticker} não encontrado nos dados")
    else:
        # Ticker único
        ticker = tickers[0] if tickers else "UNKNOWN"
        sub = raw.rename(columns={
            "Open": "o", "High": "h", "Low": "l",
            "Close": "c", "Volume": "v"
        })
        sub = sub[["o", "h", "l", "c", "v"]].dropna(how="all")
        sub["ticker"] = ticker
        sub.index.name = "date"
        sub = sub.reset_index()
        records.append(sub)

    if not records:
        return pd.DataFrame()

    df = pd.concat(records, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def update_prices(
    tickers: Optional[List[str]] = None,
    start_date: Optional[date] = None,
    force_full: bool = False,
    max_new_tickers: Optional[int] = None,
    as_of_date: Optional[date] = None,
) -> int:
    """Wrapper de compatibilidade: devolve apenas o número de registros."""
    return collect_prices(
        tickers=tickers,
        start_date=start_date,
        force_full=force_full,
        max_new_tickers=max_new_tickers,
        as_of_date=as_of_date,
    ).rows


def collect_prices(
    tickers: Optional[List[str]] = None,
    start_date: Optional[date] = None,
    force_full: bool = False,
    max_new_tickers: Optional[int] = None,
    as_of_date: Optional[date] = None,
) -> PriceUpdateReport:
    """
    Atualiza preços no banco de dados e devolve um relatório da coleta.

    Args:
        tickers: Lista de tickers (default: IBRX_TICKERS completo)
        start_date: Data inicial para todos os tickers (opcional)
        force_full: Se True, baixa desde 2022-01-01 independente do banco
        max_new_tickers: Limite de tickers sem histórico para esta execução
        as_of_date: Data operacional cujo fechamento deve estar disponível.
            Quando omitida, usa a data do ambiente atual.

    Returns:
        Número de registros inseridos/atualizados
    """
    if tickers is None:
        tickers = resolver_tickers(IBRX_TICKERS)

    ignored_tickers = sorted(set(tickers) & YFINANCE_TICKER_BLACKLIST)
    if ignored_tickers:
        logger.warning(
            "Ignorando %s ticker(s) na blacklist do Yahoo Finance: %s",
            len(ignored_tickers),
            ", ".join(ignored_tickers),
        )
        tickers = [ticker for ticker in tickers if ticker not in YFINANCE_TICKER_BLACKLIST]

    if not tickers:
        logger.warning("Nenhum ticker disponível para atualização após aplicar a blacklist")
        return PriceUpdateReport(reference_date=as_of_date)

    # ``end`` no yfinance é exclusivo. A data operacional é recebida pelos
    # jobs para não deixar um runner UTC avançar artificialmente o pregão B3.
    reference_date = as_of_date or date.today()
    end = (reference_date + timedelta(days=1)).strftime("%Y-%m-%d")
    latest_by_ticker = get_latest_price_dates(tickers)
    missing_tickers = [ticker for ticker in tickers if ticker not in latest_by_ticker]
    if max_new_tickers is None:
        max_new_tickers = YFINANCE_INITIAL_TICKERS_PER_RUN

    if force_full or start_date:
        selected_tickers = tickers
    else:
        selected_missing = set(missing_tickers[:max_new_tickers])
        selected_tickers = [
            ticker for ticker in tickers
            if ticker in latest_by_ticker or ticker in selected_missing
        ]

    logger.info(
        "Cobertura: %s ticker(s) com histórico, %s sem histórico; %s selecionados nesta execução",
        len(latest_by_ticker),
        len(missing_tickers),
        len(selected_tickers),
    )
    if len(missing_tickers) > max_new_tickers and not (force_full or start_date):
        logger.info(
            "Carga inicial progressiva: %s ticker(s) pendentes para as próximas execuções",
            len(missing_tickers) - max_new_tickers,
        )
    total_rows = 0
    pending: list = []
    report = PriceUpdateReport(reference_date=reference_date)

    for index, ticker in enumerate(selected_tickers, start=1):
        logger.info("  Ativo %s/%s: %s", index, len(selected_tickers), ticker)

        if force_full:
            ticker_start = INITIAL_HISTORY_START
        elif start_date:
            ticker_start = start_date
        else:
            last_date = latest_by_ticker.get(ticker)
            # Ticker novo: carga inicial completa. Ticker existente: rebaixa
            # os últimos 100 dias para reparar lacunas como a de 31/07/2026.
            ticker_start = (
                INITIAL_HISTORY_START
                if last_date is None
                else max(INITIAL_HISTORY_START, last_date - timedelta(days=REPAIR_LOOKBACK_DAYS))
            )

        ticker_start = inicio_efetivo(ticker, ticker_start)
        start = ticker_start.strftime("%Y-%m-%d")

        # O Yahoo serve a mesma série nos dois códigos. Preserve a chave do razão.
        provider_ticker = ticker
        if ticker == "RAIZ4.SA" and reference_date >= date(2026, 11, 3):
            provider_ticker = "RAIZ55.SA"
        raw = _download_with_retry(provider_ticker, start, end)
        raw_last_date = None
        df = pd.DataFrame(columns=["date", "ticker", "o", "h", "l", "c", "v"])
        if raw is not None and not raw.empty:
            raw_last_date = pd.Timestamp(raw.index.max()).date()
            df = _parse_yfinance_data(raw, [provider_ticker]).assign(ticker=ticker).reindex(
                columns=["date", "ticker", "o", "h", "l", "c", "v"]
            )

        valid_closes = 0
        if not df.empty:
            valid_closes = int(((df["date"] == reference_date) & df["c"].gt(0)).sum())
        logger.info(
            "%s: data solicitada=%s, última data bruta=%s, fechamentos válidos=%s",
            ticker, reference_date, raw_last_date, valid_closes,
        )

        if as_of_date and is_b3_trading_day(as_of_date) and valid_closes == 0:
            logger.warning("%s: consultando fechamento pontual de %s", ticker, as_of_date)
            exact_raw = _download_with_retry(provider_ticker, as_of_date.isoformat(), end)
            exact_last_date = None
            if exact_raw is not None and not exact_raw.empty:
                exact_last_date = pd.Timestamp(exact_raw.index.max()).date()
                exact_df = _parse_yfinance_data(exact_raw, [provider_ticker]).assign(ticker=ticker)
                if not exact_df.empty:
                    exact_df = exact_df[(exact_df["date"] == as_of_date) & exact_df["c"].gt(0)]
                    df = pd.concat([df, exact_df], ignore_index=True).drop_duplicates(
                        subset=["date", "ticker"], keep="last",
                    )
            valid_closes = int(((df["date"] == as_of_date) & df["c"].gt(0)).sum())
            logger.info(
                "%s: consulta pontual data solicitada=%s, última data bruta=%s, fechamentos válidos=%s",
                ticker, as_of_date, exact_last_date, valid_closes,
            )

        if df.empty:
            logger.warning("  %s: sem dados", ticker)
            report.missing_close.append(ticker)
            continue

        # Remove linhas com Close nulo
        df = df.dropna(subset=["c"])
        pending.append((ticker, df, latest_by_ticker.get(ticker)))

        time.sleep(0.25)  # Rate limiting

    # Dias com salto simultâneo em vários ativos são evento de mercado (ex.:
    # circuit breaker), não erro de dado. Só saltos sem fator inteiro são
    # isentos; desdobramento isolado continua em quarentena.
    market_dates = _market_wide_dates(pending)
    for ticker, df, last_stored in pending:
        jumps = [
            item for item in find_discontinuities(df)
            if last_stored is None or item.date > last_stored
        ]
        blocking = [
            item for item in jumps
            if not (item.split_factor is None and item.date in market_dates)
        ]
        if jumps and not blocking:
            logger.warning("  %s: saltos em dia de mercado amplo, aceitos: %s",
                           ticker, [str(d) for d in sorted(market_dates)][:3])
        if blocking:
            for item in blocking:
                logger.error("  QUARENTENA %s", item.describe())
            report.quarantined.append(ticker)
            report.quarantine_details.extend(item.describe() for item in blocking)
            continue

        rows = upsert_prices(df)
        total_rows += rows
        logger.info("  %s: %s registros inseridos", ticker, rows)

    report.rows = total_rows
    logger.info(
        "Total: %s registros; sem fechamento=%s; quarentena=%s",
        total_rows, report.missing_close, report.quarantined,
    )
    if report.missing_close:
        logger.warning(
            "Sem cotação para %s: se houve mudança de código, inclua o sucessor em "
            "src/data/universo.py (SUCESSORES) após confirmar a série no Yahoo.",
            report.missing_close,
        )
    return report


def load_prices_from_csv(csv_path: str) -> pd.DataFrame:
    """
    Carrega preços do CSV histórico e faz upsert no banco.
    Útil para carga inicial.

    Formato CSV: Data, ticker, O, H, L, C, V
    """
    logger.info(f"Carregando CSV: {csv_path}")
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]

    # Normaliza nomes de colunas
    col_map = {
        "Data": "date", "data": "date",
        "O": "o", "H": "h", "L": "l", "C": "c", "V": "v",
        "open": "o", "high": "h", "low": "l", "close": "c", "volume": "v",
    }
    df = df.rename(columns=col_map)
    df["date"] = pd.to_datetime(df["date"]).dt.date

    required = ["date", "ticker", "o", "h", "l", "c", "v"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Colunas faltando no CSV: {missing}")

    df = df[required].dropna(subset=["c"])

    logger.info(f"  {len(df)} registros carregados do CSV")
    rows = upsert_prices(df)
    logger.info(f"  {rows} registros inseridos no banco")
    return df
