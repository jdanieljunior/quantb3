# Pré-registro: pesquisa com histórico longo (2008 a 2026) para bater CDI e BOVA11

Data do pré-registro: 13/12/2026. Escrito **antes** de rodar qualquer candidata com este histórico.
Código: `scripts/run_pesquisa_longa.py`. Dados: `/mnt/project-files/CockpitB3/pesquisa_longa/prices_yahoo_longo_2026-12-13.csv` (Yahoo Finance, ajustado, 2008-01-02 a 11/12/2026).

## Objetivo

Testar se alguma estratégia long-only de ações da B3 supera o BOVA11 e o CDI de forma robusta, com histórico bem maior que o usado antes (2023 a 2026). Histórico longo dá mais regimes de alta, baixa e lateral.

## Universo e dados

- 87 tickers do universo atual do projeto (mesmo conjunto de `cotacoes_ate_2026-12-13.csv`), mais `^BVSP` e `BOVA11.SA`.
- RAIZ4 excluída (blacklist do projeto).
- **Viés de sobrevivência, não corrigido:** o universo são ações que existem e são líquidas hoje. Isso favorece as estratégias de ações. Um resultado ruim é conclusivo. Um resultado bom precisa de cautela. Não há base de constituintes históricos point-in-time acessível.
- Elegibilidade por data: ação entra no ranking após 252 pregões de histórico e com liquidez mínima (mediana de 63 pregões do volume financeiro ≥ R$ 2 milhões).

## Candidatas (3 estratégias, fixas)

Todas: long-only, carteira de **8 ações de peso igual**, rebalanceamento **mensal** (último pregão do mês), sinal calculado com dados até o fechamento do dia do sinal. Retorno do período: do fechamento do sinal ao fechamento do sinal seguinte.

- **C1 Baixa volatilidade:** 8 ações com menor desvio padrão diário dos últimos 63 pregões.
- **C2 Momentum 12-1 cross-sectional:** 8 ações com maior retorno de t-252 a t-21.
- **C3 Combinação:** 8 ações com maior soma de posições em ranking de momentum 12-1 e ranking de baixa vol 63.

**Filtro de tendência (aplicado a C1, C2 e C3, mesma regra):** se o `^BVSP` fecha abaixo da média de 200 pregões no dia do sinal, a carteira vai para CDI até o próximo sinal. Caso contrário, carteira de ações.

## Benchmarks

- BOVA11.SA (retorno total com ajuste de proventos do Yahoo).
- CDI: **aproximação anual fixa**, valores médios anuais de memória, não de série do BCB (api.bcb.gov.br bloqueada no ambiente). Tabela no código, `CDI_ANUAL`. Isso é uma limitação e deve ser refeito com a série SGS 12 quando possível.

## Custos

- Base: 0,15% por lado sobre o valor negociado (compra e venda). Custo 2x: 0,30% por lado.
- Troca de carteira em CDI também paga custo.

## Períodos

- Amostra completa: 2009-12 a 11/12/2026 (início real do BOVA11 e da janela com 252 pregões de histórico).
- Sub-períodos: 2010-2014, 2015-2019, 2020-2022, 2023-2026.
- **Holdout final:** 01/07/2023 a 11/12/2026. Não usado para escolher nada; as três candidatas já estão fixadas acima.
- **Janela de estresse 26/10/2026** (choque político e circuit breaker): reportada à parte, com e sem ela.

## Critério de sucesso (todas as condições, no holdout e na amostra completa)

1. Retorno líquido de custos acima do BOVA11 **e** acima do CDI.
2. Com custo 2x, ainda acima do BOVA11 e do CDI.
3. Sharpe líquido (excesso sobre CDI) acima do BOVA11 e máximo drawdown menor ou igual a 1,2 vez o do BOVA11.
4. Retorno líquido acima do BOVA11 em pelo menos 3 de 4 sub-períodos.
5. Tamanho da amostra: pelo menos 40 rebalanceamentos no holdout.

## Múltiplos testes

- Número de candidatas testadas neste pré-registro: 3. Número total de variantes já testadas no projeto (documentado em `docs/RESULTADO_*`): pelo menos 30. Sharpe deflacionado (Bailey & López de Prado) será reportado com N = 30.
- Passar em todas as condições com N = 30 é o único caminho para "candidata robusta".

## Regras de parada

- Se nenhuma candidata passar, o veredito é: **não há estratégia aprovada**. Isso é um resultado válido.
- Não alterar parâmetros, universo, custos ou holdout depois de ver o resultado. Qualquer nova variante vira outro pré-registro.
