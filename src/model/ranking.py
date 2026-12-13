"""
QuantB3 — Ranking e geração de ordens da semana
"""

from __future__ import annotations

import logging
from datetime import date
from math import isfinite
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from config.settings import (
    COST_PCT,
    SLIPPAGE_ENTRY,
    N_POSITIONS,
    PORTFOLIO_WEIGHTING,
    STOP_PCT,
    TAKE_RR,
    SLIPPAGE_STOP,
    SLIPPAGE_TAKE,
    ORDER_CASH_BUFFER_PCT,
)

logger = logging.getLogger(__name__)


def compute_risk_levels(
    entry_price: float,
    stop_pct: float = STOP_PCT,
    take_rr: float = TAKE_RR,
    slippage_stop: float = SLIPPAGE_STOP,
    slippage_take: float = SLIPPAGE_TAKE,
) -> Tuple[float, float]:
    """
    Calcula Stop Loss e Take Profit a partir do preço de entrada.

    Returns:
        (stop_price, take_price)
    """
    stop_price = entry_price * (1 + stop_pct) * (1 - slippage_stop)
    risk = entry_price - stop_price
    take_price = (entry_price + risk * take_rr) * (1 - slippage_take)
    return stop_price, take_price


def build_target_portfolio(
    top_tickers: List[str],
    prices: pd.Series,
    equity: float,
    n_positions: int = N_POSITIONS,
    weighting: str = "equal",
    volatility: Optional[pd.Series] = None,
) -> Dict[str, int]:
    """
    Constrói a carteira-alvo.

    ``weighting="equal"`` (padrão de produção): cada posição recebe equity / n_positions.
    ``weighting="inv_vol"``: cada posição recebe equity * (1/vol) / soma(1/vol) entre
    as ações escolhidas; ``volatility`` deve ter a volatilidade de todas elas.

    Args:
        top_tickers: Lista de tickers do ranking
        prices: Preços de fechamento da data do sinal
        equity: Valor total da carteira (caixa + posições)
        n_positions: Número de posições
        weighting: "equal" ou "inv_vol"
        volatility: Volatilidade (ex.: desvio dos retornos de 21 pregões) por ticker

    Returns:
        Dict ticker -> quantidade inteira
    """
    if weighting not in ("equal", "inv_vol"):
        raise ValueError(f"weighting inválido: {weighting!r}")
    if weighting == "equal":
        target_values = {t: equity / n_positions for t in top_tickers}
    else:
        if volatility is None:
            raise ValueError("weighting='inv_vol' exige a série de volatilidade")
        vols = pd.Series(volatility).reindex(list(top_tickers)).astype(float)
        bad = vols.isna() | (vols <= 0) | ~np.isfinite(vols)
        if bad.any():
            raise ValueError(f"Volatilidade ausente ou inválida para inv_vol: {list(vols.index[bad])}")
        inv = 1.0 / vols
        target_values = (equity * inv / inv.sum()).to_dict()

    orders = {}

    for ticker in top_tickers:
        price = prices.get(ticker, np.nan)
        if pd.isna(price) or not isfinite(price) or price <= 0:
            logger.warning(f"Preço inválido para {ticker}: {price}")
            continue
        qty = int(target_values[ticker] / price)
        if qty > 0:
            orders[ticker] = qty

    return orders


def _order_unit_value(price: float, side: str) -> float:
    """Custo bruto de compra ou receita líquida de venda, por unidade."""
    if side == "BUY":
        return price * (1 + SLIPPAGE_ENTRY) * (1 + COST_PCT)
    return price * (1 - SLIPPAGE_ENTRY) * (1 - COST_PCT)


def estimate_order_cash(orders: List[Dict], prices: pd.Series, cash: float) -> Dict[str, float]:
    """Usa o mesmo preço de referência e os mesmos custos do dimensionamento."""
    sells = sum(
        o["qty"] * _order_unit_value(float(prices[o["ticker"]]), "SELL")
        for o in orders if o["side"] == "SELL"
    )
    buys = sum(
        o["qty"] * _order_unit_value(float(prices[o["ticker"]]), "BUY")
        for o in orders if o["side"] == "BUY"
    )
    return {"sells": sells, "buys": buys, "after": cash + sells - buys}


