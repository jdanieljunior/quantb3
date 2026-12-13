# Resultado: modelo híbrido por regime (13/12/2026)

Pré-registro: `docs/PREREGISTRO_HIBRIDO_REGIME_2026-12-13.md` (commitado antes da rodada). Código: `scripts/run_hibrido_regime.py`. Dados: `cotacoes_ate_2026-12-13.csv` (84 ações, sinais de 16/01/2023 a 07/12/2026). Sem RAIZ4. Custo base 0,08% por lado; CDI fixo 14,5% a.a.

## Veredito

**Nenhum híbrido passa a regra de sucesso.** Em termos do pré-registro: "sem sinal robusto nos híbridos testados".

- **H1 (regime puro):** holdout 19,5% vs BOVA11 20,5%. Falha no critério 1, apesar de passar em MDD e estabilidade.
- **H2 (proteção parcial na baixa):** holdout 17,7% vs 20,5%. Falha no critério 1, com MDD e estabilidade dentro da regra.
- **H3 (lateral com 50% em caixa):** holdout 21,6% vs 20,5%, MDD -12,2% vs -20,5%, estabilidade 3 de 4 anos. Passa 1, 2 e 4, mas **falha no critério 3**: com custo 2x ficou em 20,4% contra 20,5% do BOVA11. A diferença é de 0,2 ponto percentual, o que é ruído. Não aprovado.

## O que explica o resultado

1. **O ganho vem da queda de 26/10/2026.** Sem a janela 26-30/10, o holdout dá 27-28% nas três carteiras contra 50,3% do BOVA11. Na janela isolada, os híbridos perdem menos (H1 -6,1%, H3 -2,8%, H2 -8,3%) contra -19,8% do BOVA11. É a mesma conclusão das estratégias alternativas: a regra protege na crise, mas não gera retorno acima do índice na alta.
2. **Em 2025, ano de alta do BOVA11 (+36%), os três híbridos perdem.** O regime ficou em "alta" de junho de 2025 a julho de 2026, e a carteira de momentum não acompanhou o índice.
3. **A regra de regime sai tarde e entra tarde.** O BOVA11 ficou abaixo da MM200 de 26/10 a 07/12/2026 (7 sinais seguidos em baixa). Os híbridos ficaram em caixa durante a recuperação posterior, e isso custa retorno.

## Contagem de regimes (amostra pequena)

| Regime | Sinais no total (2023-2026) | Sinais no holdout |
|---|---|---|
| Alta | 107 | 53 |
| Lateral | 53 | 12 |
| Baixa | 44 | 10 |

No holdout, a baixa aparece em 10 semanas, distribuídas em três blocos: agosto de 2026 (3 semanas) e de 26/10 a 07/12/2026 (7 semanas). São dois episódios. Qualquer conclusão sobre "o que fazer na baixa" se apoia em dois casos.

## Tabela principal (custo base, holdout inteiro, com janela 26-30/10)

| Carteira | Retorno líquido | BOVA11 | MDD | MDD BOVA11 | 2x custo | Anos batidos (de 4) |
|---|---|---|---|---|---|---|
| H1 regime puro | 19,5% | 20,5% | -12,7% | -20,5% | 18,1% | 3 (2023, 2024, 2026) |
| H2 proteção parcial | 17,7% | 20,5% | -13,9% | -20,5% | 16,4% | 3 (2023, 2024, 2026) |
| H3 lateral reduzida | 21,6% | 20,5% | -12,2% | -20,5% | 20,4% | 3 (2023, 2024, 2026) |

Os períodos, anos, desenvolvimento e janela isolada estão em `hibrido_resumo.csv` (na pasta de projeto `CockpitB3/hibrido_regime/`).

## Riscos de overfitting (honestos)

- O holdout já foi consultado em três rodadas. Qualquer regra escolhida agora usa o mesmo período.
- Três candidatas e nenhuma correção para múltiplas comparações.
- A regra de regime (MM200, MM50, gap de 3%) foi fixada antes de rodar, mas é escolha de quem a escreveu. Mudar qualquer limiar faria o resultado oscilar, e não foi testada essa sensibilidade. Se for testada, precisa ser como análise, não como seleção.
- Dez sinais de baixa no holdout são poucos para avaliar uma regra de proteção.

## Próximo passo sugerido

Não há base para paper trading desta família. Se houver interesse em continuar, o caminho mais limpo é esperar dados novos (sinais posteriores a 11/12/2026) para validar H3 fora da amostra, sem alterar nenhum parâmetro. Uma alternativa é testar um HMM de 3 estados como análise exploratória, deixando claro que não é validação.
