"""Semana completa com dados sintéticos: sinal -> ordens -> execução -> razão.

Cobre o caso de redução 10 -> 8, que na versão arquivada do ranking gerava
BUY 8 em vez de SELL 2 (ver docs/MEMORIAIS_DESCRITIVOS.md, achado 1). O
teste verifica a semana inteira, não só o plano: a execução precisa chegar
ao mesmo estado que o alvo e o razão precisa reconstruir o caixa executado.

Evidência: com a mesma carteira, `prepare_weekly_orders` do commit 4194c15
(antes da correção 0178886) gera BUY 8 para T0; a versão atual gera SELL 2.
"""

import random
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.settings import N_POSITIONS
from src.execution.ledger import rebuild_portfolio_from_orders
from src.execution.simulator import execute_pending_orders
from src.model.ranking import prepare_weekly_orders

SIGNAL = date(2026, 12, 4)   # sexta
TRADE = date(2026, 12, 7)    # próximo pregão (segunda)
PRICE = 10.0


def _ohlc(tickers, price=PRICE):
    return pd.DataFrame([
        {"ticker": t, "o": price, "h": price, "l": price, "c": price} for t in tickers
    ])


def _held(qtys, price=PRICE):
    return [{"ticker": t, "qty": q, "avg_price": price} for t, q in qtys.items()]


def _positions_from(held):
    return {h["ticker"]: {"qty": h["qty"], "avg_price": h["avg_price"],
                          "stop": 0.0, "take": 0.0} for h in held}


def _plan(top, held, prices, cash, equity=None):
    if equity is None:
        equity = cash + sum(h["qty"] * float(prices[h["ticker"]]) for h in held)
    scores = pd.Series({t: 1.0 for t in top}, dtype=float)
    return prepare_weekly_orders(
        top, scores, held, prices, equity, SIGNAL, TRADE, n_positions=N_POSITIONS, cash=cash,
    )


def _opening_orders(held, price=PRICE):
    """Compras executadas na semana anterior que formam a carteira inicial."""
    return [
        {"id": -i, "status": "FILLED", "side": "BUY", "ticker": h["ticker"],
         "qty": h["qty"], "price": price, "cost": 0.0, "exec_date": date(2026, 12, 1)}
        for i, h in enumerate(held, 1)
    ]


def _as_filled(executed):
    return [{**o, "id": i, "status": "FILLED"} for i, o in enumerate(executed, 1)]


class TestRedutaoDeDezParaOito:
    """Carteira real do caso: T0 com 10 ações passa a ter alvo de 8."""

    def setup_method(self):
        self.top = [f"T{i}" for i in range(N_POSITIONS)]   # T0 segue no ranking
        self.held = _held({"T0": 10, "X9": 10})            # X9 saiu do ranking
        self.prices = pd.Series({t: PRICE for t in self.top + ["X9"]})
        self.cash = 500.0                                  # equity 700 -> alvo 8 por ativo

    def test_plano_vende_a_diferenca_sem_comprar_o_ativo_reduzido(self):
        orders, signals = _plan(self.top, self.held, self.prices, self.cash)
        t0_orders = [(o["side"], o["qty"]) for o in orders if o["ticker"] == "T0"]
        assert t0_orders == [("SELL", 2)]
        assert not any(o["side"] == "BUY" and o["ticker"] == "T0" for o in orders)
        s0 = next(s for s in signals if s["ticker"] == "T0")
        assert s0["action"] == "SELL" and s0["target_qty"] == 8

    def test_semana_completa_termina_com_alvo_e_razao_consistente(self):
        orders, signals = _plan(self.top, self.held, self.prices, self.cash)
        cash_after, positions, executed, notes, cancelled = execute_pending_orders(
            orders, _ohlc(self.top + ["X9"]), TRADE, cash=self.cash,
            positions=_positions_from(self.held), seed=7,
        )
        # Estado final igual ao alvo planejado.
        assert positions["T0"]["qty"] == 8
        assert "X9" not in positions
        assert cancelled == []
        assert len(positions) == N_POSITIONS
        assert all(positions[t]["qty"] == 8 for t in self.top)

        # O razão, reconstruído das ordens FILLED (incluindo a abertura), chega ao mesmo estado.
        cash_ledger, positions_ledger, warnings = rebuild_portfolio_from_orders(
            _opening_orders(self.held) + _as_filled(executed),
            capital=self.cash + sum(h["qty"] * PRICE for h in self.held),
        )
        assert {t: p["qty"] for t, p in positions_ledger.items()} == {
            t: p["qty"] for t, p in positions.items()
        }
        assert warnings == []
        assert cash_ledger == pytest.approx(cash_after, abs=1e-6)

class TestSemanasAleatoriasInvariantes:
    """Propriedades que valem para qualquer semana: nada de compra no reduzido,
    nenhum ativo com compra e venda ao mesmo tempo, e execução fecha no alvo."""

    @pytest.mark.parametrize("seed", range(150))
    def test_invariantes_da_semana(self, seed):
        rng = random.Random(seed)
        univ = [f"U{i}" for i in range(20)]
        prices = pd.Series({t: round(rng.uniform(2.0, 60.0), 2) for t in univ})
        held_t = rng.sample(univ, rng.randint(1, 12))
        held = [{"ticker": t, "qty": rng.randint(1, 30), "avg_price": prices[t]} for t in held_t]
        cash = round(rng.uniform(0.0, 3000.0), 2)
        top = rng.sample(univ, N_POSITIONS)
        try:
            orders, signals = _plan(top, held, prices, cash)
        except ValueError:
            pytest.skip("entrada inválida para o dimensionamento")

        cur = {h["ticker"]: h["qty"] for h in held}
        by_ticker = {}
        for o in orders:
            by_ticker.setdefault(o["ticker"], set()).add(o["side"])
        assert all(len(sides) == 1 for sides in by_ticker.values()), "compra e venda no mesmo ativo"

        for t, c in cur.items():
            buys = [o for o in orders if o["ticker"] == t and o["side"] == "BUY"]
            tgt = next((s["target_qty"] for s in signals if s["ticker"] == t), 0)
            if tgt < c:
                assert not buys, f"{t} reduzido de {c} para {tgt} não pode ter compra"

        cash_after, positions, executed, _, cancelled = execute_pending_orders(
            orders, _prices_df(prices, univ),
            TRADE, cash=cash, positions=_positions_from(held), seed=seed,
        )
        assert cash_after >= -1e-6
        assert len(positions) <= N_POSITIONS
        if not cancelled:
            for s in signals:
                if s["target_qty"] > 0 and s["ticker"] in top:
                    assert positions.get(s["ticker"], {}).get("qty", 0) == s["target_qty"]


def _prices_df(prices, univ):
    return pd.DataFrame([
        {"ticker": t, "o": float(prices[t]), "h": float(prices[t]),
         "l": float(prices[t]), "c": float(prices[t])}
        for t in univ
    ])
