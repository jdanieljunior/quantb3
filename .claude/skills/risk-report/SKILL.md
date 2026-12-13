---
name: risk-report
description: Gera um resumo de risco de uma página para uma série de retornos de carteira de ações da B3, contra BOVA11 e CDI. Use ao analisar saída de backtest ou resultado de paper trading.
---

# Risk Report (B3)

Adaptado da skill de cripto do projeto (licença MIT, ver `quant-LICENSE.txt`). Gere um resumo padronizado de uma página. Peça o local da série (caminho do CSV ou variável Python). Padrão: retornos diários de pregão.

## Premissas B3
- Anualização: 252 pregões (não 365). Use o calendário de pregões do projeto.
- Referências: BOVA11 comprado e mantido (benchmark de alfa) e CDI (caixa). Não use BTC ou SPY.
- Retorno em excesso: retorno da carteira menos CDI no mesmo período. Sharpe é calculado sobre o excesso do CDI.
- Custos já descontados. Diga se a série é bruta ou líquida.

## Métricas

### Retorno
- Retorno total e CAGR
- Distribuição de retornos mensais (média, mediana, desvio)
- Retorno contra BOVA11 e contra CDI no mesmo período

### Risco
- Volatilidade anualizada
- Drawdown máximo (profundidade e duração em pregões)
- Índice de úlcera
- Desvio de perdas (downside)

### Ajustado ao risco
- Sharpe (excesso sobre CDI)
- Sortino
- Calmar (CAGR / drawdown máximo)
- Alfa e beta contra BOVA11 (regressão diária)

### Caudas
- VaR 95% e 99% histórico
- CVaR (perda esperada além do VaR) 95% e 99%
- Razão de caudas
- Assimetria e curtose

### Correlação
- Beta contra BOVA11 e contra o dólar, se a série for exportável
- Correlação móvel de 60 pregões com BOVA11

### Estabilidade
- Taxa de acerto mensal
- Três piores e três melhores meses
- Quantidade de drawdowns acima de 5%, 10% e 20%

## Modelo de código

```python
import numpy as np
import pandas as pd

ANO = 252  # pregões

def risk_report(retornos: pd.Series, cdi_diario: pd.Series, bova: pd.Series) -> dict:
    r = retornos.dropna()
    excesso = r - cdi_diario.reindex(r.index).fillna(0)
    cum = (1 + r).cumprod()
    dd = cum / cum.cummax() - 1
    cagr = cum.iloc[-1] ** (ANO / len(r)) - 1
    perdas = r[r < 0]
    var95 = np.percentile(r, 5)
    return {
        "retorno_total": cum.iloc[-1] - 1,
        "cagr": cagr,
        "vol_anual": r.std() * np.sqrt(ANO),
        "sharpe_excesso_cdi": excesso.mean() / excesso.std() * np.sqrt(ANO),
        "sortino": r.mean() / perdas.std() * np.sqrt(ANO),
        "max_dd": dd.min(),
        "calmar": cagr / abs(dd.min()),
        "var_95": var95,
        "cvar_95": r[r <= var95].mean(),
        "beta_bova11": np.cov(r, bova.reindex(r.index).pct_change().fillna(0))[0, 1] / bova.pct_change().var(),
        "skew": r.skew(),
        "curtose": r.kurtosis(),
        "taxa_acerto": (r > 0).mean(),
    }
```

## Formato de saída

Tabela markdown única, agrupada por Retorno / Risco / Ajustado ao risco / Caudas / Estabilidade. Destaque valores fora da faixa sã:
- Sharpe acima de 3 em carteira de ações: suspeito.
- Drawdown máximo acima de 40%: risco.
- Assimetria abaixo de -1: perdas com cauda pesada.
- Curtose acima de 5: caudas gordas.
- Retorno abaixo do CDI com drawdown maior que o BOVA11: diga isso na primeira linha.
