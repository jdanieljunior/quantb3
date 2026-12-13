# QUANTB3 — Memorial de Handoff para Outra IA

**Atualizado em:** 13/12/2026  
**Objetivo:** permitir que outra IA retome o desenvolvimento com contexto verificável, sem presumir que esta conversa ou a versão de produção estejam disponíveis.

## 1. Instrução inicial para a próxima IA

Leia primeiro, nesta ordem:

1. `docs/MEMORIAIS_DESCRITIVOS.md` — visão atual e ressalvas.
2. O README e os arquivos de código deste repositório.
3. `resultados/auditoria_quantb3/20261122_221653/relatorio.md` e `lacunas.md` — achados reproduzidos, resultados parciais e dados ausentes.
4. Código deste repositório, comparando-o com a versão/deploy remoto, se houver acesso.

Antes de editar código, confirme se o branch consultado é a fonte de trabalho e se corresponde ao deploy. O relatório de auditoria disponível no workspace local pode não estar neste repositório; não presuma que evidências locais foram publicadas.

## 2. Estado conhecido

- Produto: cockpit de **simulação**, sem integração de execução com corretora.
- Stack documentada: Python 3.11+, Supabase/PostgreSQL, GitHub Actions, Streamlit, Yahoo Finance, LightGBM, Telegram e e-mail.
- Modelo de referência: `LightGBM_Fwd10_Sticky_LiqP10_Realistic` v2.1; capital-base configurado R$ 2.000, até 8 posições, target de 10 pregões, treino mínimo 378 dias, liquidez P10, sticky buffer 4, stop −5%, take 1:2,5.
- Eventos de mercado experimentais estão desativados por padrão. Não habilitar sem base histórica confirmada e comparação walk-forward conforme documentação.
- A auditoria disponível não fechou performance desde o início: existem 45 snapshots de 08/09 a 13/11/2026 e lacunas de razão/dados. Não chamar esse trecho de resultado integral ou auditado.
- Os resultados de backtest da auditoria são diagnósticos retrospectivos com limitações e não aprovam promoção de estratégia.

## 3. Problemas prioritários já reproduzidos

### P0 — Ordens não refletem o diff da carteira

Em `src/model/ranking.py`, reduções podem constar em `sells` e `buys`; a geração prioriza BUY. Reprodução: 10 ações atuais para alvo de 8 emitiu BUY 8, terminando com 18 ações. Além disso, o loop de emissão percorre tickers com scores, então uma posição atual que saia do universo de scores pode não ter SELL.

**Aceite mínimo:** 10→8 gera SELL 2; posição sem score mas fora do alvo gera venda; carteira após preencher ordens a preço constante coincide com alvo; sem venda a descoberto, duplicidade de ordem ou caixa negativo.

### P0 — Stops/takes não comprovados no fluxo

A auditoria encontrou `check_stops_takes` no simulador arquivado, mas não uma chamada correspondente nos jobs avaliados. A função isolada também precisa de política causal para gaps; o preço preenchido no teste ficava fora da barra OHLC.

**Aceite mínimo:** cada gatilho gera no máximo uma ordem; reprocessamento é idempotente; preenchimentos respeitam uma regra documentada para abertura/gap e OHLC; razão e snapshots são consistentes a R$ 0,01.

### P1 — Validação temporal de treino e liquidez

No backtest com painel completo, foram encontrados labels cujo horizonte ainda não havia terminado na data de treino e o P10 de liquidez era global. A auditoria não demonstrou vazamento no job live truncado por data; não misture esses dois contextos.

**Aceite mínimo:** nenhum label de treino termina depois da data do sinal; alterar observações futuras não altera ranking anterior; geração com dados disponíveis naquela data coincide com a rotina live equivalente.

### P1 — Calendário e preço faltante

A auditoria identificou que 24/12 e 31/12/2026 eram tratados como pregões no calendário arquivado. Reconciliação e marcação diária também usam regras diferentes para falta de preço.

