# Resultado: modelo de volatilidade (14/12/2026)

Pré-registro: `docs/PREREGISTRO_VOLATILIDADE_2026-12-14.md` (com adendo de implementação). Código: `src/volatility/`, `scripts/run_volatilidade.py`. Tabelas: `docs/volatilidade/`.

## Veredito curto

1. **Previsão de volatilidade:** o modelo M2 (HAR-RV em log, com correção de smearing) supera o baseline ingênuo (média de r² dos últimos 21 pregões) no holdout de 2023 a 11/2026. Nos dois horizontes, a melhora de QLIKE é de cerca de 8 a 9%, com DM significativo. No horizonte de 5 pregões, o p-valor (0,0118) fica **no limite** do critério corrigido (0,0125). No de 10 pregões, o p-valor é 0,0013. Passa nos quatro critérios pré-registrados, mas o resultado de 5 pregões é marginal.
2. **Limitação grande:** na janela de estresse (26/10/2026) os dois modelos subestimam a volatilidade em cerca de e^2,5. M2 erra mais que o baseline ali. O ganho do M2 está em regime calmo.
3. **Aplicações em carteira:** só vol targeting sobre o BOVA11 (B1VT) falha. Sobre a carteira de 8 ações por momentum 12-1 (B2), o vol targeting (B2VT) e o inverso da vol (B2IV) passam na regra pré-registrada, mas a melhora de Sharpe sobre a própria base é pequena (+0,02). Com custo 2x, ela some (B2VT +0,0006; B2IV −0,010). Não é alpha. O ganho é sobretudo redução de exposição, e a base B2 é uma pista ainda não validada.
4. **Recomendação:** não integrar nada em produção agora. Se o João quiser, o próximo passo é uma camada de sombra (calcula e registra a exposição sem alterar ordens) atrás de flag desligada, com novos dados após 11/12/2026 e com extensão do universo.

## Escopo efetivamente rodado

- Dados: `pesquisa_longa/prices_yahoo_longo_2026-12-13.csv` (87 séries, ajustado, 2008 a 11/12/2026). Exclui `^BVSP` do painel. Inclui BOVA11 e SMAL11.
- **Universo não foi ampliado além do arquivo longo.** O pedido de não se limitar ao IBRX não foi atendido nesta rodada. Os ativos elegíveis por data sobem de cerca de 30 (2009) para cerca de 86 (2023 a 2026). Isso é o universo atual, com viés de sobrevivência. A extensão exige baixar tickers extras pela nuvem, e fica para a próxima etapa, com lista fixada antes da execução.
- Filtro de liquidez causal: mediana de 63 pregões do volume financeiro, mínimo R$ 2 milhões, histórico de 252 pregões. Resultados por faixa (Alta, Média, Baixa, por data).
- Opções e volatilidade implícita não foram testadas.

## Métricas (holdout 01/01/2023 a 30/11/2026)

Horizonte de 5 pregões:

| Modelo | QLIKE holdout | Δ vs M0 | DM p (unilateral) | QLIKE sem estresse |
|---|---|---|---|---|
| M0 ingênuo | 0,5650 | — | — | 0,5121 |
| M1 EWMA | 0,5293 | −0,035 | 0,0048 | 0,4614 |
| **M2 HAR-RV log** (M\* do desenvolvimento) | **0,5201** | **−0,045** | **0,0118** | **0,4479** |
| M3 GJR-GARCH | 0,5924 | +0,028 | 0,69 | 0,4769 |
| M4 LightGBM log | 0,5551 | −0,010 | 0,43 | 0,4317 |

Horizonte de 10 pregões:

| Modelo | QLIKE holdout | Δ vs M0 | DM p | QLIKE sem estresse |
|---|---|---|---|---|
| M0 | 0,4205 | — | — | 0,3968 |
| M1 | 0,3752 | −0,045 | 0,00000 | 0,3440 |
| **M2** (M\*) | **0,3680** | **−0,052** | **0,0013** | **0,3346** |
| M3 | 0,4394 | +0,019 | 0,65 | 0,3840 |
| M4 | 0,3946 | −0,026 | 0,31 | 0,3347 |

Escolha de M\* no desenvolvimento (2013 a 2022, menor QLIKE entre M1 a M4): M2 nos dois horizontes.

Subperíodos (Δ QLIKE de M2 vs M0, h=5 / h=10): 2023-2024 −0,053 / −0,054; 2025 −0,062 / −0,065; 2026 (jan a nov) −0,009 / −0,035. Todos negativos.

Faixas de liquidez (Δ QLIKE, h=5 / h=10): Alta −0,053 / −0,059; Média −0,056 / −0,064; Baixa −0,025 / −0,035. Todos negativos.

Estresse 19 a 23/10/2026 (previsões feitas nessa semana, realizado inclui a queda de 26/10): M0 QLIKE 10,8 e M2 14,5 em h=5; mediana de ln(RV/F) de +2,4 e +2,6. Os modelos subestimam fortemente. M2 é pior que o baseline nesse trecho.

