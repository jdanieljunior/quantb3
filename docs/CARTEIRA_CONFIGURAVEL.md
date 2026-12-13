# Carteira enxuta configurável (Pregão Limpo, Fase 3)

## Flags

| Variável de ambiente | Padrão | Valores | Efeito |
|---|---|---|---|
| `N_POSITIONS` | `8` | inteiro ≥ 1 | Número de posições na carteira de produção. |
| `PORTFOLIO_BAND` | `4` | inteiro ≥ 0 | Banda de troca: um nome da carteira só sai se cair para o posto `N + banda`. `0` = top-N puro. Também define `STICKY_BUFFER`. |
| `PORTFOLIO_WEIGHTING` | `equal` | `equal`, `inv_vol` | `equal`: cada posição recebe `equity / N`. `inv_vol`: peso ∝ 1/volatilidade (desvio dos retornos diários de 21 pregões, mesma definição de `vol_21`). |

Valores inválidos falham na importação de `config/settings.py`. Com as variáveis ausentes, o comportamento é idêntico ao de produção antes desta mudança.

Onde são usadas:
- `src/model/train_predict.py` (banda, via `STICKY_BUFFER`) e `src/jobs/monday.py` (N e peso).
- `src/model/ranking.py`: `build_target_portfolio(..., weighting, volatility)` e `prepare_weekly_orders(..., weighting, volatility)`. O padrão de ambos é `equal`, sem alterar o cálculo anterior.
- `src/backtest/walkforward.py`: `select_portfolio` e `build_weights` já recebem `n`, `band` e `weighting` explícitos, para o backtest.

## Medição (turnover e custo, não retorno)

Script: `scripts/medir_carteira_configs.py`. Usa o score LGBM purgado, custos base e 2x, e a janela completa (2022 a 13/12/2026, 203 períodos) e o holdout (a partir de 07/2025, 74 períodos). Grade completa: `/mnt/project-files/CockpitB3/carteira_configuravel/turnover_custo_configs_2026-12-13.csv`.

Turnover médio é o lado único por semana: metade da soma de |Δpeso|, como em `metrics()`.

| Banda | N | Peso | Turnover completo | Turnover holdout | Custo médio/semana (base) | Retorno líquido completo | Retorno líquido holdout |
|---|---|---|---|---|---|---|---|
| 4 | 8 | equal (produção) | 0,571 | 0,490 | 0,09% | +18,4% | -12,9% |
| 0 | 8 | equal | 0,648 | 0,564 | 0,10% | +20,3% | -6,4% |
| 8 | 8 | equal | 0,509 | 0,431 | 0,08% | +35,2% | -4,4% |
| 4 | 15 | equal | 0,533 | 0,482 | 0,09% | +39,6% | +3,7% |
| 4 | 20 | equal | 0,486 | 0,443 | 0,08% | +48,4% | +11,5% |
| 4 | 8 | inv_vol | 0,622 | 0,543 | 0,10% | +26,2% | -5,9% |
| 4 | 15 | inv_vol | 0,580 | 0,534 | 0,09% | +44,8% | +8,0% |

## Leitura

- A banda reduz rotação de forma monotônica: com N=8 e peso igual, vai de 0,648 (banda 0) para 0,571 (banda 4) e 0,509 (banda 8).
- Mais posições também reduzem rotação. Com N=20, banda 4, o turnover cai para 0,486.
- Custo por semana fica perto de 0,1% no caso base. Dobrar o custo muda pouco o retorno. O custo não é o que limita a estratégia.
- Os retornos líquidos variam muito entre configurações. Com 74 períodos de holdout e sem correção para múltiplas comparações, essas diferenças são ruído. Não tratar nenhuma configuração como vantagem.
- Pelo backtest purgado, a estratégia continua sem alpha robusto contra BOVA11 (ver `docs/RESULTADO_BACKTEST_PREGAO_LIMPO_2026-12-13.md`). Esta mudança só dá controle sobre rotação e tamanho da carteira.

## Fora de escopo

Dashboard, coleta/calendário e arquivos de auditoria ou migração não foram alterados.
