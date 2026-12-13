# Atualização do histórico oficial de cotações

Operação Pregão Limpo, 13/12/2026. Script: `scripts/atualizar_historico.py`. Relatório da execução: `docs/RELATORIO_ATUALIZACAO_HISTORICO_2026-12-11.md`.

## Como reproduzir

```bash
python scripts/atualizar_historico.py \
  --novo <caminho>/cotacoes_ate_AAAA-MM-DD.csv \
  --base <caminho>/cotacoes_ibrx_ohlcv_completo.csv \
  --longo <caminho>/prices_yahoo_longo_AAAA-MM-DD.csv \
  --saida-dir <pasta_de_saida>
```

- `--base` e `--longo` são opcionais. Sem `--base`, a saída é só o arquivo novo validado.
- `--excluir` padrão: `RAIZ4.SA,HAPV3.SA,NATU3.SA`.
- A saída tem nome `cotacoes_ibrx_ohlcv_ate_<último pregão>.csv` e um `relatorio_atualizacao_<último pregão>.md` ao lado.
- O script nunca sobrescreve: se o arquivo de saída já existir, ele para (código 3).
- Se a validação de esquema falhar (nulos, duplicatas, OHLC inconsistente), não grava nada (código 2).

## O que é verificado

1. Esquema: colunas, nulos, duplicatas, preços positivos, OHLC consistente.
2. Exclusões pedidas, com contagem de linhas removidas.
3. Sobreposição com a base anterior: a razão novo/base precisa ser constante por ticker (mesma série, outra vintage de ajuste). Ticker com dispersão acima de 0,5% fica de fora da união e aparece no relatório.
4. Dados da base que o novo não cobre são acrescentados, reescalados pela razão mediana do ticker. Ticker sem sobreposição não entra.
5. Cruzamento com o histórico longo (`pesquisa_longa`): correlação dos retornos diários por ticker, abaixo de 0,99 é sinalizado.
6. Saltos diários acima de 40% (`src/data/quality.py`). Saltos com razão de fator inteiro viram VERIFICAR. Saltos documentados (26/10/2026) são mantidos e rotulados como evento real.
7. Calendário de pregões B3 (`src/jobs/trading_calendar.py`): dias com dado fora do calendário e pregões sem dado.

## Por que o arquivo novo não é emendado com o antigo

As duas fontes usam vintages de ajuste diferentes. A diferença entre elas é uma constante por ticker (por exemplo, PETR4 cerca de -5,8%, ORVR3 com fator 0,25), mas, se o arquivo antigo fosse concatenado com o novo no último dia comum, o retorno do primeiro dia novo ficaria distorcido pela diferença de vintage. Por isso a saída usa a vintage mais nova para o período inteiro.

## Resultado da execução de 13/12/2026

- Entrada: `cotacoes_ate_2026-12-13.csv`, 107.385 linhas, último pregão 11/12/2026 (12 e 13/12 não são pregão).
- Saída: `cotacoes_ibrx_ohlcv_ate_2026-12-11.csv`, 107.385 linhas, 87 tickers, 03/01/2022 a 11/12/2026.
- Exclusões: HAPV3.SA e NATU3.SA estavam só na base antiga (1.146 e 278 linhas). RAIZ4.SA não existe no arquivo novo.
- Sobreposição com a base de 04/08/2026: 99.642 linhas. Uma exceção: MOVI3.SA, com diferença de 0,8% em 27/07/2026. Esse dia não é usado na saída, porque o arquivo novo prevalece.
- Histórico longo: correlação mediana dos retornos diários de 1,00000 nos 87 tickers. Nenhum abaixo de 0,99.
- Saltos acima de 40%: 12, todos em 26/10/2026 (ASAI3, CEAB3, CSAN3, CYRE3, ECOR3, EZTC3, MGLU3, MOVI3, MRVE3, RAPT4, SIMH3, VAMO3). Sem razão de fator inteiro. Mantidos como colapso real.
- Calendário: 20/11/2023 tem dado mas não está no calendário do repositório. 30/12/2022 e 29/12/2023 são pregões sem dado. Esses pontos precisam de conferência com o calendário oficial da B3 antes de qualquer uso dessas datas.
- HYPE3.SA está só na base antiga, sem dados após 04/08/2026. Fica fora da saída.

## Onde ficam os arquivos

- Arquivo versionado, não commitado (11 MB, `*.csv` no `.gitignore`):
  - Projeto: `/mnt/project-files/CockpitB3/historico_atualizado/cotacoes_ibrx_ohlcv_ate_2026-12-11.csv`
  - Dispositivo: `D:\OneDrive\DE_Desenvolvimento\IA\CockpitB3\historico_atualizado\cotacoes_ibrx_ohlcv_ate_2026-12-11.csv`
  - sha256: `a10783a5bcecd4c8179a5d45a4059f183709edf00bdc027ca579c6d46dd5332f`
- O arquivo original `cotacoes_ibrx_ohlcv_completo.csv` não foi alterado.
