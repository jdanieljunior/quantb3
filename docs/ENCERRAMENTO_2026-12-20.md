# Encerramento do QuantB3 (20/12/2026)

**Status:** projeto descomissionado. Os agendamentos foram desativados; nada foi apagado.

Decisão de João Daniel, depois de concluído que não há vantagem comprovada sobre o BOVA11.

## O que foi desligado

Desativado em 20/12/2026: o bloco `schedule:` (cron) de seis workflows do GitHub Actions. Os crons estão comentados no próprio arquivo, então podem ser religados colocando de volta o `schedule:`.

| Workflow | Cron desativado | Função |
|---|---|---|
| `daily_prices.yml` | seg-sex 19:30 BRT | coleta de preços diários |
| `monday_signals.yml` | seg-sex 18:30 BRT e 08:12 BRT | geração do lote de sinais |
| `preflight_universo.yml` | domingos 20:00 BRT | checagem prévia do universo |
| `tuesday_execution.yml` | seg-sex 18:45 BRT | negociação (paper trading) |
| `wednesday_reconcile.yml` | seg-sex 19:00 BRT | reconciliação da carteira |
| `weekly_report.yml` | sextas 20:00 BRT | relatório semanal e e-mail |

Com isso param as coletas, os sinais, as ordens simuladas e os e-mails automáticos.

**Ainda existe disparo manual** (`workflow_dispatch`) em todos os workflows. Um disparo manual de `tuesday_execution` ou `monday_signals` ainda gera ordens ou sinais no banco. Para encerramento total, desabilite os workflows em *Actions* no GitHub ou remova o gatilho manual.

Workflows de teste (`email_test`, `telegram_test`, `telegram_chat_id`, `consulta_carteira`) não tinham agendamento e continuam só manuais.

## Resumo dos resultados

Todos os números abaixo vêm dos documentos de resultado em `docs/`. Janelas e custos diferentes entre eles; não são diretamente comparáveis.

- **Modelo LightGBM Fwd10 (backtest walk-forward purgado, holdout até 11/12/2026):** -12,9% contra +20,5% do BOVA11. Sem vantagem. Sem a purga de 10 dias, o IC do sinal desaparecia (`docs/RESULTADO_BACKTEST_PREGAO_LIMPO_2026-12-13.md`).
- **Carteira simulada (paper trading, snapshot de 11/12/2026):** R$ 1.809 sobre R$ 2.000 iniciais, -9,6%. BOVA11 no mesmo período: -3,9%. Queda máxima de -34,3% (até 04/11/2026).
- **Estratégias alternativas (`docs/RESULTADO_ESTRATEGIAS_ALTERNATIVAS_2026-12-13.md`):** baixa volatilidade, baixo beta e defensiva CDI só passaram na regra pré-registrada por causa da queda de 26/10/2026. Sem essa janela, ficam atrás do BOVA11.
- **Híbrido por regime (`docs/RESULTADO_HIBRIDO_REGIME_2026-12-13.md`):** nenhuma das três variantes passou. Só 10 semanas de baixa em dois episódios, pouco para qualquer conclusão.
- **Pesquisa longa 2008-2026 (`docs/RESULTADO_PESQUISA_LONGA_2026-12-13.md`):** só o momentum 12-1 se destacou. Sharpe deflacionado de 0,43, abaixo do limiar de 0,95, e o universo tem viés de sobrevivência. Não é robusto.
- **Previsão de volatilidade (`docs/RESULTADO_VOLATILIDADE_2026-12-14.md`):** ganho de cerca de 8 a 9% em QLIKE em regime calmo, mas subestima a volatilidade em estresse. Recomendação: não integrar à produção.

**Conclusão:** nenhuma estratégia testada superou o BOVA11 de forma robusta fora da amostra. A queda de 26/10/2026 (reeleição e circuit breaker) explica boa parte dos resultados positivos das alternativas.

## O que continua rodando ou existindo

Nada disso foi desligado por este PR; são ações fora do repositório:

- **Supabase** (projeto `xabebxivjmtsuhdlbxfj`): banco com tabelas de cotações, sinais, ordens, carteira e logs. Continua ativo e pode gerar custo se o plano for pago. Desative ou pause o projeto no painel do Supabase quando quiser.
- **Streamlit Community Cloud:** o dashboard (`dashboard/app.py`) continua publicado enquanto o app existir lá. Pode ser excluído no painel do Streamlit.
- **GitHub Secrets** (`DATABASE_URL`, chaves do Telegram, Brevo, `DASHBOARD_PASSWORD_HASH` e demais): continuam configurados no repositório. Podem ser removidos nas configurações do repositório.
- **Telegram bot e conta Brevo:** continuam existindo, sem envio automático após este PR.
- **Repositório `jdanieljunior/quantb3`:** mantido com todo o histórico.

## O que João pode apagar depois (só com confirmação)

1. Projeto Supabase inteiro ou apenas as tabelas (dados de paper trading e cotações). Antes, exporte o que quiser guardar.
2. App no Streamlit Cloud.
3. Secrets no GitHub e no Streamlit.
4. Bot do Telegram e conta Brevo, se não forem usados em outro projeto.
5. Repositório no GitHub (arquivado ou excluído). Como alternativa mais leve, basta arquivá-lo como somente leitura em *Settings*.

Nenhum desses passos foi executado. Todos exigem confirmação explícita.