def prepare_weekly_orders(
    top_tickers: List[str],
    scores: pd.Series,
    current_positions: List[Dict],
    prices: pd.Series,
    equity: float,
    signal_date: date,
    exec_date: date,
    n_positions: int = N_POSITIONS,
    *,
    cash: float,
    weighting: str = PORTFOLIO_WEIGHTING,
    volatility: Optional[pd.Series] = None,
) -> Tuple[List[Dict], List[Dict]]:
    """Transforma a carteira teórica em um plano financiável ao preço de referência."""
    if not isfinite(cash) or not isfinite(equity) or equity < 0:
        raise ValueError("Caixa ou patrimônio inválido para dimensionar as ordens.")

    current = {p["ticker"]: int(p["qty"]) for p in current_positions}
    for ticker in current:
        price = prices.get(ticker, np.nan)
        if pd.isna(price) or not isfinite(price) or price <= 0:
            raise ValueError(f"Sem preço de referência válido para posição aberta: {ticker}")

    ideal = build_target_portfolio(
        top_tickers, prices, equity, n_positions,
        weighting=weighting, volatility=volatility,
    )
    target = dict(ideal)
    orders = []

    def add_order(ticker: str, side: str, qty: int) -> None:
        orders.append({
            "signal_date": signal_date,
            "exec_date": exec_date,
            "ticker": ticker,
            "side": side,
            "qty": qty,
            "price": None,
            "cost": None,
            "status": "PENDING",
            "note_id": None,
        })

    # Reduções e saídas vêm primeiro, inclusive posições sem score novo.
    for ticker, qty in sorted(current.items()):
        sell_qty = qty - ideal.get(ticker, 0)
        if sell_qty > 0:
            add_order(ticker, "SELL", sell_qty)
    available = max(0.0, estimate_order_cash(orders, prices, cash)["after"])
    budget = available * (1 - ORDER_CASH_BUFFER_PCT)

    # O ranking selecionado determina a prioridade de alocação e execução.
    for ticker in dict.fromkeys(top_tickers):
        cur_qty = current.get(ticker, 0)
        requested = ideal.get(ticker, 0) - cur_qty
        if requested <= 0:
            continue
        unit_cost = _order_unit_value(float(prices[ticker]), "BUY")
        qty = min(requested, int(budget / unit_cost))
        if qty > 0:
            add_order(ticker, "BUY", qty)
            budget = max(0.0, budget - qty * unit_cost)
        target[ticker] = cur_qty + qty
        if qty < requested:
            logger.info("%s: compra ajustada ao caixa estimado (%s de %s ações)", ticker, qty, requested)

    all_tickers_ranked = dict.fromkeys([
        *scores.sort_values(ascending=False, kind="stable").index,
        *top_tickers, *sorted(current),
    ])
    signals = []
    for rank, ticker in enumerate(all_tickers_ranked, 1):
        price = prices.get(ticker, np.nan)
        if pd.isna(price) or not isfinite(price) or price <= 0:
            continue
        cur_qty, target_qty = current.get(ticker, 0), target.get(ticker, 0)
        if target_qty > cur_qty:
            action = "BUY"
        elif target_qty < cur_qty:
            action = "SELL"
        else:
            action = "HOLD" if cur_qty else "OUT"
        stop_p, take_p = compute_risk_levels(price)
        score = scores.get(ticker, 0)
        signals.append({
            "signal_date": signal_date,
            "ticker": ticker,
            "score": float(score) if pd.notna(score) and isfinite(score) else 0.0,
            "rank": rank,
            "action": action,
            "target_qty": target_qty,
            "ideal_target_qty": ideal.get(ticker, 0),  # Somente para o relatório.
            "ref_price": float(price),
            "stop_price": float(stop_p),
            "take_price": float(take_p),
        })
    return orders, signals
