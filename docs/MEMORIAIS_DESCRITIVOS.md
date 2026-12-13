# QUANTB3 — Memorial Descritivo

**Revisão documental:** 2.0  
**Atualizado em:** 13/12/2026  
**Escopo:** descrição do produto, modelo e operação simulada, com estado e limitações registrados na documentação e no código local disponíveis nesta data.  
**Regra de leitura:** este memorial não certifica o estado de produção, o banco remoto ou qualquer resultado financeiro além das evidências citadas.

## 1. Finalidade e estado do sistema

O QuantB3 é um cockpit quantitativo para geração de sinais, simulação de ordens e acompanhamento de uma carteira do universo IBRX da B3. A aplicação destina-se a **paper trading**: não envia ordens a corretoras e não movimenta capital real.

A arquitetura documentada usa Python, GitHub Actions, Supabase/PostgreSQL e Streamlit Cloud, com dados OHLCV do Yahoo Finance, ranking LightGBM e notificações por Telegram/e-mail. Há também uma camada experimental de eventos de mercado, desligada por padrão.

O workspace contém mais de uma representação do projeto: documentos e fontes de referência na raiz, uma pasta `quantb3/` e um checkout versionado ``. Este memorial descreve o código de `` quando cita implementação concreta, e os documentos de auditoria como evidência diagnóstica. Não foi possível confirmar se esse snapshot corresponde ao deploy remoto atual. A raiz não é um checkout Git; não se atribui aqui um commit atual ao sistema em produção.

## 2. Ciclo operacional pretendido

O ciclo usa pregões da B3, não dias fixos da semana:

| Etapa | Comportamento pretendido |
|---|---|
| Coleta e marcação diária | Atualizar preços e, quando houver fechamento, marcar posições e patrimônio |
| Geração de sinais | No primeiro pregão B3 da semana, formar ranking e criar sinais e ordens pendentes |
| Negociação simulada | No pregão seguinte ao lote de sinais, simular as ordens elegíveis |
| Reconciliação | No pregão seguinte à negociação, reconstruir carteira e equity |

Os workflows também podem ser disparados manualmente. O calendário operacional e a recuperação de lotes são descritos em `docs/MEMORIAIS_DESCRITIVOS.md` e `README.md`. O comportamento agendado efetivamente executado deve ser confirmado nos logs atuais antes de assumir que o ciclo está saudável.

## 3. Modelo e parâmetros de referência

O modelo documentado é `LightGBM_Fwd10_Sticky_LiqP10_Realistic` v2.1. A configuração em `config/settings.py` contém:

| Parâmetro | Referência configurada |
|---|---:|
| Capital inicial | R$ 2.000 |
| Posições-alvo | 8 |
| Target | Retorno futuro de 10 pregões (`fwd_10`) |
| Treino mínimo | 378 dias de calendário, além do mínimo interno de linhas |
| Liquidez | Volume médio de 21 pregões, corte P10 |
| Sticky buffer | 4 nomes além do Top 8 |
| Stop / take | −5% / relação risco-retorno 1:2,5 |
| Slippage de entrada / stop / take | 0,05% / 0,10% / 0,05% |
| Emolumentos | 0,03% por ordem, conforme configuração/documentação |
| Features base | 18 features técnicas e relativas ao benchmark |
| Eventos de mercado | Desativados por padrão (`ENABLE_MARKET_EVENT_FEATURES=false`) |

O ranking é treinado em walk-forward para a data do sinal. O código calcula as features da data atual separadamente porque o painel de treino depende de targets futuros já maturados. A documentação registra filtros de universo e benchmarks como BOVA11, SMAL11 e Ibovespa. Composição histórica point-in-time do IBRX não está disponível no material da auditoria, portanto há risco de viés de sobrevivência nas avaliações retrospectivas.

## 4. Arquitetura e dados

```text
GitHub Actions → jobs Python → Supabase/PostgreSQL → Dashboard Streamlit
                    ├─ Yahoo Finance (OHLCV)
                    ├─ LightGBM (sinais e ranking)
                    ├─ Telegram / e-mail (notificações)
                    └─ simulador e razão de ordens

Telegram → Supabase Edge Function → leitura de dados e respostas
```

As tabelas operacionais documentadas incluem `prices`, `signals`, `orders`, `positions`, `equity`, `notifications` e `runs`, além de eventos de mercado e staging. O razão de ordens `FILLED` é a fonte declarada de verdade para reconstruir caixa e posições; `positions` e `equity` são snapshots derivados. A identidade esperada é `equity = cash + pos_value`.

A coleta faz upsert por data e ticker e tenta corrigir uma janela recente de preços. Há timeout/retry por ticker e limite de novos tickers por execução. Não há versionamento histórico das revisões de preço ajustado do Yahoo Finance.

## 5. Persistência, segurança e integrações

- `DATABASE_URL`, credenciais do Telegram e e-mail devem existir somente em secrets/variáveis de ambiente.
- O dashboard usa autenticação por hash de senha conforme a configuração documentada.
- O bot Telegram é somente leitura e restringe acesso por segredo de webhook e chat permitido, segundo o memorial consolidado.
- Power BI/Excel podem usar uma role PostgreSQL somente leitura, conforme documentação.
- Nunca copiar segredos de `.env`, secrets do Streamlit, logs ou arquivos de configuração para memoriais ou prompts.

## 6. Interface e relatórios