Mincer-Zarnowitz: R² de 0,01 a 0,05 em todos os modelos. Volatilidade realizada de 5 e 10 pregões é ruidosa, então o R² baixo é esperado.

## Critérios (pré-registrados)

| Critério | h=5 | h=10 |
|---|---|---|
| 1. DM vs M0 com p < 0,0125 e melhora no holdout | sim (0,0118, marginal) | sim |
| 2. Melhora em cada subperíodo | sim | sim |
| 3. Melhora sem a janela de estresse | sim | sim |
| 4. Melhora em pelo menos duas faixas de liquidez | sim (três) | sim (três) |
| **Passa** | **sim (marginal)** | **sim** |

## Overlays de carteira (holdout, custo base 0,15% por lado)

| Configuração | Retorno anual | Vol anual | Sharpe (excesso CDI) | MDD | Sharpe 2x custo |
|---|---|---|---|---|---|
| B1 BOVA11 | 13,9% | 18,7% | 0,066 | −21,4% | 0,064 |
| B1VT (vol target sobre BOVA11) | 13,7% | 12,0% | 0,001 | −9,9% | −0,049 |
| B2 top-8 momentum 12-1, peso igual | 17,8% | 20,7% | 0,240 | −26,5% | 0,171 |
| B2VT | 16,7% | 8,7% | 0,264 | −9,8% | 0,171 |
| B2IV (inverso da vol) | 16,7% | 8,7% | 0,263 | −10,0% | 0,161 |

Critério (Sharpe e MDD melhores que a própria base, e Sharpe melhor sem estresse): B1VT **falha** (Sharpe cai). B2VT e B2IV **passam**, com Δ Sharpe de +0,024 e +0,022.

Leituras importantes:
- **A vol efetiva de B2VT é 8,7%, bem abaixo da meta de 15%.** A regra pré-registrada usa a soma ponderada das vols individuais (cota superior, ignora correlação). Isso reduz a exposição mais do que a meta sugere. O efeito observado é em grande parte esse de-risking, não uma previsão melhor.
- O ganho de Sharpe some com custo 2x (B2VT +0,0006; B2IV −0,010).
- Sharpe de B2 (0,24) não foi validado como alpha. Pela pesquisa anterior do projeto, momentum 12-1 só era pista com Sharpe deflacionado de 0,43 e sem robustez. O holdout de 2023 a 2026 também já foi visto em testes anteriores.
- Execução simplificada: decisão no fechamento da semana e retorno do fechamento seguinte. O pré-registro previa abertura do dia seguinte. Isso é otimista.

## Problemas e desvios registrados

- **Primeira execução descartada.** O piso de variância de 1e-10 gerou previsões de M2 e M4 cerca de 10× altas (smearing de 7,1). Corrigido para 2,5e-7, com diagnóstico feito no treino, antes de qualquer conclusão final. Está no adendo do pré-registro.
- **M3 (GJR-GARCH) não confiável.** Há previsões de variância diária de até ~1.050, por outliers de dados (por exemplo EQTL3 em 2008 e B3SA3 em 2011, além de quedas de 2026-10-26). Não foi corrigido nesta rodada.
- **Outliers de dados** em retornos diários (32 retornos acima de 40%) não passaram pelo `data-scrub`. Isso afeta M2 e M3 e deve ser auditado.
- Holdout não é virgem para o mercado (já usado em testes de retorno anteriores). É virgem para este modelo de volatilidade.
- CDI aproximado a 14,5% a.a. fixo (série BCB inacessível no ambiente).
- Yahoo é a única fonte histórica, sem validação contra B3 oficial.
- Um único holdout, sem correção além de Bonferroni sobre quatro comparações.
- O teste `tests/test_atualizar_historico.py::test_ticker_com_razao_nao_constante_fica_fora_da_uniao` falha por incompatibilidade de pandas/arrow no ambiente, sem relação com esta mudança.

## Desenho de integração (só se a previsão for usada)

Não ligar em produção. Se o João decidir testar:

1. Módulo `src/volatility/` já existe e é puro (sem I/O de produção). Expor uma função `vol_exposure(sigma_ann, target)` e `predict_daily_var(features)` sem efeitos colaterais.
2. Flag `VOL_OVERLAY_MODE` com três valores: `off` (padrão), `shadow` (calcula e registra no banco ou log a exposição que seria aplicada, sem alterar ordens) e `on` (aplica o overlay). Padrão `off`.
3. Camada na etapa de carteira (`src/portfolio`), depois da seleção e antes da geração de ordens. Não altera o ranking nem o LightGBM.
4. Modo `shadow` por pelo menos três meses, comparando a exposição registrada com o retorno realizado, com dados novos após 11/12/2026.
5. Só passar a `on` se o overlay continuar melhorando Sharpe com custo 2x fora da amostra, e com meta de vol real (não cota superior).
