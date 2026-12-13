# Pré-registro: modelo híbrido por regime de mercado (13/12/2026)

Data do pré-registro: 13/12/2026. Escrito **antes** de rodar qualquer candidata deste desenho. Depois de escrito, nada aqui muda com base nos resultados. Se houver bug no código, a correção é registrada no relatório de resultados como correção, sem alterar parâmetro ou regra.

## Motivo

Pergunta do usuário: dá para trabalhar com um modelo híbrido que atue de forma diferente em alta, baixa e lateralidade?

Os resultados anteriores (`docs/RESULTADO_ESTRATEGIAS_ALTERNATIVAS_2026-12-13.md`) mostram que as estratégias simples só batem o BOVA11 quando a janela de 26-30/10/2026 entra no período. Este desenho testa se separar o comportamento por regime melhora o resultado sem depender de um único evento.

## Aviso sobre o holdout e a amostra

- O holdout (01/07/2025 a 11/12/2026) **já foi consultado** em três rodadas (PR #11, adendo e estratégias alternativas). Não é virgem.
- A amostra tem poucos ciclos de baixa. O principal caso é o colapso de 26/10/2026. Qualquer regra de regime será calibrada, na prática, por um único evento.
- Por isso os parâmetros abaixo são padrões fixos e simples, sem busca. Não há nada a escolher no holdout.
- São 3 candidatas, com veredito por candidata e sem correção para múltiplas comparações. Um aprovado isolado pode ser sorte.
- Se uma candidata passar, a conclusão é só "candidata para paper trading com dados futuros", não "alpha validado".

## Dados

- Arquivo: `/mnt/project-files/CockpitB3/dados_novos/cotacoes_ate_2026-12-13.csv` (Yahoo, ajustado, 03/01/2022 a 11/12/2026). Mesma base do adendo e das estratégias alternativas.
- Universo: mesmo das estratégias alternativas. Sem RAIZ4 (blacklist), sem BOVA11 como ação, sem SMAL11 e `^BVSP`.
- Filtro de liquidez: volume médio 21d maior ou igual ao P10 transversal da data, como no backtest atual.

## Regime (causal)

Calculado no sinal `s` com o fechamento do BOVA11 até `s` (sem look-ahead). Sem HMM e sem estados ajustados depois dos fatos.

- Média móvel de 200 pregões (MM200) e de 50 pregões (MM50), ambas do BOVA11.
- **Baixa:** fechamento do BOVA11 < MM200.
- **Alta:** fechamento ≥ MM200 e MM50 ≥ 1,03 × MM200.
- **Lateral:** fechamento ≥ MM200 e MM50 < 1,03 × MM200 (acima da média longa, sem tendência clara).

O regime vale do sinal `s` até o próximo sinal. A execução é na abertura seguinte, como nas rodadas anteriores.

## Scores das ações (causais, mesmas definições das estratégias alternativas)

- **Momentum 12-1:** fechamento em t−21 / fechamento em t−252 − 1.
- **Baixa volatilidade:** −desvio-padrão dos retornos diários dos últimos 252 pregões.

## Candidatas (no máximo 3; 8 posições, peso igual, banda de troca de 4; resto em CDI)

- **H1 – Regime puro:** Alta → momentum 12-1 (100% em ações). Lateral → baixa volatilidade (100% em ações). Baixa → 100% em CDI.
- **H2 – Regime com proteção parcial:** Alta → momentum 12-1 (100%). Lateral → baixa volatilidade (100%). Baixa → 50% baixa volatilidade e 50% CDI.
- **H3 – Regime com exposição reduzida na lateralidade:** Alta → momentum 12-1 (100%). Lateral → 50% baixa volatilidade e 50% CDI. Baixa → 100% CDI.

CDI: taxa fixa de 14,5% a.a., como antes (a série do BCB não está acessível no ambiente). Movimentação entre ações e caixa não tem custo, como nas estratégias alternativas. Declarado.

## Sinais, execução e custos

- Sinal: primeiro pregão de cada semana (`signal_dates`). Decisão só com preços até o fechamento do sinal.
- Custo base: 0,03% de emolumentos mais 0,05% de slippage por lado, sobre o turnover das ações. Estresse: 2x.
- Benchmark: BOVA11 comprado e mantido, abertura a abertura.

## Períodos

- **Desenvolvimento (informativo):** sinais de 2023-01 a 2025-06.
- **Holdout (veredito):** sinais de 01/07/2025 até o último sinal com execução disponível.
- **Janela de estresse 26-30/10/2026:** reportada em tabela própria. Entra no holdout inteiro (critério 1).

## Regra de sucesso (veredito)

Uma candidata é **aprovada** se, no holdout inteiro (com a janela de estresse), com custo base:

1. retorno líquido total > retorno total do BOVA11 no mesmo período;
2. drawdown máximo, em módulo, menor que o do BOVA11 no mesmo período;
3. retorno líquido com custo 2x ainda maior que o do BOVA11;
4. estabilidade: bate o BOVA11 em retorno líquido em pelo menos 3 dos 4 anos-calendário de sinais (2023, 2024, 2025 e 2026 até o fim dos dados).

Se alguma condição falhar: "sem sinal robusto para esta candidata". Se nenhuma passar: "sem sinal robusto nos híbridos testados".

Informativos, sem efeito no veredito: holdout sem a janela de estresse, janela de estresse isolada, desenvolvimento, Sharpe contra CDI, turnover, e **contagem de sinais por regime** (quantos pregões de alta, lateral e baixa existem no holdout). A contagem é obrigatória no relatório, porque mostra quão pouco a amostra permite concluir.

## Saídas esperadas

- `scripts/run_hibrido_regime.py`: gera o resumo, a tabela por período e a contagem de regimes.
- `docs/RESULTADO_HIBRIDO_REGIME_2026-12-13.md`: veredito por candidata, com números e alertas.

## Limitações conhecidas

- Dados Yahoo ajustados: mesmas limitações das rodadas anteriores.
- Os 12 casos com queda acima de 40% em 26/10 seguem mantidos, não verificados um a um.
- Sem fundamentos: "qualidade" não foi testada.
- A regra de regime não foi comparada com HMM ou Markov-switching. Ficou como próximo passo se a regra simples passar.
