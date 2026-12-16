"""Consulta somente leitura: posições reconstruídas e ordens pendentes.

Uso: DATABASE_URL=... python scripts/consulta_carteira_readonly.py TICKER [TICKER ...]
Não grava nada no banco: só SELECT via get_orders e get_pending_orders.
"""

import sys

from src.db.repositories import get_orders, get_pending_orders
from src.execution.ledger import rebuild_portfolio_from_orders


def main(tickers):
    orders = get_orders()
    cash, positions, warnings = rebuild_portfolio_from_orders(orders)
    pending = get_pending_orders()

    print(f"Ordens FILLED lidas: {sum(1 for o in orders if o.get('status') == 'FILLED')}")
    print(f"Ordens PENDING: {len(pending)}")
    print(f"Caixa reconstruído: {cash:.2f}")
    print(f"Posições abertas: {sorted(positions)}")
    if warnings:
        print(f"Avisos do razão: {warnings}")
    print("--- Verificação dos tickers pedidos ---")
    for ticker in tickers:
        held = positions.get(ticker)
        pend = [o for o in pending if o.get("ticker") == ticker]
        print(f"{ticker}: posição={held['qty'] if held else 0}, pendentes={len(pend)}")
        for o in pend:
            print(f"   ordem {o.get('id')} {o.get('side')} qty={o.get('qty')} sinal={o.get('signal_date')}")


if __name__ == "__main__":
    main(sys.argv[1:])
