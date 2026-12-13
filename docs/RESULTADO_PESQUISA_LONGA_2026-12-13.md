# Resultado: pesquisa com histórico longo (2008 a 2026)

Data: 13/12/2026. Pré-registro: `docs/PREREGISTRO_PESQUISA_LONGA_2026-12-13.md` (commitado antes de rodar). Código: `scripts/run_pesquisa_longa.py`. Resumo e retornos mensais: `/mnt/project-files/CockpitB3/pesquisa_longa/`.

## Veredito

**Nenhuma candidata passa como estratégia robusta.** C2 (momentum 12-1, 8 ações, filtro de tendência) cumpre todos os critérios mecânicos pré-registrados, mas não passa no teste de múltiplos testes (Sharpe deflacionado 0,43, abaixo de 0,95) e o universo tem viés de sobrevivência. Trato C2 como uma pista para validar com dados mais limpos, não como alpha.

## Números (custo base, salvo indicação)

Holdout 01/07/2023 a 11/12/2026 (42 rebalanceamentos):

| Carteira | Retorno total | CAGR | Sharpe (excesso sobre CDI) | Máx. drawdown |
|---|---|---|---|---|
| C2 momentum 12-1 | 73,3% | 17,8% | 0,26 | -11,9% |
| C2 com custo 2x | 68,0% | | | |
| C1 baixa vol | 42,2% | 11,0% | -0,08 | -9,3% |
| C3 combinação | 35,1% | 9,4% | -0,16 | -11,9% |
| BOVA11 | 42,5% | 11,1% | -0,04 | -12,1% |
| CDI (aproximação fixa) | 53,4% | 13,6% | | |

Amostra completa 2010 a 2026 (203 rebalanceamentos): C2 625% contra 150% do BOVA11 e 395% do CDI. C1 332%, C3 423%.

Sub-períodos de C2 contra BOVA11: 2010-2014 +37% contra -25% (vence); 2015-2019 +241% contra +129% (vence); 2020-2022 -9% contra -5% (perde); holdout +73% contra +42% (vence). Vence em 3 de 4.

Sem a janela de 26/10/2026, C2 no holdout faz +96% contra +59% do BOVA11.

## Critérios pré-registrados

| Critério | C1 | C2 | C3 |
|---|---|---|---|
| 1. Holdout acima de BOVA11 e CDI | não | sim | não |
| 1b. Amostra completa acima de BOVA11 e CDI | não | sim | sim |
| 2. Custo 2x acima de BOVA11 e CDI no holdout | não | sim | não |
| 3. Sharpe melhor e drawdown até 1,2x o do BOVA11 | não | sim | não |
| 4. Acima do BOVA11 em 3 de 4 sub-períodos | não (2 de 4) | sim | sim |
| 5. Pelo menos 40 rebalanceamentos no holdout | sim | sim | sim |
| **Passa tudo** | não | **sim** | não |

## Múltiplos testes e incerteza (adicionado como verificação, ver nota)

- **Sharpe deflacionado (N = 30 variantes, variância assumida de 0,05² nos Sharpes mensais):** C2 no holdout 0,43; amostra completa 0,28. Abaixo do corte usual de 0,95. Ou seja, o Sharpe observado não se distingue bem do máximo esperado por sorte entre 30 tentativas.
- **Probabilidade de Sharpe positivo (PSR, ex CDI):** 0,69 no holdout e 0,82 na amostra completa.
- **Bootstrap em blocos de 3 meses, C2 menos BOVA11 no holdout:** diferença média de +33 pontos percentuais, IC 95% de -46 a +134, P(diferença > 0) = 0,76. O intervalo inclui perda.

Nota: a checagem de Sharpe deflacionado não estava escrita como critério no pré-registro, apenas a intenção de "corrigir para múltiplos testes". Reporto aqui como falha e não como critério novo para trocar o veredito.

## Limitações que pesam contra o resultado

1. **Viés de sobrevivência forte.** O universo são 87 ações que existem e são líquidas hoje. Momentum tende a escolher ações em alta, e as que quebraram ou saíram do índice não entram. Isso infla C2. Não há base de constituintes históricos acessível.
2. **CDI aproximado.** Médias anuais de memória, não a série SGS 12 do BCB (bloqueada no ambiente). Pode mudar a comparação com CDI em um ou outro ano.
3. **BOVA11 sem custo de corretagem ou impostos.** Favorece o índice, não as carteiras. Impostos e IR sobre ganhos não entram em nenhuma carteira.
4. **Holdout não é virgem.** O período 2023 a 2026 já foi usado para medir o modelo anterior e o replay de sinal. Esta rodada escolheu C1, C2 e C3 antes, mas o contexto já é conhecido.
5. **Amostra de 42 meses no holdout.** Com 42 observações e um único regime de alta, a estimativa é imprecisa.
6. **Janela de 26/10/2026.** Parte do ganho do BOVA11 no holdout está nessa queda. Sem ela, todas as candidatas do holdout melhoram.

## Recomendação

1. Não montar paper trading com C2 como estratégia aprovada.
2. Próximo passo honesto: obter constituintes históricos do IBrX/IBOV por data (ou o universo de liquidez passada) e rodar C2 de novo, sem viés de sobrevivência. Se C2 cair abaixo do BOVA11 nesse teste, encerrar a linha.
3. Enquanto isso, registrar C2 em modo sombra (sem dinheiro): gravar a carteira antes de cada rebalanceamento mensal, com data. Isso gera dado realmente fora da amostra, que é o único que dá para validar.
4. Se o objetivo for proteção em crise (e não retorno acima do BOVA11), a regra de tendência de C1 ou C3 é o candidato, com o mesmo aviso de que o ganho depende de 26/10.

Decisão de objetivo (retorno ou proteção) fica com o João.
