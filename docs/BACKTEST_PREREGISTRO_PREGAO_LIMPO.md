# Pré-registro do backtest walk-forward com purga (Operação Pregão Limpo, Fase 2)

Data do pré-registro: 13/12/2026. Escrito **antes** de qualquer resultado do novo backtest. Nada deste documento pode ser alterado depois de ver os números; se algo precisar mudar, a mudança vira um novo pré-registro com data nova.

## Pergunta

O LightGBM Fwd10, treinado sem vazamento de rótulos, bate o BOVA11 em retorno líquido de custos e com drawdown menor em um período que não foi usado para escolher nada?

## Desenho

- **Dados:** `cotacoes_ibrx_ohlcv_completo.csv` (2022-01-03 a 2026-08-04), 87 ações mais BOVA11 como benchmark. Universo: ações do CSV, excluindo índices e SMAL11.
- **Sinais:** primeiro pregão de cada semana (segunda-feira quando há pregão). Decisão com preços até o fechamento do sinal.
- **Execução:** abertura do pregão seguinte ao sinal (a produção executa na terça). Carteira mantida até a execução do próximo sinal.
- **Alvo do modelo:** retorno forward de 10 pregões da ação menos o retorno de 10 pregões do BOVA11 (excesso).
- **Features:** as 18 de `config/settings.py`, sem alteração.
- **Liquidez:** volume médio 21d maior ou igual ao P10 transversal da própria data (filtro causal, `liquidity_threshold_by_date`).
- **Treino:** reajustado a cada sinal com janela expandida. Início mínimo de 378 dias (`TRAIN_MIN_DAYS`).
- **Purga:** para o sinal na data `s`, entram no treino só linhas cujo rótulo termina antes de `s`, com purga de 10 pregões. Como leitura da palavra "embargo", adiciona-se mais 10 pregões de embargo antes do sinal. Cutoff = pregão `s` menos 20 pregões. O teste `tests/test_walkforward_purge.py` verifica esse corte.
- **Hiperparâmetros:** `LGBM_PARAMS` congelados, sem busca.

## Carteiras

- Primária (candidata à regra de sucesso): LGBM purgado, 8 posições, peso igual, banda de troca de 4 (um nome já na carteira só sai se cair para o posto 13 ou abaixo).
- Secundárias, apenas informativas: 8 e 15 e 20 posições, peso igual e peso inverso à volatilidade de 21d; baseline `rank(mom_63) + rank(-vol_21)` sem treino; LGBM sem purga (referência do viés).
- Benchmarks: BOVA11 comprado e mantido; CDI (ver limitação abaixo).

## Custos

- Base: emolumentos de 0,03% por lado, mais slippage de 0,05% por lado (compra e venda).
- Estresse: 2x em tudo (emolumentos e slippage).
- Turnover é calculado pela diferença de pesos a cada rebalanceamento.

## Períodos

- **Desenvolvimento:** sinais de 2023-01 a 2025-06. Usado para diagnóstico, nunca para escolher.
- **Holdout final:** sinais de 2025-07-01 até o último sinal com execução disponível. Não é consultado antes do congelamento acima.

## Regra de sucesso (veredito)

A estratégia **primária** é aprovada se, no holdout, com custos base:

1. retorno líquido total > retorno total do BOVA11 no mesmo período;
2. drawdown máximo, em módulo, menor que o do BOVA11 no mesmo período;
3. retorno líquido com custos 2x ainda maior que o do BOVA11.

Se alguma condição falhar, o veredito é "sem sinal que supere o BOVA11 de forma robusta".

Resultados das carteiras secundárias, do período de desenvolvimento, do IC, dos quintis e do CDI são informativos. Não mudam o veredito.

## Limitações conhecidas

- **CDI:** a API do BCB não estava acessível no ambiente de execução. Usa-se uma taxa fixa aproximada de 14,5% a.a. e isso é declarado nos resultados. Se o CDI real for trocado depois, o veredito não muda, porque a regra compara com BOVA11.
- **Dados:** o CSV local pode ter eventos societários não ajustados (ex.: NATU3 em 02/07/2025 e HAPV3 em 13/11/2025). Não foram verificados.
- **Múltiplas comparações:** o veredito usa uma única candidata primária. As demais são lidas como diagnóstico.
