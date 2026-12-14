# Pré-registro: modelo de volatilidade de ações da B3 (liquidez obrigatória)

Data do pré-registro: 14/12/2026. Escrito **antes** de rodar qualquer candidata de volatilidade.
Código: `src/volatility/` e `scripts/run_volatilidade.py`. Testes: `tests/test_volatility_*.py`.
Modelo atual (LightGBM Fwd10, paper trading) **não é alterado nem parado** por esta pesquisa.

## 1. Pergunta

Prever a volatilidade realizada futura de ações líquidas da B3 é mais viável que prever retorno. A pergunta é se algum modelo de volatilidade supera de forma robusta um baseline ingênuo, fora da amostra, e se essa previsão melhora o controle de risco de uma carteira (drawdown, Sharpe) contra BOVA11 e contra a carteira sem overlay.

## 2. Universo e liquidez (causal)

- **Universo bruto:** todos os tickers de `pesquisa_longa/prices_yahoo_longo_2026-12-13.csv` (Yahoo, ajustado, 2008-01-02 a 11/12/2026): 87 séries, incluindo `^BVSP`, `BOVA11.SA` e `SMAL11.SA`. Exclusões: `^BVSP` (só referência de regime), `RAIZ4` e `HAPV3`/`NATU3` (blacklist do projeto, ausentes do arquivo). Ações e ETFs entram como ativos de volatilidade; `BOVA11` é também benchmark.
- **Extensão fora do IBRX:** o pedido do João é não limitar o universo ao IBRX. A extensão só é feita se o download de tickers adicionais pela nuvem (Yahoo) funcionar; a lista adicional é fixada neste documento antes de rodar. Até lá, o universo é o bruto acima. Este pré-registro **não** lista tickers extras; o resultado de qualquer extensão será reportado à parte.
- **Filtro de liquidez causal:** volume financeiro diário = `adjclose × volume`. Em cada data `t`, liquidez = mediana dos últimos 63 pregões até `t` (inclusive). Um ativo só é elegível em `t` se: (a) tem ≥ 252 pregões de histórico até `t`; (b) liquidez ≥ R$ 2 milhões por dia.
- **Faixas de liquidez (por data, causal):** percentis da liquidez entre os elegíveis em `t`: Alta (topo 1/3), Média (meio 1/3), Baixa (base 1/3). Todos os resultados são reportados por faixa.
- **Contagem:** para cada data, número de ativos no universo bruto e no filtrado. Reportada por ano.
- **Opções e volatilidade implícita:** **não entram** nesta rodada. Não há fonte gratuita e auditável de séries históricas de opções da B3 neste ambiente. Fica como pesquisa futura, sem conclusão.
- **Viés de sobrevivência não corrigido:** o universo é o de hoje. Resultados bons precisam de cautela; resultados ruins são conclusivos.

## 3. Alvo

Para cada ativo `i` e data de previsão `t` (fechamento), com `r_s` o log-retorno diário ajustado:

- `RV_{i,t,h} = (1/h) · Σ_{k=1..h} r²_{i,t+k}`, para `h ∈ {5, 10}` pregões. É a variância diária média realizada no horizonte. Usa só informação posterior a `t` e só é usada como rótulo.
- Alvo de regressão: `y = ln(RV)`.
- **Alvo secundário (sensibilidade):** estimador de Parkinson com máxima/mínima diárias, somente na janela 2022-01 a 11/12/2026 (há OHLC no `historico_atualizado`). Reportado separado, não decide o critério.

## 4. Candidatas (fixas, sem ajuste após ver resultado)

Todas preveem a variância diária média do horizonte `h`, `F_{i,t,h}`, usando só dados até `t`.

