# Adendo ao pré-registro: dados até hoje e janela de estresse de 26/10/2026

Data do adendo: 13/12/2026, escrito antes de baixar os dados novos e antes de rodar qualquer número novo. Complementa `docs/BACKTEST_PREREGISTRO_PREGAO_LIMPO.md`, que continua valendo.

## Dados

- Fonte: Yahoo Finance, baixado pelo dispositivo do usuário, com histórico completo desde 2022-01-03 até a data de coleta. O arquivo novo é separado; o CSV original não é alterado.
- Universo: os tickers do CSV original, excluindo `RAIZ4.SA` (sem cotação) e `HAPV3.SA` e `NATU3.SA` (saltos diários acima de 40% já sinalizados na quarentena de 13/12/2026 e ainda não revisados). Exclusões iguais para todas as carteiras.
- A comparação dos números novos usa a mesma regra de custo, execução e purga do pré-registro original.

## Janela de estresse

- Janela: 26/10/2026 a 30/10/2026. O usuário informou que, após a reeleição do presidente, houve colapso do mercado no primeiro pregão e acionamento do circuit breaker da B3. Esse evento não está no CSV original, que termina em 04/08/2026.
- Carteira primária (LGBM purgado, 8 posições, peso igual): calcula-se o holdout estendido com a janela incluída (**veredito**) e sem a janela (**informativo**). Sem a janela = excluir os períodos cuja execução ou próxima execução cai dentro de 26/10 a 30/10.

## Regra de sucesso para o holdout estendido (primária)

O holdout estendido vai de 01/07/2025 até o último sinal com execução disponível. Aprovada se, com custo base:

1. retorno líquido total > retorno total do BOVA11 no mesmo período;
2. drawdown máximo, em módulo, menor que o do BOVA11;
3. retorno líquido com custo 2x ainda maior que o do BOVA11.

Mesmas três condições para as duas versões (com e sem a janela). O veredito oficial usa a versão com a janela.

## Teste do baseline momentum + volatilidade em dados novos

- Carteira: `rank(mom_63) + rank(-vol_21)`, 8 posições, peso igual, sem treino.
- Período de teste: somente sinais de 03/08/2026 em diante, que não foram usados em nenhuma escolha anterior.
- Regra: as mesmas três condições acima, aplicadas a esse período.
- Esta regra é a única sobre o baseline. Ela não substitui o resultado do holdout antigo, que é informativo.

## Limitações

- Não há custo de aluguel nem tributação. CDI continua em taxa fixa de 14,5% a.a. (informativo).
- O veredito depende de um único evento de estresse; por isso os dois resultados (com e sem a janela) são publicados.
