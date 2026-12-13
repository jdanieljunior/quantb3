# Resultado do adendo: dados até 11/12/2026 e janela de estresse de 26/10/2026

Data: 13/12/2026. Regras escritas antes em `docs/ADENDO_PREREGISTRO_DADOS_NOVOS_2026-12-13.md`. Código: `scripts/run_adendo_pregao_limpo.py`. Dados: `/mnt/project-files/CockpitB3/dados_novos/cotacoes_ate_2026-12-13.csv` (Yahoo Finance, ajustado, desde 03/01/2022; sem RAIZ4, HAPV3 e NATU3). Resumo: `/mnt/project-files/CockpitB3/dados_novos/adendo_resumo.csv`.

## Veredito

**Nenhuma das carteiras passa a regra.** A candidata primária (LGBM purgado, 8 posições, peso igual) falha nas três condições no holdout estendido, com e sem a janela de 26/10. Nos dados novos (03/08 a 07/12/2026) ela bate o BOVA11 em retorno, mas tem drawdown maior, então também não passa.

## Holdout estendido (01/07/2025 a 07/12/2026), custo base

| Carteira | Com janela 26-30/10 (veredito) | Sem janela (informativo) |
|---|---|---|
| LGBM purgado 8 igual: retorno líquido | -12,9% | +18,5% |
| BOVA11: retorno | +20,5% | +50,3% |
| LGBM: máx. drawdown | -31,0% | -28,6% |
| BOVA11: máx. drawdown | -20,5% | -15,6% |
| LGBM com custo 2x | -17,8% | +12,0% |
| Condições atendidas | 0 de 3 | 0 de 3 |

Baseline `rank(mom_63) + rank(-vol_21)`, 8 igual, não pré-registrado como primário: com janela, +12,5% contra +20,5% do BOVA11, drawdown -26,3% contra -20,5%. Sem janela, +34,8% contra +50,3%, drawdown -16,9% contra -15,6%. Não passa nas condições.

## Dados novos (sinais de 03/08/2026 em diante, 18 períodos)

| Carteira | Retorno líquido | BOVA11 | Máx. drawdown | BOVA11 DD | Custo 2x |
|---|---|---|---|---|---|
| LGBM purgado 8 igual (primária) | -5,5% | -7,3% | -31,0% | -20,5% | -7,1% |
| Baseline mom63+(-vol21) 8 igual | -15,1% | -7,3% | -26,3% | -20,5% | — |

A primária bate o BOVA11 em retorno nesse trecho (condição 1 atendida, e a condição 3 também, por pouco), mas o drawdown é bem maior (condição 2 falha). Período curto, 18 semanas, não permite conclusão.

## Janela de estresse (26/10/2026)

Períodos que tocam a janela (custo base):
- 20/10 a 27/10: LGBM -22,3%, BOVA11 -14,7%.
- 27/10 a 04/11: LGBM -5,4%, BOVA11 -6,0%.

Na janela, a candidata perdeu mais que o BOVA11, o que pesa contra o modelo nas condições de estresse.

## Premissas e alertas

- **Quedas de 40% ou mais em 26/10:** 12 ações caíram mais de 40% no dia (ex.: SIMH3 -65%, ECOR3 -61%, MGLU3 -58%, VAMO3 -57%). Isso passa do limiar de quarentena da coleta (salto diário acima de 40%). Foram mantidas, conforme instrução do usuário para o evento real. Não foram verificadas uma a uma. Se algum desses valores for erro de dado, o resultado da janela muda.
- **Fonte diferente:** o Yahoo dá preços ajustados que diferem do CSV original. Na sobreposição de 2022 a 08/2026, a mediana de diferença no fechamento é de 0,4%, com p99 de 0,75% e um caso extremo em ORVR3 (diferença de até 75%, não investigado). Por isso os números do holdout não são diretamente comparáveis com os do PR #11 (que dava 9,0% para a mesma candidata). Essa diferença é de fonte e não de metodologia.
- **Exclusões:** RAIZ4 (sem cotação) e HAPV3 e NATU3 (saltos da quarentena, não revisados). Universo de 85 ações.
- **Sem janela** é uma exclusão feita depois de ver o evento. É informativa, não serve como veredito.
- **CDI:** taxa fixa de 14,5% a.a. (sem série do BCB).
- **Dados** terminam no último pregão do arquivo, 11/12/2026.
