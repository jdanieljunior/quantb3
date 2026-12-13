# Pré-registro: estratégias alternativas vs BOVA11 (Pregão Limpo, Fase 3 de pesquisa)

Data do pré-registro: 13/12/2026. Escrito **antes** de rodar qualquer candidata deste desenho. Depois de escrito, nada aqui muda com base nos resultados. Se houver bug no código, a correção é registrada no relatório de resultados como correção, sem alterar parâmetro ou regra.

## Motivo

O LightGBM purgado não superou o BOVA11 no holdout (ver `docs/RESULTADO_BACKTEST_PREREGISTRO_PREGAO_LIMPO_2026-12-13.md` e `docs/RESULTADO_ADENDO_DADOS_NOVOS_2026-12-13.md`). Esta rodada testa estratégias simples, sem treino de modelo, com regras fixas da literatura.

## Aviso sobre o holdout

O período 01/07/2025 a 11/12/2026 **já foi consultado** nas rodadas anteriores (PR #11 e adendo). Ele não é virgem. Por isso:

- os parâmetros abaixo são padrões da literatura, sem busca. Não há nada a escolher no holdout;
- o veredito deste desenho é mais fraco do que seria com holdout novo. Se alguma candidata passar, a conclusão é apenas "candidata para paper trading com dados futuros", não "alpha validado";
- são 4 candidatas e o veredito é por candidata, sem correção para múltiplas comparações. Um aprovado isolado pode ser sorte.

## Dados

- Arquivo: `/mnt/project-files/CockpitB3/dados_novos/cotacoes_ate_2026-12-13.csv` (Yahoo Finance, ajustado, 03/01/2022 a 11/12/2026). É a mesma base do adendo, para comparação direta.
- Universo: ações do CSV, excluindo BOVA11 (benchmark), SMAL11 e `^BVSP`. RAIZ4 fica fora (blacklist). HAPV3 e NATU3 ficam fora, como no adendo.
- Filtro de liquidez: volume médio 21d maior ou igual ao P10 transversal da própria data (`liquidity_threshold_by_date`), igual ao backtest atual.

## Sinais, execução e custos

- Sinal: primeiro pregão de cada semana, com `signal_dates` (mesma regra do backtest). Decisão só com preços até o fechamento do sinal.
- Execução: abertura do pregão seguinte ao sinal. Carteira mantida até a próxima execução. Sem reajuste por drift (igual ao backtest atual).
- Custo base: 0,03% de emolumentos mais 0,05% de slippage por lado, sobre o turnover das ações (`COST_PER_SIDE`). Estresse: 2x.
- Movimentação entre ações e caixa (CDI) não tem custo, só no caso da candidata C4. Essa simplificação vale para todas as carteiras e é declarada.
- CDI: taxa fixa de 14,5% a.a., como antes (a série do BCB não está acessível no ambiente).
- Benchmark: BOVA11 comprado e mantido, abertura a abertura, como no backtest atual.

## Candidatas (no máximo 4, todas com 8 posições, peso igual, banda de troca de 4)

Todas usam dados até o fechamento do sinal. Cada ação é ranqueada no sinal e a carteira escolhe as 8 melhores.

- **C1 – Baixa volatilidade:** score = −desvio-padrão dos retornos diários dos últimos 252 pregões.
- **C2 – Momentum 12-1:** score = fechamento em t−21 dividido pelo fechamento em t−252, menos 1. Exclui o último mês, que costuma reverter.
- **C3 – Baixo beta:** score = −beta dos retornos diários de 252 pregões contra BOVA11 (covariância dividida por variância).
- **C4 – Defensiva com caixa:** igual à C1, mas se o fechamento do BOVA11 no sinal estiver abaixo da média móvel de 200 pregões, a carteira vai a 100% em CDI. Caso contrário, fica 100% na C1.

## Períodos

- **Desenvolvimento (informativo):** sinais de 2023-01 a 2025-06.
- **Holdout (veredito):** sinais de 01/07/2025 até o último sinal com execução disponível. Já consultado (ver aviso).
- **Janela de estresse 26-30/10/2026:** períodos cuja execução toca essa janela (mesmo critério do adendo). Reportada em tabela própria. **Não entra nos critérios de veredito**, mas entra no holdout inteiro (ver critério 1).

## Regra de sucesso (veredito)

Uma candidata é **aprovada** se, no holdout inteiro (com a janela de estresse), com custo base:

1. retorno líquido total > retorno total do BOVA11 no mesmo período;
2. drawdown máximo, em módulo, menor que o do BOVA11 no mesmo período;
3. retorno líquido com custo 2x ainda maior que o do BOVA11;
4. estabilidade: bate o BOVA11 em retorno líquido em pelo menos 3 dos 4 anos-calendário de sinais (2023, 2024, 2025 e 2026 até o fim dos dados).

Se alguma condição falhar, o veredito é "sem sinal robusto para esta candidata". Se nenhuma candidata passar, o veredito é "sem sinal robusto nas estratégias testadas".

Informativos, sem efeito no veredito: holdout sem a janela de estresse, janela de estresse isolada, desenvolvimento, drawdown e volatilidade anualizada, Sharpe contra CDI, turnover.

## Saídas esperadas

- `scripts/run_estrategias_alternativas.py`: gera o resumo e a tabela por período.
- `docs/RESULTADO_ESTRATEGIAS_ALTERNATIVAS_2026-12-13.md`: veredito por candidata, com números e alertas.

## Limitações conhecidas

- Dados Yahoo ajustados diferem um pouco do CSV original (mediana de 0,4% no fechamento). Os números não são diretamente comparáveis com o PR #11.
- Oito dos 12 casos com queda acima de 40% em 26/10 seguem mantidos, não verificados um a um. Eles afetam principalmente a janela de estresse.
- Sem fundamentos (balanço, ROE, dívida): "qualidade" não foi testada, porque o projeto não tem essa base point-in-time.
