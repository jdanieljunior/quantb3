# Resultado: estratégias alternativas vs BOVA11

Data: 13/12/2026. Pré-registro: `docs/PREREGISTRO_ESTRATEGIAS_ALTERNATIVAS_2026-12-13.md` (escrito e publicado antes da execução). Código: `scripts/run_estrategias_alternativas.py`, testes em `tests/test_estrategias_alternativas.py`. Dados: `/mnt/project-files/CockpitB3/dados_novos/cotacoes_ate_2026-12-13.csv`. Tabelas: `/mnt/project-files/CockpitB3/estrategias/`.

## Veredito

**Pela regra escrita, três das quatro candidatas passam: C1 (baixa volatilidade), C3 (baixo beta) e C4 (defensiva com CDI). A C2 (momentum 12-1) não passa.**

Mas o resultado não é um sinal de alpha robusto. Os três aprovados ganham do BOVA11 no holdout em grande parte por causa da queda de 26/10/2026. Sem essa janela, as quatro ficam atrás do BOVA11. Os detalhes estão abaixo. Recomendo não tratar nenhuma candidata como estratégia. O máximo que se justifica é um paper trading de proteção em crise, com expectativa de perder em alta.

## Holdout inteiro (sinais de 01/07/2025 a 07/12/2026), custo base

Critério 1: retorno > BOVA11. Critério 2: drawdown menor. Critério 3: retorno com custo 2x > BOVA11. Critério 4: bate o BOVA11 em pelo menos 3 de 4 anos-calendário de sinais.

| Candidata | Retorno líquido | BOVA11 | Máx. drawdown | DD BOVA11 | Custo 2x | Anos que batem BOVA11 | Veredito |
|---|---|---|---|---|---|---|---|
| C1 baixa vol | +23,2% | +20,5% | -11,7% | -20,5% | +22,8% | 3 de 4 | **passa** |
| C2 mom 12-1 | +14,5% | +20,5% | -18,0% | -20,5% | +13,5% | 3 de 4 | não passa (critérios 1 e 3) |
| C3 baixo beta | +26,9% | +20,5% | -15,0% | -20,5% | +26,5% | 3 de 4 | **passa** |
| C4 defensiva CDI | +21,5% | +20,5% | -11,7% | -20,5% | +20,8% | 3 de 4 | **passa** (margem de 0,3 p.p. no custo 2x) |

Anos (retorno líquido contra BOVA11): C1, C3 e C4 batem em 2023, 2024 e 2026 e perdem em 2025 (C1 +22,9%, C3 +17,8%, C4 +9,5%, contra +36,0% do BOVA11). C2 bate em 2023, 2024 e 2026 e perde em 2025 (+20,4%). Ou seja, o único ano ruim para todas é o de alta forte do BOVA11.

## O que explica a aprovação

| Recorte | C1 | C3 | C4 | C2 | BOVA11 |
|---|---|---|---|---|---|
| Holdout sem a janela 26-30/10 | +37,7% | +28,6% | +29,4% | +39,1% | +50,3% |
| Janela 26-30/10 isolada | -10,5% | -1,3% | -6,1% | -17,6% | -19,8% |
| Desenvolvimento 2023-01 a 2025-06 | +46,7% | +56,8% | +22,5% | +69,5% | +28,3% |

- Sem a janela de 26/10, as três candidatas aprovadas ficam atrás do BOVA11 por 13 a 22 p.p. Com a janela, elas ganham. A janela tem peso decisivo.
- Na janela, a carteira C1 perdeu -10,5% contra -19,8% do BOVA11. Ou seja, funcionou como proteção em uma queda forte. A C3 perdeu só -1,3%.
- No desenvolvimento (2023 a jun/2025), C2 (+69,5%), C3 (+56,8%) e C1 (+46,7%) batem o BOVA11 (+28,3%). C4 fica atrás (+22,5%). Ou seja, o perfil defensivo rende mais que o índice em períodos sem alta forte, e perde quando o índice dispara.
- Em 2025, quando o BOVA11 subiu +36%, os três aprovados não acompanharam. Esse ano é o principal contraexemplo.

## Alertas

- **Holdout não é virgem.** Ele já foi usado nas rodadas do LightGBM e do baseline. Os parâmetros destas quatro candidatas são padrões da literatura, sem ajuste. Ainda assim, o veredito é menos forte do que teria sido com dados futuros.
- **Quatro candidatas, sem correção para múltiplas comparações.** C1, C3 e C4 são quase a mesma aposta (ações de baixo risco, com carteiras idênticas em vários sinais). Não são três testes independentes.
- **Um único evento.** Quase todo o ganho dos aprovados vem de uma queda de 26/10/2026 (evento de reeleição e circuit breaker, registrado em memória). Um episódio não estabelece uma propriedade da estratégia.
- **Dados da janela.** Doze ações caíram mais de 40% em 26/10 e seguem não verificadas. Nenhuma delas estava nas carteiras de C1, C2, C3 ou C4 no sinal de 19/10. Então essa dúvida não altera os resultados das candidatas. Ela continua relevante para a janela de estresse do LightGBM.
- **CDI fixo** em 14,5% a.a. A C4 depende dessa taxa na janela de risk-off. Uma taxa real diferente mudaria a C4 pouco, mas não foi testado.
- **Turnover baixo** (cerca de 3% por rebalanceamento semanal para C1 e C3, e cerca de 5% para C4). Os custos não são o problema dessas candidatas.
- **Fundamentos não testados.** "Qualidade" não entrou, porque o projeto não tem balanço point-in-time.

## Próximo passo sugerido

Se você quiser seguir: um paper trading de C4 (ou C1) com a regra fixa, sem ajuste, rodando a partir de agora e avaliado contra BOVA11 por pelo menos 6 meses, com alerta se o retorno ficar abaixo do BOVA11 em alta. Antes disso, convém decidir se a meta é proteção em crise ou retorno acima do índice, porque as duas coisas levam a carteiras diferentes.
