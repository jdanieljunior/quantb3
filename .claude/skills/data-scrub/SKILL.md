---
name: data-scrub
description: Audita um CSV de cotações da B3 (formato Data,ticker,O,H,L,C,V) quanto a barras faltantes, calendário de pregões, saltos de preço, eventos corporativos, duplicatas e viés de sobrevivência. Use antes de rodar qualquer backtest com dado novo.
---

# Data Scrub (B3)

Adaptado da skill de cripto do projeto (licença MIT, ver `quant-LICENSE.txt`). Dado ruim gera backtest mentiroso. Antes de qualquer estratégia rodar em dado novo, audite.

## Pergunte

- Caminho do arquivo e versão (data da última linha e data da extração)
- Frequência: diária (padrão do projeto), com pregões da B3
- Fuso: America/Sao_Paulo, apenas para exibição. Índice de datas sem hora
- Período esperado e lista de tickers do universo
- Fonte e vintage de ajuste (Yahoo `.SA` ou base oficial). Duas vintages diferentes não podem ser emendadas sem checagem

## Checagens — todas precisam passar

### 1. Esquema
- Colunas: `Data, ticker, O, H, L, C, V` (o projeto usa `Data`, não `timestamp`). Tipos: data, texto, números.
- Ticker com sufixo `.SA`. Índice `^BVSP` tratado à parte.

### 2. Integridade de data
- Sem duplicata de (Data, ticker)
- Cada data é pregão da B3 (`src/jobs/trading_calendar.py`): sem sábado, domingo, feriado nacional, 24/12 e 31/12 (vésperas, sem sessão)
- Pregão útil sem dado: liste. Não assuma que é feriado sem conferir o calendário
- Dia com dado em data que não é pregão: liste (ex.: divergência de calendário)

### 3. Integridade da barra
- `L <= O <= H` e `L <= C <= H` em todas as barras
- `V >= 0`, sem nulos
- Barra com `V = 0` e OHLC iguais: dado sintético ou pregão sem negócio. Sinalize

### 4. Saltos e série quebrada
- Variação diária acima de 40% (limiar do projeto, `src/data/quality.py`). Para cada salto, verifique:
  - Razão próxima de inteiro (1/2, 1/4, 1/10, 4, 10...) dentro de 3%: possível desdobramento ou grupamento não ajustado. Trate como BLOCK até confirmar.
  - Sem razão inteira: evento real ou emenda de códigos. Confirme em fonte documentada. Exemplo do projeto: 26/10/2026, colapso de mercado com reeleição e circuit breaker, 12 ações com queda acima de 40% no mesmo dia, documentado e mantido.
- Quebra de série de ticker (caso RAIZ4 em 2026, HAPV3 e NATU3 com saltos no histórico): exclua do universo e documente.

### 5. Eventos corporativos
- Proventos e desdobramentos ajustados? Compare duas vintages: diferenças constantes por ticker indicam só ajuste diferente. Diferenças que mudam com o tempo indicam problema.
- Troca de código (ex.: emenda de duas classes) e deslistagem: o histórico cobre o período inteiro?

### 6. Viés de sobrevivência
- Universo do IBRX por data ou lista de hoje? Lista de hoje é viés. Tickers que existiram e saíram precisam estar no histórico, ou o viés é declarado.
- Ticker presente na base anterior e ausente na nova (ex.: HYPE3 no caso do projeto): registre o motivo.

### 7. Cobertura
- Número de tickers por data: queda abrupta? Corte de liquidez causal (P10 transversal) é aplicado depois, não aqui.
- Séries com menos de 70% de observações (`MIN_OBS_PCT` do projeto) ficam fora.

## Modelo de código

```python
import pandas as pd

def scrub(df: pd.DataFrame) -> dict:
    d = df.copy()
    d["Data"] = pd.to_datetime(d["Data"])
    issues = {}
    issues["duplicatas"] = int(d.duplicated(["Data", "ticker"]).sum())
    issues["ohlc_inconsistente"] = int(((d.L > d.O) | (d.L > d.C) | (d.H < d.O) | (d.H < d.C) | (d.L > d.H)).sum())
    issues["volume_negativo"] = int((d.V < 0).sum())
    issues["nulos"] = int(d[["Data", "ticker", "O", "H", "L", "C", "V"]].isna().sum().sum())
    issues["barras_sinteticas"] = int(((d.V == 0) & (d.O == d.C)).sum())
    r = d.sort_values(["ticker", "Data"]).groupby("ticker")["C"].pct_change().abs()
    issues["saltos_acima_40pct"] = int((r > 0.40).sum())
    return issues
```

## Formato de saída

Tabela markdown com colunas Checagem / Resultado / Severidade / Correção.

Severidade:
- **BLOCK**: não rode backtest até corrigir
- **WARN**: reconheça e documente
- **OK**: passou

Termine com uma frase: `pronto para backtest` ou `correções necessárias`.