- **M0 Baseline ingênuo:** `F = média de r²` nos últimos 21 pregões.
- **M1 EWMA:** `σ²_t = 0,94 · σ²_{t-1} + 0,06 · r²_t`; `F = σ²_t` para todo `h`.
- **M2 HAR-RV em log:** OLS pooled sobre o painel, `ln RV_{t,h} = b0 + bd·ln RV_d + bw·ln RV_w + bm·ln RV_m`, com `RV_d = r²_t`, `RV_w` = média de r² nos últimos 5 pregões, `RV_m` = média nos últimos 22. Previsão em log corrigida por smearing de Duan (variância residual in-sample).
- **M3 GJR-GARCH(1,1) por ativo** (pacote `arch`, retornos em %), refit anual com janela expansiva; previsão analítica da variância média do horizonte.
- **M4 LightGBM em log:** mesmas features do HAR mais: `ln RV_63`, retorno de 21 e 63 pregões, `|r_t|`, `ln(volume_21 / volume_252)`, `ln liquidez_63`, e as mesmas features do `^BVSP`/`BOVA11` (`ln RV_w` e retorno 21 do índice), flag de regime (`^BVSP` > média 200). Hiperparâmetros fixos: `num_leaves=31`, `learning_rate=0.05`, `n_estimators=300`, `min_child_samples=100`, `seed=42`. Sem busca de hiperparâmetros. Smearing de Duan.

Nenhum outro modelo entra nesta rodada.

## 5. Walk-forward e purga

- Refit anual em 1º de janeiro (M2, M3, M4), com janela expansiva a partir de 2010-01.
- **Purga:** no refit de `T`, o treino usa só linhas `(i,t)` cujo rótulo termina em `t+h ≤ T − 10` pregões (embargo de 10 pregões). Previsões são feitas a partir de `T`.
- Previsões de `t` antes da primeira data de teste (2013-01-01) não são avaliadas.

## 6. Métricas

Por ativo-data, com `RV_real = RV_{i,t,h}` e `F = F_{i,t,h}`:

- **QLIKE (principal):** `q = RV/F − ln(RV/F) − 1`. Média em ativo e data.
- **MSE em log:** `(ln RV − ln F)²`.
- **Mincer-Zarnowitz:** regressão de `RV` em `F`; reporta R² e α, β.
- Todas as médias são pooled e também por faixa de liquidez.

## 7. Teste estatístico

- **Diebold-Mariano** da diferença de perda `d_t = q_{M0,t} − q_{M*,t}`, usando a média diária cross-seccional de `d` (uma observação por data) e variância de Newey-West com lag `h`.
- **Correção conservadora:** 3 comparações contra M0 (M1, M2, M3, M4 = 4). Limiar de significância por comparação: p < 0,05/4 = 0,0125, unilateral.

## 8. Períodos

- **Desenvolvimento (escolha do modelo M\*):** previsões de 2013-01-01 a 2022-12-31.
- **Holdout final:** 2023-01-01 a 2026-11-30. **Aviso:** o período já foi visto por testes de retorno anteriores do projeto (holdout 07/2025 em diante). Não é virgem para o mercado. É virgem para este modelo de volatilidade, e as candidatas são fixadas aqui.
- **Janela de estresse (reportada à parte, 26/10/2026):** previsões feitas em 19/10 a 23/10/2026, com rótulos até o fim da amostra. Não decide o critério.
- Subperíodos de estabilidade: 2023-2024, 2025, 2026 (jan a nov).

**Escolha de M\***: M\* é a candidata com menor QLIKE médio no desenvolvimento, para cada `h`. Não é escolhida no holdout.

## 9. Critério de sucesso

O modelo M\* (escolhido no desenvolvimento) passa se, no holdout e para o `h` testado:

1. Melhora o QLIKE contra M0, com DM unilateral p < 0,0125.
2. Diferença média negativa (melhor que M0) em cada um dos três subperíodos do holdout.
3. Melhora continua sem a janela de estresse 26/10/2026 (excluindo as previsões de 19/10 a 23/10).
4. Melhora em pelo menos duas das três faixas de liquidez.

Se qualquer item falhar: **não há modelo de volatilidade melhor que o baseline**, e o veredito é dito como tal.

## 10. Aplicações (carteira)

Regras escritas antes da execução. Rebalanceamento semanal (primeiro pregão da semana). Execução na abertura do pregão seguinte, custos por lado (base 0,15%; sensibilidade 2x; faixa Baixa com custo 0,30% por lado). Caixa remunerado a CDI com taxa fixa de 14,5% a.a. (aproximação; série BCB inacessível neste ambiente).

