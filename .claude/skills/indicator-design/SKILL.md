---
name: indicator-design
description: Ajuda a transformar uma hipótese discricionária sobre ações da B3 em indicador vetorizado testável, sem olhar para o futuro e com calendário de pregões. Use ao começar de uma ideia de trading e querer testá-la sistematicamente.
---

# Indicator Design (B3)

Adaptado da skill de cripto do projeto (licença MIT, ver `quant-LICENSE.txt`). Ajude a transformar a hipótese em indicador testável.

## Fluxo

### 1. Extrair a hipótese
Pergunte:
- Qual padrão você quer capturar, em uma frase?
- Quando ele está ativo? Em qual regime (juros em queda, dólar, volatilidade do IBOV)?
- Qual retorno esperado quando ele dispara, e em qual horizonte (o projeto usa 10 pregões)?
- Com que frequência ele dispara no histórico?

### 2. Operacionalizar
Converta o texto em quantidades mensuráveis, sempre sobre dados já conhecidos no fechamento do sinal:
- "Volume alto" → `volume_fin_21d > quantil_rolling(volume_fin, 90, janela=252).shift(1)` (volume financeiro, não em ações)
- "Rompimento" → `close > max_rolling(high, N).shift(1)`
- "Sobrevendido" → `rsi(close, 14) < 30` e o RSI anterior também abaixo de 30

Peça limiares concretos. Recuse "forte", "fraco" sem número.

### 3. Implementar, vetorizado, sem laço
```python
import pandas as pd

def indicador(df: pd.DataFrame, janela: int = 21, quantil: float = 0.9) -> pd.Series:
    """Uma linha dizendo o que sai: sinal {-1, 0, 1}, probabilidade [0, 1] ou escore."""
    # pandas puro: sem .apply e sem for sobre barras
    ...
    return sinal
```

Regras:
- Operações pandas puras. Sem `for` sobre barras.
- Retorne `pd.Series` alinhada ao índice (datas de pregão).
- Todo cálculo rolante usado na decisão começa com `.shift(1)`. Para o sinal de segunda-feira, use o fechamento de segunda, mas a execução é a abertura da terça seguinte.
- Universo transversal: normalize por data (rank ou z-score por data) e use apenas ações com liquidez causal naquela data.
- Use o calendário de pregões B3 para janelas. Janela de "21 dias" é 21 pregões, não dias corridos.

### 4. Validar
- O sinal dispara com a frequência esperada?
- Está distribuído pelos regimes ou concentrado em um ano?
- Qual a correlação com fator conhecido (momento 12-1, volatilidade, beta, tamanho)? Se for só fator disfarçado, diga.

Código de sanidade:
```python
print(f"dispara: {sinal.sum()} de {len(sinal)} ({sinal.mean():.2%})")
print(f"por ano: {sinal.groupby(df.index.year).mean()}")
print(f"corr com retorno futuro de 10 pregões: {sinal.corr(retorno_fwd_10)}")
```

### 5. Próximo passo
Passe o sinal para `backtest-review`. Se for usado no backtest walk-forward do projeto, respeite a purga de 10 pregões e o pré-registro em `docs/`.

## Anti-padrões a recusar

- "Usar ML para achar o padrão": não. Operacionalize, teste a borda fora da amostra, só depois pense em modelo.
- "Deixar o algoritmo escolher o limiar": não. Um limiar por hipótese, testado fora da amostra.
- Indicador com mais de 3 parâmetros: peça para simplificar.
- Mais de 4 condições com E: quase garante sobreajuste. Pergunte o que cada condição acrescenta.
- Sinal decidido com fechamento do dia e executado no mesmo fechamento: viés de antecipação.
