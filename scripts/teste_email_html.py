"""Envio de teste do HTML de sinais com dados fictícios. Não grava nada e não lê o banco."""

import os
from datetime import date

import pandas as pd

from src.notify.email_reports import signal_report_html
from src.notify.email_sender import build_html_body, send_email

signals = [
    {"ticker": "EXEMPLO3", "action": "BUY", "ref_price": 10.0, "target_qty": 100,
     "stop_price": 9.5, "take_price": 11.25},
    {"ticker": "FICT4", "action": "HOLD", "ref_price": 20.0, "target_qty": 50,
     "stop_price": 19.0, "take_price": 22.5},
    {"ticker": "TESTE11", "action": "OUT", "ref_price": 30.0, "target_qty": 0,
     "stop_price": 28.5, "take_price": 33.75},
]
scores = pd.Series({"EXEMPLO3": 0.42, "FICT4": 0.31, "TESTE11": -0.18})
orders = [{"side": "BUY", "ticker": "EXEMPLO3", "qty": 100, "exec_date": date(2026, 12, 21)}]

html = signal_report_html(
    signal_date=date(2026, 12, 18),
    top_tickers=["EXEMPLO3", "FICT4"],
    scores=scores,
    signals=signals,
    orders=orders,
    current_positions=[],
    equity=10000.0,
    cash=7000.0,
    pos_value=3000.0,
    perf_full={"cagr": 0.12, "sharpe": 1.1, "max_dd": -0.18, "total_return": 0.35},
)
text = "TESTE: e-mail com dados fictícios. Ninguém deve operar com estes números."
ok = send_email(
    "[QuantB3] Teste de layout HTML (dados fictícios)",
    text,
    html,
    to_email=os.environ["EMAIL_TO"],
    raise_on_uncertain=True,
)
assert ok, "envio não confirmado"
print("enviado")