**Aceite mínimo:** cobrir calendário B3 oficial, inclusive exceções; pregão sem fechamento não gera ordem ou snapshot incorreto; regra de fallback ou falha é única, explícita e auditável.

## 4. Próximo trabalho recomendado

Faça primeiro a inspeção e reconciliação de dados, sem alterar estratégia:

1. Compare `` com a versão realmente publicada e com workflows/migrações remotos.
2. Solicite/obtenha exportações de `orders`, `signals`, `equity`, `positions` e `prices`, além de confirmação sobre aportes/retiradas. A auditoria preparou `resultados/auditoria_quantb3/20261122_221653/consultas_exportacao.sql`; as consultas não foram executadas.
3. Preserve os dados originais e faça replay separado por versão do código. Não reescreva histórico do banco para acomodar a correção.
4. Implemente correção isolada do diff de carteira e registre invariantes e casos reproduzíveis.
5. Implemente integração de risco e política de execução para gaps em mudança isolada.
6. Corrija metodologia temporal e calendário.
7. Só então avalie se o baseline simples ou LightGBM merece validação prospectiva. Defina critérios e período antes de olhar resultados novos.

## 5. Dados necessários para concluir a auditoria

Se disponível no workspace, consulte `resultados/auditoria_quantb3/20261122_221653/lacunas.md`; esse artefato pode não estar commitado neste repositório. Em resumo:

- Razão integral de ordens com precisão original e estados.
- Snapshots completos de patrimônio/posições e histórico de preços usado em operação.
- Scores e sinais publicados, incluindo horários.
- Confirmação documentada de fluxos externos ou de sua ausência.
- Universo IBRX point-in-time, deslistadas e eventos corporativos.
- Benchmarks na mesma janela e referência CDI verificável, se for publicar comparação.
- Logs e estado de deploy para confirmar recuperação de lotes e diferenças entre snapshot e produção.

Nunca inferir inexistência de operações a partir de logs ausentes ou indisponíveis. Não abrir nem reproduzir tokens/secrets em artefatos de handoff.

## 6. Comandos e caminhos úteis

O diretório de auditoria contém scripts e manifesto local:

```text
resultados/auditoria_quantb3/20261122_221653/
├── relatorio.md
├── lacunas.md
├── manifesto_local.json
├── consultas_exportacao.sql
└── scripts/
    ├── auditar_local.py
    ├── reproduzir_achados.py
    ├── extrair_logs.py
    └── complementar_metricas.py
```

O relatório documenta o comando de reprodução usando `.test-venv`, mas reproduzir scripts não é necessário para apenas continuar a implementação. Não execute testes ou scripts que consultem serviços, alterem banco ou sobrescrevam artefatos sem entender os efeitos e sem solicitação do usuário.

Pontos de entrada da implementação em ``:

- `config/settings.py` — configuração do modelo e integrações.
- `src/model/ranking.py` — carteira-alvo e ordens.
- `src/model/train_predict.py` e `src/features/engineering.py` — treino, ranking e features.
- `src/execution/simulator.py` e `src/execution/ledger.py` — simulação e razão.
- `src/jobs/monday.py`, `tuesday.py`, `wednesday.py`, `daily_prices.py`, `daily_mark_to_market.py` — ciclo operacional.
- `src/jobs/trading_calendar.py` — calendário.
- `sql/` — schema e migrações.
- `dashboard/app.py` — dashboard.

## 7. Como reportar progresso

Para cada alteração, indicar arquivo e comportamento corrigido, evidência anterior, critérios de aceite, verificação executada e limitações restantes. Distinguir explicitamente:

- requisito pretendido;
- código local inspecionado;
- comportamento observado em logs/banco;
- comportamento publicado em produção;
- hipótese ainda não verificada.

Se a próxima IA não tiver acesso ao banco ou GitHub, deve continuar com correções locais reproduzíveis e manter a auditoria remota como pendência, sem alegar conclusão financeira ou operacional.

**Fim do Memorial de Handoff**