O dashboard Streamlit apresenta sinais, carteira, patrimônio, performance e histórico por ativo. As notificações operacionais são enviadas por e-mail e Telegram. O bot suporta consultas como sinais, posições, carteira, performance, gráfico e ajuda. Estas funções constam da documentação do snapshot; disponibilidade atual deve ser verificada no deploy.

## 7. Evidências e limitações conhecidas

O relatório `resultados/auditoria_quantb3/20261122_221653/relatorio.md` contém diagnósticos reproduzidos no código arquivado e análise de paper trading parcial. Esses dados não constituem avaliação integral desde o início, nem certificação de performance do sistema remoto.

### Achados de implementação reproduzidos

1. **Diferença de posição pode gerar ordem errada:** em `src/model/ranking.py`, uma redução pode aparecer simultaneamente como compra e venda, com precedência da compra na construção do sinal. A reprodução 10→8 gerou BUY 8 e terminou com 18 ações em vez de vender 2.
2. **Saída pode não ser emitida:** a geração percorre tickers presentes no ranking de scores. Uma posição sem score pode ficar sem ordem de venda.
3. **Stop/take não demonstrado no ciclo dos jobs:** existe função de verificação no simulador, mas a auditoria não encontrou chamada a ela nos jobs analisados. A presença de níveis nos registros não comprova execução das proteções.
4. **Execução de stop em gap pode ser impossível:** a função isolada testada preencheu ao nível do stop mesmo quando esse preço ficou acima de toda a barra observada.
5. **Backtest retrospectivo tinha labels futuros no treino:** para 164 sinais reconstruídos, foram achados 771–774 exemplos com label ainda não maturado em cada treino. A auditoria distingue esse painel completo da geração live truncada por data, para a qual não demonstrou acesso futuro.
6. **Filtro de liquidez global no backtest:** o limiar P10 foi calculado sobre o painel completo em vez de apenas informação disponível na data histórica.
7. **Calendário com exceções ausentes:** a auditoria identificou 24 e 31/12/2026 como datas indevidamente tratadas como pregões pelo calendário então arquivado.
8. **Reconciliação e marcação podem divergir:** o job de reconciliação pode recorrer ao pregão anterior e ao custo médio para preço ausente; a marcação diária falha quando falta fechamento.

Estes achados são do código inspecionado na auditoria/snapshot. Não se afirma que correções posteriores estejam ausentes do deploy; a revisão do estado remoto é uma pendência explícita.

### Resultado observado parcial

A auditoria reuniu 45 snapshots entre 08/09 e 13/11/2026: R$ 2.209,05 no primeiro snapshot e R$ 1.941,83 no último (variação de −12,10% entre os pontos disponíveis), com drawdown observado de −34,27% do pico ao fundo. Faltam razão completo, primeira marcação, fluxos externos, preços e scores publicados para reconciliar performance desde o início. Não calcular Sharpe/CAGR desse recorte é apropriado devido à incompletude e às lacunas de pregão.

No backtest diagnóstico da auditoria, a variante LightGBM com labels maduros e liquidez disponível retornou +27,29% na janela ativa, versus +70,24% para BOVA11 sem custos; o IC reconstruído médio foi −0,00105. A comparação ainda contém limitações documentadas (universo, preços ajustados, execução intradiária e seleção de regras). Esses números são diagnósticos retrospectivos, não expectativa de retorno nem motivo para promover nova estratégia.

### Limitações de evidência

- Não há exportação integral de `orders`, `signals`, `equity`, `positions` e `prices` desde o início.
- Logs antigos de sinais/execução têm indisponibilidade; workflow bem-sucedido não prova persistência completa.
- Não se confirmaram fluxos externos nem sua ausência.
- Não há universo IBRX histórico com deslistadas, nem snapshots imutáveis da informação disponível em cada data.
- Scores usados na operação não foram preservados em toda a janela; scores retrospectivos são reconstruídos.
- Não foi auditada telemetria do dashboard nem o estado atual de serviços externos.
- Não foi demonstrada vantagem fora da amostra independente.

## 8. Prioridades de continuidade

1. Obter os exports remotos e fechar a reconciliação do razão antes de interpretar o resultado da operação.
2. Corrigir a geração de ordens para cobrir a união de posições atuais e alvos, tratar reduções como SELL e emitir saída para ativos sem score.
3. Integrar stop/take ao ciclo operacional com regra causal de gap, idempotência e consistência com o razão.
4. Aplicar maturação explícita de labels e liquidez em toda avaliação histórica; provar que dados posteriores não alteram sinais passados.
5. Corrigir o calendário conforme o calendário oficial B3 e harmonizar política para preço ausente na reconciliação/marcação.
6. Só depois congelar uma versão e iniciar validação prospectiva com critérios definidos antes de observar resultados.

Não mudar modelo, risco ou produção antes de separar e validar cada mudança no replay e no fluxo simulado.

## 9. Fontes internas

- `docs/MEMORIAIS_DESCRITIVOS.md` — consolidação operacional, modelo, software, simulador e eventos.
- `README.md` — setup e operação documentada.
- `config/settings.py` — parâmetros configurados.
- `src/model/ranking.py`, `train_predict.py`, `src/jobs/` — implementação arquivada.
- `resultados/auditoria_quantb3/20261122_221653/relatorio.md` e `lacunas.md` — achados, métricas parciais e dados pendentes.
- Versões anteriores dos memoriais podem existir fora deste repositório e conter premissas desatualizadas.

**Fim do Memorial Descritivo — revisão documental 2.0**
