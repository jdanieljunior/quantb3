# Pré-registro: reversão à média de curto prazo vs momentum e BOVA11 (16/12/2026)

Data do pré-registro: 16/12/2026. Escrito **antes** de rodar qualquer candidata deste desenho. Depois de escrito, nada aqui muda com base nos resultados. Se houver bug no código, a correção é registrada no relatório de resultados como correção, sem alterar parâmetro ou regra.

## Motivo

O João pediu para testar reversão à média de curto prazo (comprar queda forte de 2 a 5 dias e vender quando o preço volta à média). A estratégia atual segue tendência (ranking de momentum e LGBM), então as duas são opostas e podem se complementar. Este teste mede o retorno líquido de custos e imposto, a correlação com o momentum e o resultado contra BOVA11 e CDI. Nenhuma ordem real é enviada e a produção não muda.

## Aviso sobre o holdout

O período 01/07/2025 a 11/12/2026 já foi consultado em rodadas anteriores (PR #11, adendo, estratégias alternativas e híbrido). Ele não é virgem. Por isso:

- os parâmetros são padrões da literatura de reversão de curto prazo (RSI de 2 dias e banda de Bollinger de 20 pregões). Não há busca de parâmetros;
- são 2 candidatas e o veredito é por candidata, sem correção para múltiplas comparações;
- se uma candidata passar, a conclusão é apenas "candidata para modo sombra com dados futuros", não "alpha validado".

## Dados

- Arquivo: `/mnt/project-files/CockpitB3/dados_novos/cotacoes_ate_2026-12-13.csv` (Yahoo, ajustado, 03/01/2022 a 11/12/2026). É a mesma base de `scripts/run_estrategias_alternativas.py`, para comparação direta.
- Universo: ações do CSV, excluindo BOVA11 (benchmark), SMAL11 e `^BVSP`. Mesma regra de universo do pré-registro de estratégias alternativas.
- Filtro de liquidez: volume médio 21d maior ou igual ao P10 transversal da própria data (`liquidity_threshold_by_date`).
- Janela curta (2022 a 2026) é limitação conhecida: o CSV longo de 2008 existe, mas aqui a comparação com o momentum usa a mesma base.

## Candidatas (fixas, sem parâmetro escolhido no holdout)

Diário. Sinal no fechamento do pregão t, com dados até t. Execução na abertura de t+1.

- **R1 – RSI(2) de Connors:** RSI de 2 dias (médias simples de ganhos e perdas) menor que 10 gera compra. Saída quando o fechamento passa acima da média móvel de 5 pregões, ou após 10 pregões.
- **R2 – Banda de Bollinger:** fechamento abaixo da banda inferior (média de 20 pregões menos 2 desvios-padrão) gera compra. Saída quando o fechamento volta acima da média de 20 pregões, ou após 10 pregões.

## Regras de carteira

- Até 8 posições, cada uma com 1/8 do patrimônio no momento da entrada. Caixa livre rende CDI.
- Se houver mais sinais de compra do que vagas, entram os de RSI(2) mais baixo (R1) ou de maior desvio abaixo da banda (R2), empate por ordem alfabética.
- Sem stop de perda. Motivo: manter a regra idêntica à da literatura. O drawdown é reportado.
- Sinais de compra não entram em ação já comprada.

## Custos e imposto

- Custo por lado: 0,03% de emolumentos mais 0,05% de slippage sobre o valor negociado (`COST_PER_SIDE`). Estresse: 2x.
- Imposto (base): 15% sobre o lucro líquido realizado do mês em ações, sem compensação entre meses e sem isenção. É conservador. Em capital pequeno a isenção de vendas até R$ 20.000 por mês pode valer, e isso é reportado como sensibilidade informativa.
- Imposto sobre o momentum (comparação): mesma regra de 15% mensal, aplicada à série semanal já existente (`estrategias_retornos_por_periodo.csv`, carteira C2). É uma aproximação, porque a granularidade é semanal.
- BOVA11: 15% mensal, mesma regra, porque ETF não tem isenção.
- CDI: taxa fixa de 14,5% a.a. bruta. Não é descontado imposto de renda de renda fixa. Isso favorece o CDI na comparação e é declarado.

## Períodos

- **Desenvolvimento (informativo):** sinais de 2022-07 a 2025-06.
- **Holdout (veredito):** sinais de 01/07/2025 até o último pregão com execução disponível. Já consultado (ver aviso).
- **Janela de estresse 26-30/10/2026:** períodos cuja execução toca essa janela. Reportada em tabela própria. Entra no holdout inteiro, como nas rodadas anteriores.

## Regra de sucesso (veredito)

Uma candidata é **aprovada** se, no holdout inteiro (com a janela de estresse), com custo base e imposto:

1. retorno líquido total > retorno total do BOVA11 líquido de imposto no mesmo período;
2. drawdown máximo, em módulo, menor que o do BOVA11 no mesmo período;
3. retorno com custo 2x ainda maior que o do BOVA11;
4. estabilidade: bate o BOVA11 em pelo menos 3 dos 4 anos-calendário de sinais (2023, 2024, 2025 e 2026).

Se nenhuma candidata passar, o veredito é "sem sinal robusto para reversão à média nas regras testadas".

Informativos, sem efeito no veredito: holdout sem a janela de estresse, janela de estresse isolada, desenvolvimento, sensibilidade sem imposto, turnover, número médio de posições, exposição média em caixa, e correlação com o momentum (C2) no holdout.

## Saídas esperadas

- `scripts/run_reversao_media.py`: gera o resumo, a tabela diária e a correlação.
- `docs/RESULTADO_REVERSAO_MEDIA_2026-12-16.md`: veredito por candidata, correlação com momentum, números e alertas.

## Limitações conhecidas

- Dados Yahoo ajustados. Sem custo de aluguel de ações (estratégia só comprada).
- Sem fundamentos. O imposto mensal sem compensação é conservador e aproximado para o momentum (semanal).
- O CDI usado é bruto e fixo.
- Reversão de curto prazo é sensível a execução: aqui a ordem sai na abertura seguinte. Preço real pode diferir, e o modo sombra mediria isso.
