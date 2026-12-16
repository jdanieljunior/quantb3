"""Diagnóstico somente leitura do universo: séries brutas e ajustadas do Yahoo.

Não acessa o banco. Imprime, por ticker: primeira/última data, presença de
fechamento na data pedida, e os maiores saltos diários (bruto e ajustado).
"""

import sys

import yfinance as yf

DATA_ALVO = "2026-12-14"


def diagnosticar(ticker):
    print(f"=== {ticker}")
    try:
        raw = yf.download(ticker, start="2025-01-01", end="2026-12-17",
                          auto_adjust=False, actions=True, progress=False)
    except Exception as exc:  # noqa: BLE001 - diagnóstico, queremos o erro
        print(f"  erro: {exc}")
        return
    if raw is None or raw.empty:
        print("  SEM DADOS (vazio)")
        return
    if hasattr(raw.columns, "levels"):
        raw.columns = raw.columns.get_level_values(0)
    close = raw["Close"].dropna()
    print(f"  linhas={len(close)} primeira={close.index.min().date()} ultima={close.index.max().date()}")
    alvo = close[close.index.strftime("%Y-%m-%d") == DATA_ALVO]
    print(f"  fechamento em {DATA_ALVO}: {'sim ' + str(round(float(alvo.iloc[0]), 4)) if len(alvo) else 'NÃO'}")
    ratio = close / close.shift(1)
    grandes = ratio[(ratio < 0.6) | (ratio > 1.6)].dropna()
    for dia, r in grandes.items():
        print(f"  salto {dia.date()}: {round(float(close.shift(1).loc[dia]), 4)} -> {round(float(close.loc[dia]), 4)} (r={round(float(r), 4)})")
    divs = raw.get("Stock Splits")
    if divs is not None:
        ev = divs[divs != 0].dropna()
        for dia, v in ev.items():
            print(f"  split/agrupamento {dia.date()}: {v}")
    if "Dividends" in raw.columns:
        d = raw["Dividends"][raw["Dividends"] != 0].dropna()
        print(f"  dividendos registrados: {len(d)}")


if __name__ == "__main__":
    for t in sys.argv[1:]:
        diagnosticar(t)
