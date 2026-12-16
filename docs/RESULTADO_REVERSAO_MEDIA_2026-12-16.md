# Resultado: reversão à média de curto prazo vs momentum e BOVA11 (16/12/2026)

Pré-registro: `docs/PREREGISTRO_REVERSAO_MEDIA_2026-12-16.md` (commitado antes da rodada). Código: `scripts/run_reversao_media.py`. Base: `dados_novos/cotacoes_ate_2026-12-13.csv` (Yahoo ajustado, 03/01/2022 a 11/12/2026), a mesma base de `run_estrategias_alternativas.py`.

## Veredito

**Sem sinal robusto para reversão à média nas regras testadas.** Nenhuma das duas candidatas passa a regra de sucesso. A reversão de curto prazo perdeu para o BOVA11 no holdout, com e sem imposto, com custo normal e com custo dobrado. A candidata R1 (RSI(2) de Connors) perdeu feio: caiu 52,6% no holdout enquanto o BOVA11 subiu 16,8% líquido de imposto. Não recomendo modo sombra com estas regras.

Como o holdout (01/07/2025 a 11/12/2026) já foi consultado em rodadas anteriores, o resultado não é um teste virgem. Isso só pesaria se a estratégia tivesse passado, e ela não passou.

## Holdout (sinais de 01/07/2025 em diante), custo base

| Série | Retorno | Máx. drawdown |
|---|---|---|
| R1 RSI(2) Connors, com imposto | **-52,6%** | -55,2% |
| R1, sem imposto | -50,5% | -53,4% |
| R1, custo 2x | -58,5% | -60,2% |
| R2 Bollinger 20, com imposto | **-14,0%** | -25,2% |
| R2, sem imposto | -10,0% | -22,8% |
| R2, custo 2x | -17,2% | -27,8% |
| BOVA11 (bruto +19,7%; líquido de IR 15% no fim) | **+16,8%** | -19,2% |
| C2 momentum 12-1, com imposto mensal aproximado | +9,6% | -18,0% |
| C2 momentum 12-1, sem imposto | +19,9% | -18,0% |
| CDI bruto fixo (14,5% a.a.) | +21,6% | 0 |

Critérios de veredito (com janela de estresse, custo base, com imposto):

1. Retorno acima do BOVA11: R1 falha, R2 falha.
2. Drawdown menor que o do BOVA11 (-19,2%): R1 falha (-55,2%), R2 falha (-25,2%).
3. Custo 2x ainda acima do BOVA11: R1 falha, R2 falha.
4. Bater o BOVA11 em pelo menos 3 de 4 anos: R1 bate em 0 de 4, R2 em 1 de 4 (2023, por pouco: +19,9% contra +19,6%).

## Sem a janela de estresse (26-30/10/2026)

Os retornos abaixo encadeiam o período antes de 26/10 com o período depois de 30/10.

- R1: -25,6%. Mesmo sem o crash, a carteira perdeu. Ela vinha caindo desde abril de 2026.
- R2: -2,8%.

Na janela 26-30/10 isolada: R1 -36,3%, R2 -11,5%, BOVA11 -18,0%, C2 -11,8%. O cálculo de volatilidade e Sharpe não é significativo em 5 pregões, então ficou fora da tabela.

## Por ano-calendário (sinal), com imposto

| Ano | R1 | R2 | BOVA11 líq. |
|---|---|---|---|
| 2023 | +6,5% | +19,9% | +19,6% |
| 2024 | -10,7% | -19,8% | -10,1% |
| 2025 | +14,8% | -9,3% | +29,5% |
| 2026 (até 11/12) | -49,7% | +2,0% | +2,5% |

Desenvolvimento (2023-01 a 2025-06): R1 +15,8%, R2 +3,4%, BOVA11 +24,0%.

## O que as operações mostram (holdout)

- R1: 711 operações. Média -0,63% por operação, mediana **+0,58%**, acerto 59%, 3,7 dias em média, exposição média 91% com 7,4 posições.
- R2: 204 operações. Média -0,58%, mediana +0,44%, acerto 51%, 9,3 dias, exposição média 64% com 5,2 posições.

A mediana é positiva, então a reversão ganha em operação típica. O problema é a cauda: operações perdendo 25% a 49% em um dia ou poucos dias, em nomes que continuaram caindo (por exemplo B3SA3, ASAI3, AZZA3, BEEF3 em 22-26/10). A média fica negativa e o custo de 0,16% por operação completa não ajuda.

## Correlação com o momentum (C2) e com o BOVA11

- R1 x C2, períodos semanais do holdout, sem imposto: **0,73**. R2 x C2: **0,65**.
- R1 x BOVA11, retornos diários no holdout: 0,83. R2 x BOVA11: 0,58.

A correlação é alta. Na prática as duas carteiras estão compradas no mesmo mercado de ações, então a reversão não diversifica o momentum neste desenho. A correlação diária com o BOVA11 em R1 é quase de mercado.

## Imposto e isenção

- Imposto base: 15% sobre o lucro realizado do mês, sem compensação entre meses. Em R1 isso soma 0,195 do capital inicial no período inteiro, e em R2 0,155.
- Com o capital de R$ 2.000 do `config/settings.py`, as vendas mensais ficam abaixo de R$ 20.000. Nesse caso vale a isenção de ações e o imposto é zero. O resultado "isenção" é igual ao "sem imposto" em todas as linhas. Se o capital crescer e as vendas passarem de R$ 20.000 por mês, o imposto volta a pesar.
- O momentum usa a mesma regra mensal, aproximada sobre os períodos semanais. O CDI é bruto (sem IR de renda fixa), o que favorece o CDI na comparação.

## Limitações

- Dados Yahoo ajustados, de 2022 a 2026. A série longa de 2008 existe em `pesquisa_longa`, mas não foi usada aqui para manter a comparação direta com a base de estratégias alternativas.
- Sem stop de perda, como definido no pré-registro. Um stop mudaria o resultado, mas seria um parâmetro novo escolhido depois de ver o holdout. Não foi testado.
- Sem custo de aluguel de ações (a estratégia só compra).
- Execução na abertura seguinte ao sinal de fechamento. Na prática, a compra depois de uma queda forte pode sair mais cara.
- Teste de sanidade do simulador: um caso sintético (queda de 20% em um nome e rebote) confirmou que a entrada sai na abertura seguinte e a saída no fechamento acima da média de 5 pregões. Não foi adicionado ao repositório.

## Próximos passos possíveis (decisão do João)

1. Encerrar esta linha. É o que eu recomendo: o resultado é claro e negativo, e a estratégia atual segue sem alpha robusto.
2. Testar uma variante com filtro de tendência (fechamento acima da média de 200 pregões), com pré-registro novo. Precisa de dados futuros, porque o holdout já foi consultado.
3. Rodar a regra no histórico longo de 2008 a 2021 (`pesquisa_longa`) como desenvolvimento, para ver se ela funciona em outros regimes. Isso é pesquisa nova e não toca em produção.
