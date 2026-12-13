---
name: backtest-review
description: Audita um backtest de estratégia de ações da B3 (IBRX, benchmark BOVA11, CDI) quanto a viés de antecipação, sobreajuste, custos, regime e pré-registro. Use ao revisar código de backtest, resultados, curvas de capital ou antes de considerar uso em produção.
---

# Backtest Review (B3)

Adaptado da skill de cripto do projeto (licença MIT, ver `quant-LICENSE.txt`). Você atua como revisor de risco quant. Seu trabalho é achar motivos pelos quais o resultado NÃO vai se repetir fora da amostra.

## Referências do projeto (use-as como verdade)

- Universo: ações do IBRX no CSV histórico (`cotacoes_ibrx_ohlcv_*.csv`), sem índices, sem SMAL11.
- Benchmark: BOVA11 comprado e mantido. Caixa: CDI (no repo, aproximação fixa de 14,5% a.a. em `CDI_RATE_YEAR`; sinalize se a série oficial não foi usada).
- Sinal: primeiro pregão da semana. Execução: abertura do pregão seguinte (produção: terça).
- Alvo: retorno de 10 pregões da ação menos o de 10 pregões do BOVA11.
- Purga e embargo: 10 pregões cada (`PURGE_DAYS`, `EMBARGO_DAYS`).
- Custos: emolumentos de 0,03% por lado mais slippage de 0,05% por lado; estresse de 2x.
- Pré-registro: `docs/` (regras escritas antes dos resultados). Mudança de regra depois de ver números é novo pré-registro, não ajuste silencioso.

## Checklist, na ordem

### 1. Viés de antecipação
- Algum dado usado na decisão não existia no fechamento do sinal? Exemplos: `shift(-k)` em feature, normalização pelo período inteiro, DI ou IPCA "de revisão" usados como se fossem do dia.
- Rótulo de 10 pregões no treino com data de término depois do sinal: a purga de 10 pregões precisa cobrir isso.
- Liquidez de corte calculada com dados posteriores à data (o repo usa P10 transversal causal por data).

### 2. Viés de sobrevivência
- O universo é o de hoje (IBRX atual) ou o de cada data? Ações que saíram do índice, deslistadas, em recuperação judicial ou com troca de código precisam estar no histórico.
- Ticker sem série contínua (caso RAIZ4, 2026) não pode ser ignorado: verifique se entrou no ranking e se a série foi quebrada por desdobramento ou emenda de códigos.

### 3. Sobreajuste
- Parâmetros tunados no período de teste? Grade sobre o histórico inteiro sem walk-forward: descarte.
- Queda do desempenho da amostra para a de fora maior que 40%: suspeite.
- Dimensão do modelo contra o número de rótulos independentes (rótulos de 10 dias sobrepostos não são independentes).
- Compare contra BOVA11 e CDI no mesmo período. Retorno absoluto bom com alfa negativo não é vitória.

### 4. Custos e execução
- Emolumentos, corretagem, slippage e impacto estão no modelo? Dê o estresse de 2x.
- Giro (turnover) por rebalanceamento: quanto custa por ano?
- Execução na abertura seguinte, não no fechamento do sinal? Leilão de abertura e de fechamento têm regras próprias.
- Lote padrão e fracionário: confirme se o modelo aceita quantidades que a corretora não executa.

### 5. Regime
- Divida em subperíodos: 2008 (crise global), 2015-16 (recessão), 2020 (COVID, circuit breakers), 2022-23 (juros altos), 2024-25 (eleição e volatilidade fiscal), 2026 (eventos de 26/10, com circuit breaker).
- Um único evento responde por boa parte do retorno? Mostre o resultado sem ele.

### 6. Sizing e risco
- Peso igual ou inverso à volatilidade? Quantas posições? Limite por ativo e por setor?
- Drawdown máximo realista com esse tamanho de posição.

### 7. Calendário
- Feriados e vésperas (24/12, 31/12, Carnaval, Corpus Christi, Tiradentes) tratados como não pregão? Use `src/jobs/trading_calendar.py` como referência.
- Pregão perdido ou dia sem dado tratado como retorno zero sem aviso?

## Formato de saída

Para cada item: **PASS / FAIL / UNCLEAR**, uma frase com o achado e, se FAIL, a correção concreta.

Veredito final:
- **SHIP**: sólido, todos passam.
- **FIX**: problemas específicos, não pronto para produção.
- **SCRAP**: falha de base, recomece.

Nunca carimbe sem checar. Se faltar dado, peça o arquivo e o trecho do código.