- **Bases:**
  - B1: BOVA11 comprado e mantido.
  - B2: top-8 por momentum 12-1, peso igual, mensal, dentro do universo elegível líquido (faixa Alta e Média). Referência de carteira ativa.
- **Overlays:**
  - **VT (vol targeting):** peso de exposição `w_t = min(1, 15% / σ̂_t)`, com `σ̂_t` anualizada da previsão M\* do índice (BOVA11) ou da média ponderada das previsões do portfólio (B2, cota superior). Alavancagem vedada (teto 1). Resto em CDI.
  - **IV (inverso da vol):** só em B2: pesos `w_i ∝ 1/σ̂_i`, normalizados, com exposição escalada pela regra VT usando `σ̂_port = Σ w_i σ̂_i` (cota superior, ignora correlação).
- **Configurações:** B1, B1+VT, B2, B2+VT, B2+IV.

**Critério (pré-registrado):** um overlay "ajuda" se, no holdout, melhora o Sharpe em excesso sobre CDI e reduz o drawdown máximo contra a própria base, **e** continua melhorando sem a janela de estresse. Comparação de referência: BOVA11.

Métricas: retorno anualizado, volatilidade, Sharpe (excesso sobre CDI), drawdown máximo, turnover médio e custo acumulado.

## 11. Limitações declaradas

- Viés de sobrevivência do universo atual.
- CDI aproximado a 14,5% a.a. fixo.
- Yahoo é a única fonte histórica; sem validação contra B3 oficial.
- Opções e volatilidade implícita não testadas.
- "Configuração atual" (LGBM purgado do quantb3) não é recalculada aqui: o backtest anterior já mostrou ausência de alpha; a comparação com ela fica para uma etapa posterior, se o overlay passar.

## 12. Decisão de uso

Se o critério passar, o desenho de integração no quantb3 é uma camada opcional atrás de flag (`VOL_OVERLAY_ENABLED=false` por padrão), sem ligar em produção. Se não passar, nada é integrado e o resultado fica documentado.

## Adendo de implementação (14/12/2026, antes da leitura final do veredito)

Registro de desvios e correções feitos durante a execução. Nenhum muda o critério, o período ou as candidatas.

1. **Piso de variância.** O pré-registro não fixava um piso para `ln(0)`. A primeira execução usou `1e-10`. Isso gerou features de log em −23 em pregões sem variação (preço parado), e o fator de smearing de Duan chegou a 7,1 no treino de 2023. As previsões de M2 e M4 ficaram cerca de 10× acima do realizado. A correção foi piso de **2,5e-7** (≈0,05% ao dia) para variâncias, aplicado às features e ao alvo. O smearing ficou em ~1,6. Esta correção foi decidida pelo diagnóstico de viés no treino (mediana de ln(RV/F) em todo o painel, não apenas no holdout), mas é uma escolha não prevista. A primeira execução está descrita como descartada.
2. **Previsão explosiva do GJR-GARCH (M3).** Há previsões de variância diária de até ~1.050 (escala de %² mal tratada por outliers de dados, como EQTL3 em 2008 e B3SA3 em 2011). M3 não foi corrigido: seus resultados ficam marcados como **não confiáveis** e não influenciam a escolha de M*, que é entre M1 a M4 pelo QLIKE do desenvolvimento.
3. **Execução dos overlays.** O pré-registro previa execução na abertura do pregão seguinte. O arquivo longo não tem aberturas, e o cálculo usa retorno de fechamento a fechamento a partir da decisão no fechamento da semana. Isso é **otimista** em relação à execução na abertura seguinte. Custo de 0,15% por lado e sensibilidade 2x foram mantidos.
4. **Faixa Baixa com custo de 0,30%.** As carteiras de overlay só compram ações das faixas Alta e Média, então a regra de custo extra não se aplica. Ela não foi testada.
5. **Horizonte do overlay.** Todas as decisões de overlay usam a previsão de h=5 de M\* (h=5 e h=10 têm o mesmo M\* em dev), uma escolha de implementação simples.
6. **Extensão do universo.** Esta rodada usa só o arquivo longo (87 séries, Yahoo, ajustado). Nenhum ticker extra foi baixado. Fica para depois, conforme o pré-registro.
