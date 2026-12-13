# Resultado do backtest walk-forward com purga (Pregão Limpo, Fase 2)

Data: 13/12/2026. Regra de sucesso e desenho: `docs/BACKTEST_PREREGISTRO_PREGAO_LIMPO.md` (commit anterior a este resultado). Código: `src/backtest/walkforward.py`, `scripts/run_backtest_pregao_limpo.py`. Testes: `tests/test_walkforward_purge.py` e `tests/test_backtest_portfolio.py`.

## Veredito

**Sem sinal que supere o BOVA11 de forma robusta.** A candidata pré-registrada (LGBM purgado, 8 posições, peso igual) falha nas três condições do holdout (sinais de 01/07/2025 a 27/07/2026):

| Condição | Resultado | Situação |
|---|---|---|
| Retorno líquido > BOVA11 | 9,0% contra 30,0% | falhou |
| Drawdown menor que o BOVA11 | -21,5% contra -14,9% | falhou |
| Ainda acima do BOVA11 com custo 2x | 4,5% contra 30,0% | falhou |

O LGBM sem purga mostra 36,8% no holdout, mas isso é o vazamento de rótulos aparecendo como retorno. Não é um resultado válido.

## Holdout (custo base, 1x)

| Carteira | Retorno total | CAGR | Máx. drawdown | Sharpe (vs CDI aprox.) | Turnover por semana |
|---|---|---|---|---|---|
| **LGBM purgado, 8, igual (candidata)** | 9,0% | 8,4% | -21,5% | -0,06 | 47% |
| LGBM purgado, 8, inv-vol | 12,2% | 11,3% | -20,7% | 0,03 | 54% |
| LGBM purgado, 15, igual | 0,9% | 0,8% | -22,4% | -0,43 | 47% |
| LGBM purgado, 20, igual | 2,4% | 2,3% | -21,9% | -0,41 | 45% |
| LGBM sem purga, 8, igual (viés, referência) | 36,8% | 33,9% | -18,2% | 0,71 | 48% |
| Baseline mom63 + (-vol21), 8, igual (não pré-registrada) | 40,7% | 37,4% | -16,3% | 1,14 | 20% |
| **BOVA11 (comprado e mantido)** | 30,0% | — | -14,9% | — | — |
| CDI (taxa fixa aproximada de 14,5% a.a.) | 15,7% | — | — | — | — |

Com custo 2x no holdout, a candidata cai para 4,5%, e a carteira de 8 com inv-vol cai para 6,9%.

## Período completo (2023-01 a 2026-07, custo 1x)

| Carteira | Retorno total | Máx. drawdown |
|---|---|---|
| LGBM purgado, 8, igual | 34,4% | -22,0% |
| LGBM purgado, 20, igual | 37,8% | -21,9% |
| LGBM sem purga, 8 | 208,7% | -18,2% |
| Baseline mom63 + (-vol21), 8 | 75,3% | -16,3% |
| BOVA11 | 66,8% | -14,9% |

No desenvolvimento (2023-01 a 2025-06), a candidata fez 23,3% contra 28,3% do BOVA11. Ela não bate o benchmark nem no período usado para diagnóstico.

## Sinal (IC de Spearman com o excesso de 10 pregões sobre BOVA11, por sinal)

| Modelo | IC médio | t |
|---|---|---|
| LGBM purgado | -0,006 | -0,50 |
| LGBM sem purga | 0,048 | 4,01 |
| Baseline mom63 + (-vol21) | 0,034 | 1,97 |

Isso confirma o relatório de 13/12: o IC do LGBM some quando se purga. O IC do baseline é pequeno, com t próximo de 2 após várias variantes.

## Leitura

- A purga remove a diferença entre o modelo com vazamento e o modelo que se pode usar. Com 10 pregões de purga e 10 de embargo, o LGBM não tem poder preditivo medido.
- O baseline momentum + volatilidade bate o BOVA11 no holdout (40,7% contra 30,0%), mas com drawdown maior (-16,3% contra -14,9%). Ele não foi pré-registrado como candidato. Por isso não vira aprovação. O que se pode dizer é que vale um teste próprio, pré-registrado, com dados novos (após 04/08/2026).
- Turnover alto: a candidata troca cerca de metade da carteira por semana. Com 2x custos o retorno cai pela metade. Antes de qualquer uso real, a banda de troca precisa ser revista.

## Premissas e limitações

- **CDI:** a API do BCB não estava acessível. Usei taxa fixa de 14,5% a.a. Isso só afeta o Sharpe e a linha de CDI, não o veredito, que compara com BOVA11.
- **Execução:** trades na abertura do pregão seguinte ao sinal. Os pesos não são reajustados pelo drift entre rebalanceamentos. A aproximação subestima o custo de manter posições que se valorizaram.
- **Custos:** emolumentos de 0,03% e slippage de 0,05% por lado. Não há custo de aluguel, tributação nem diferença de lote padrão.
- **Dados:** CSV local até 04/08/2026. Não foram verificados eventos societários não ajustados (NATU3 em 02/07/2025 e HAPV3 em 13/11/2025).
- **Universo:** 87 ações do CSV. Não há sobrevivência histórica de tickers fora desse arquivo.
- **Escopo:** o backtest não altera produção, banco nem a carteira real.

## Próximos passos sugeridos (não aplicados)

1. Corrigir o P0 de `ranking.py` (redução de posição vira SELL da diferença) antes de qualquer uso de carteira.
2. Se o objetivo continuar sendo o LGBM, reduzir a rotação (banda maior ou sinal mais lento) e rodar de novo, com pré-registro novo.
3. Testar o baseline mom63 + (-vol21) como estratégia própria, com regra de sucesso escrita antes e dados novos.
