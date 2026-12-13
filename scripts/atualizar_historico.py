"""Atualiza o histórico oficial de cotações da B3 (formato longo Data,ticker,O,H,L,C,V).

Uso:
    python scripts/atualizar_historico.py --novo <csv_novo> --saida-dir <pasta> \
        [--base <csv_oficial_anterior>] [--longo <prices_yahoo_longo.csv>] \
        [--excluir RAIZ4.SA,HAPV3.SA,NATU3.SA]

O que faz:
  1. Lê o CSV novo (fonte de referência, já na vintage de ajuste mais recente).
  2. Valida o esquema (colunas, nulos, duplicatas, OHLC consistente).
  3. Remove os tickers excluídos (padrão: RAIZ4.SA, HAPV3.SA, NATU3.SA).
  4. Se houver base anterior: compara os dois na sobreposição. Cada ticker
     precisa ter razão novo/base constante (mesma série, só outro ajuste).
     Dados da base que o novo não cobre são acrescentados, multiplicados pela
     razão mediana do ticker. Ticker sem sobreposição não entra.
  5. Se houver histórico longo: correlação dos retornos diários por ticker.
  6. Checa saltos diários > 40% (src.data.quality) e dias fora do calendário B3.
  7. Grava um arquivo NOVO com a data do último pregão no nome e um relatório .md.

O arquivo original nunca é alterado. Se a validação de esquema falhar, nada é gravado.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.quality import find_discontinuities  # noqa: E402
from src.jobs.trading_calendar import is_b3_trading_day  # noqa: E402

COLUNAS = ["Data", "ticker", "O", "H", "L", "C", "V"]
PRECOS = ["O", "H", "L", "C"]
EXCLUIDOS_PADRAO = ("RAIZ4.SA", "HAPV3.SA", "NATU3.SA")
# Saltos reais documentados: mantidos, mas sinalizados no relatório.
EVENTOS_CONHECIDOS = {
    date(2026, 10, 26): "colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real",
}
TOL_RAZAO = 0.005   # dispersão máxima (relativa) da razão novo/base para o ticker ser considerado mesma série
MIN_CORR_LONGO = 0.99


def carregar(caminho: str) -> pd.DataFrame:
    df = pd.read_csv(caminho, parse_dates=["Data"])
    faltam = set(COLUNAS) - set(df.columns)
    if faltam:
        raise ValueError(f"{caminho}: colunas ausentes {sorted(faltam)}")
    df = df[COLUNAS].copy()
    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    return df.sort_values(["ticker", "Data"]).reset_index(drop=True)


def validar(df: pd.DataFrame) -> list[str]:
    erros = []
    nulos = int(df[COLUNAS].isna().sum().sum())
    if nulos:
        erros.append(f"{nulos} valores nulos")
    dup = int(df.duplicated(["Data", "ticker"]).sum())
    if dup:
        erros.append(f"{dup} linhas duplicadas (Data, ticker)")
    if (df[PRECOS] <= 0).any().any():
        erros.append("preço não positivo")
    inconsistente = int(((df.H < df.L) | (df.C > df.H + 1e-9) | (df.C < df.L - 1e-9)).sum())
    if inconsistente:
        erros.append(f"{inconsistente} barras com OHLC inconsistente")
    return erros


def excluir(df: pd.DataFrame, tickers: tuple[str, ...]) -> tuple[pd.DataFrame, dict[str, int]]:
    removidos = {t: int((df.ticker == t).sum()) for t in tickers if (df.ticker == t).any()}
    return df[~df.ticker.isin(tickers)].reset_index(drop=True), removidos


def comparar_base(novo: pd.DataFrame, base: pd.DataFrame) -> dict:
    chave = ["Data", "ticker"]
    m = novo[chave + ["C"]].merge(base[chave + ["C"]], on=chave, suffixes=("_novo", "_base"))
    m["razao"] = m["C_novo"] / m["C_base"]
    linhas = []
    for ticker, g in m.groupby("ticker"):
        med = g["razao"].median()
        linhas.append({
            "ticker": ticker,
            "linhas": len(g),
            "razao_mediana": med,
            "dispersao": float((g["razao"] / med - 1).abs().max()),
        })
    resumo = pd.DataFrame(linhas)
    nao_proporcional = resumo[resumo["dispersao"] > TOL_RAZAO] if not resumo.empty else resumo
    sem_sobreposicao = sorted(set(base.ticker) - set(resumo.get("ticker", [])))
    so_base = base.merge(novo[chave], on=chave, how="left", indicator=True)
    so_base = so_base[so_base["_merge"] == "left_only"]
    return {
        "resumo": resumo,
        "nao_proporcional": nao_proporcional,
        "sem_sobreposicao": sem_sobreposicao,
        "linhas_sobreposicao": len(m),
        "so_base": so_base,
    }


def unir(novo: pd.DataFrame, base: pd.DataFrame, comp: dict) -> pd.DataFrame:
    if base is None:
        return novo
    razao = comp["resumo"].set_index("ticker")["razao_mediana"]
    ok = comp["resumo"].loc[comp["resumo"]["dispersao"] <= TOL_RAZAO, "ticker"]
    extra = base[base.ticker.isin(ok)].copy()
    chave = ["Data", "ticker"]
    extra = extra.merge(novo[chave], on=chave, how="left", indicator=True)
    extra = extra[extra["_merge"] == "left_only"].drop(columns="_merge")
    fator = extra["ticker"].map(razao)
    for c in PRECOS:
        extra[c] = extra[c] * fator
    return pd.concat([novo, extra], ignore_index=True).sort_values(["ticker", "Data"]).reset_index(drop=True)


def comparar_longo(saida: pd.DataFrame, caminho: str) -> pd.DataFrame:
    longo = pd.read_csv(caminho, parse_dates=["date"], usecols=["date", "ticker", "adjclose"])
    longo = longo.rename(columns={"date": "Data"})
    m = saida[["Data", "ticker", "C"]].merge(longo, on=["Data", "ticker"]).sort_values(["ticker", "Data"])
    linhas = []
    for ticker, g in m.groupby("ticker"):
        if len(g) < 30:
            continue
        corr = g["C"].pct_change().corr(g["adjclose"].pct_change())
        linhas.append({"ticker": ticker, "dias_comuns": len(g), "corr_retornos": corr})
    return pd.DataFrame(linhas)


def checar_saltos(df: pd.DataFrame) -> list[tuple[str, str]]:
    d = df[["Data", "ticker", "C"]].rename(columns={"Data": "date", "C": "c"})
    d["date"] = d["date"].dt.date
    saidas = []
    for x in find_discontinuities(d):
        if x.split_factor is not None:
            status = "VERIFICAR: compatível com fator inteiro (possível ajuste não aplicado)"
        elif x.date in EVENTOS_CONHECIDOS:
            status = "mantido: " + EVENTOS_CONHECIDOS[x.date]
        else:
            status = "VERIFICAR: salto sem evento documentado"
        saidas.append((x.describe(), status))
    return saidas


def checar_calendario(df: pd.DataFrame) -> tuple[list[date], list[date]]:
    dias = set(df["Data"].dt.date)
    fora = sorted(d for d in dias if not is_b3_trading_day(d))
    faltam = [d.date() for d in pd.bdate_range(df["Data"].min(), df["Data"].max())
              if is_b3_trading_day(d.date()) and d.date() not in dias]
    return fora, faltam


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def gravar(df: pd.DataFrame, caminho: Path) -> None:
    out = df.copy()
    out["Data"] = out["Data"].dt.strftime("%Y-%m-%d")
    out.to_csv(caminho, index=False)


def relatorio(info: dict) -> str:
    L = []
    a = L.append
    a(f"# Atualização do histórico oficial até {info['ultimo']}\n")
    a("## Arquivos")
    a(f"- Entrada nova: `{info['novo_nome']}` (sha256 `{info['novo_hash']}`), {info['novo_linhas']} linhas")
    if info.get("base_nome"):
        a(f"- Base anterior: `{info['base_nome']}` (sha256 `{info['base_hash']}`), {info['base_linhas']} linhas")
    a(f"- Saída: `{info['saida_nome']}` (sha256 `{info['saida_hash']}`), {info['saida_linhas']} linhas\n")
    a("## Escopo")
    a(f"- Período: {info['inicio']} a {info['ultimo']} (último pregão); {info['n_tickers']} tickers")
    a("- Exclusões: " + (", ".join(f"{t} ({n} linhas removidas)" for t, n in info["excluidos"].items())
                         or "nenhuma linha removida") + f"; excluídos pedidos: {', '.join(info['excluir_pedido'])}\n")
    a("## Validação de esquema")
    a("- " + ("OK: colunas, nulos, duplicatas e OHLC consistentes" if not info["erros"] else "; ".join(info["erros"])) + "\n")
    if info.get("comp"):
        c = info["comp"]
        a("## Comparação com a base anterior (sobreposição)")
        a(f"- {c['linhas_sobreposicao']} linhas em comum. Tickers com razão novo/base não constante "
          f"(dispersão > {TOL_RAZAO:.1%}): " + (", ".join(c["nao_proporcional"]["ticker"]) or "nenhum"))
        a("- Razões medianas diferem do 1 por causa do ajuste de proventos/desdobramentos da vintage nova; "
          "a série é a mesma se a razão for constante (retornos iguais).")
        a("- Tickers só na base, sem sobreposição (não entram): " + (", ".join(c["sem_sobreposicao"]) or "nenhum"))
        a(f"- Linhas da base não cobertas pelo novo e acrescentadas à saída: {info['acrescentadas']}\n")
    if info.get("longo") is not None:
        lg = info["longo"]
        ruins = lg[lg["corr_retornos"] < MIN_CORR_LONGO]
        a("## Histórico longo (cruzamento de continuidade)")
        a(f"- {len(lg)} tickers com ≥30 dias comuns; correlação mediana dos retornos diários "
          f"{lg['corr_retornos'].median():.5f}; mínima {lg['corr_retornos'].min():.5f}")
        a(f"- Abaixo de {MIN_CORR_LONGO}: " + (", ".join(ruins["ticker"]) or "nenhum") + "\n")
    a("## Saltos diários > 40% na saída")
    if not info["saltos"]:
        a("- Nenhum.\n")
    else:
        a("| Salto | Status |")
        a("|---|---|")
        for desc, status in info["saltos"]:
            a(f"| {desc} | {status} |")
        a("")
    a("## Calendário B3 (src/jobs/trading_calendar.py)")
    a("- Datas com dados em dia não útil de pregão: " + (", ".join(map(str, info["fora"])) or "nenhuma"))
    a("- Pregões sem dado no período: " + (", ".join(map(str, info["faltam"])) or "nenhum") + "\n")
    pend = [s for _, s in info["saltos"] if s.startswith("VERIFICAR")]
    a("## Veredito")
    if info["erros"]:
        a("- REPROVADO: corrigir o esquema antes de usar.")
    elif pend or info["faltam"] or info["fora"] or (info.get("comp") is not None and not info["comp"]["nao_proporcional"].empty):
        a("- Gerado com ressalvas: revisar os itens marcados como VERIFICAR, o calendário e a dispersão, se houver.")
    else:
        a("- Aprovado sem ressalvas nas checagens automáticas.")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--novo", required=True, help="CSV novo (Data,ticker,O,H,L,C,V)")
    ap.add_argument("--base", help="CSV oficial anterior, para comparação e continuidade")
    ap.add_argument("--longo", help="prices_yahoo_longo.csv (date,ticker,adjclose,volume), para cruzamento")
    ap.add_argument("--saida-dir", required=True)
    ap.add_argument("--excluir", default=",".join(EXCLUIDOS_PADRAO))
    args = ap.parse_args(argv)

    excluir_pedido = tuple(t.strip().upper() for t in args.excluir.split(",") if t.strip())
    novo_arq = Path(args.novo)
    novo_raw = carregar(args.novo)
    erros = validar(novo_raw)
    novo, excl_novo = excluir(novo_raw, excluir_pedido)
    info = {"novo_nome": novo_arq.name, "novo_hash": sha256(novo_arq), "novo_linhas": len(novo_raw),
            "excluir_pedido": excluir_pedido, "erros": erros, "excluidos": excl_novo, "acrescentadas": 0}
    if erros:
        print("Esquema reprovado:", "; ".join(erros))
        return 2

    base = None
    comp = None
    if args.base:
        base_arq = Path(args.base)
        base_raw = carregar(args.base)
        base, excl_base = excluir(base_raw, excluir_pedido)
        info.update({"base_nome": base_arq.name, "base_hash": sha256(base_arq), "base_linhas": len(base_raw)})
        for t, n in excl_base.items():
            info["excluidos"][t + " (base)"] = n
        comp = comparar_base(novo, base)
        info["comp"] = comp
        info["acrescentadas"] = int(len(unir(novo, base, comp)) - len(novo))

    saida = unir(novo, base, comp) if base is not None else novo
    ultimo = saida["Data"].max().date()
    nome = f"cotacoes_ibrx_ohlcv_ate_{ultimo:%Y-%m-%d}.csv"
    out_dir = Path(args.saida_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saida_csv = out_dir / nome
    if saida_csv.exists():
        print(f"Recusado: {saida_csv} já existe. O histórico versionado não é sobrescrito.")
        return 3
    gravar(saida, saida_csv)
    info.update({
        "ultimo": ultimo, "inicio": saida["Data"].min().date(), "n_tickers": saida["ticker"].nunique(),
        "saida_nome": nome, "saida_hash": sha256(saida_csv), "saida_linhas": len(saida),
        "saltos": checar_saltos(saida), "fora": [], "faltam": [],
    })
    info["fora"], info["faltam"] = checar_calendario(saida)
    if args.longo:
        info["longo"] = comparar_longo(saida, args.longo)
    rel = out_dir / f"relatorio_atualizacao_{ultimo:%Y-%m-%d}.md"
    rel.write_text(relatorio(info), encoding="utf-8")
    print(f"Gravado: {saida_csv} ({len(saida)} linhas, sha256 {info['saida_hash']})")
    print(f"Relatório: {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
