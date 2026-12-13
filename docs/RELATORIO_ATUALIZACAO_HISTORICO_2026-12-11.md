# Atualização do histórico oficial até 2026-12-11

## Arquivos
- Entrada nova: `cotacoes_ate_2026-12-13.csv` (sha256 `7fc97187d1c2adaeba89cc38f49dd449099883efaa415dcc0e1ef99aecf060dc`), 107385 linhas
- Base anterior: `cotacoes_ibrx_ohlcv_completo.csv` (sha256 `0432455b342ddcb326a5f13c407ff95747509eb4f8d8eb4ebac828a7d610b290`), 102212 linhas
- Saída: `cotacoes_ibrx_ohlcv_ate_2026-12-11.csv` (sha256 `a10783a5bcecd4c8179a5d45a4059f183709edf00bdc027ca579c6d46dd5332f`), 107385 linhas

## Escopo
- Período: 2022-01-03 a 2026-12-11 (último pregão); 87 tickers
- Exclusões: HAPV3.SA (base) (1146 linhas removidas), NATU3.SA (base) (278 linhas removidas); excluídos pedidos: RAIZ4.SA, HAPV3.SA, NATU3.SA

## Validação de esquema
- OK: colunas, nulos, duplicatas e OHLC consistentes

## Comparação com a base anterior (sobreposição)
- 99642 linhas em comum. Tickers com razão novo/base não constante (dispersão > 0.5%): MOVI3.SA
- Razões medianas diferem do 1 por causa do ajuste de proventos/desdobramentos da vintage nova; a série é a mesma se a razão for constante (retornos iguais).
- Tickers só na base, sem sobreposição (não entram): HYPE3.SA
- Linhas da base não cobertas pelo novo e acrescentadas à saída: 0

## Histórico longo (cruzamento de continuidade)
- 87 tickers com ≥30 dias comuns; correlação mediana dos retornos diários 1.00000; mínima 1.00000
- Abaixo de 0.99: nenhum

## Saltos diários > 40% na saída
| Salto | Status |
|---|---|
| ASAI3.SA 2026-10-26: 13.8000 -> 7.8700 (r=0.5703, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| CEAB3.SA 2026-10-26: 13.8400 -> 7.2700 (r=0.5253, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| CSAN3.SA 2026-10-26: 5.2000 -> 2.7700 (r=0.5327, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| CYRE3.SA 2026-10-26: 35.5700 -> 19.6300 (r=0.5519, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| ECOR3.SA 2026-10-26: 13.1500 -> 5.1900 (r=0.3947, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| EZTC3.SA 2026-10-26: 19.3021 -> 11.1148 (r=0.5758, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| MGLU3.SA 2026-10-26: 12.6900 -> 5.3000 (r=0.4177, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| MOVI3.SA 2026-10-26: 18.6700 -> 7.7500 (r=0.4151, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| MRVE3.SA 2026-10-26: 8.2300 -> 4.7300 (r=0.5747, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| RAPT4.SA 2026-10-26: 8.0600 -> 4.1600 (r=0.5161, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| SIMH3.SA 2026-10-26: 16.6500 -> 5.8500 (r=0.3514, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |
| VAMO3.SA 2026-10-26: 6.4100 -> 2.7700 (r=0.4321, sem fator inteiro) | mantido: colapso de 26/10/2026 (reeleição e circuit breaker da B3), evento real |

## Calendário B3 (src/jobs/trading_calendar.py)
- Datas com dados em dia não útil de pregão: 2023-11-20
- Pregões sem dado no período: 2022-12-30, 2023-12-29

## Veredito
- Gerado com ressalvas: revisar os itens marcados como VERIFICAR, o calendário e a dispersão, se houver.
