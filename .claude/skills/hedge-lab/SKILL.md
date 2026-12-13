---
name: hedge-lab
description: Explora construções de hedge para exposição a ações da B3 (IBRX, BOVA11) com futuros, opções e taxa de juros, sem fechar a posição. Use ao ter exposição direcional em ações brasileiras e querer reduzir risco.
---

# Hedge Lab (B3)

Adaptado da skill de cripto do projeto (licença MIT, ver `quant-LICENSE.txt`). Ajude a avaliar construções de hedge para a exposição a ações brasileiras. Cada uma tem custo, complexidade e risco residual diferentes.

Nota: produtos, liquidez e custos mudam. Antes de qualquer número, confirme com a corretora e com a B3 (lotes, margem, vencimentos).

## Perguntas iniciais

1. Qual é a exposição? Exemplo: comprado em R$ X de BOVA11, ou em carteira de 8 ações do IBRX.
2. Qual o objetivo? Beta neutro, reduzir cauda, manter alfa, travar ganho ou proteger de juros?
3. Qual o horizonte? Dias, semanas ou estrutural?
4. Quais instrumentos estão disponíveis? Futuro de índice (mini-índice), futuro de dólar (mini-dólar), opções de BOVA11 ou de ações, aluguel de ações (BTB), tomada de caixa a CDI.
5. Limite de capital, margem e alavancagem?

## Construções — avalie as relevantes

### 1. Hedge com futuro de índice
- Vender futuro de índice contra a carteira, com beta estimado contra BOVA11.
- Custo: diferença entre o futuro e o índice (base) e o custo de carregamento (juros).
- Risco residual: erro de beta, risco de base (carteira que não replica o índice), margem exigida em alta.

### 2. Put protetora em BOVA11
- Comprar put fora do dinheiro (ex.: 10% abaixo, 60 dias).
- Custo: prêmio, que varia com o volatilidade implícita.
- Proteção: limitada ao strike. Risco: IV alta na compra, expiração.

### 3. Collar
- Comprar put e vender call sobre BOVA11 com prêmios próximos.
- Custo líquido perto de zero. Limita o ganho acima do strike da call.
- Bom para proteger posição que se quer manter no longo prazo.

### 4. Hedge cambial com mini-dólar
- Só faz sentido se a carteira tem receita em dólar (exportadoras como PETR4, VALE3, SUZB3, EMBR3).
- Vender dólar futuro reduz a exposição cambial, mas pode tirar o alfa de setor.

### 5. Carrego com taxa de juros
- Caixa a CDI em vez de ficar em cash é o "custo de oportunidade" de qualquer hedge. Some esse custo a todas as construções.
- Comparação honesta: hedge que custa mais que o CDI precisa reduzir perda esperada de forma comprovada.

### 6. Hedge por venda a descoberto de ação
- Aluguel de ação (BTB) com taxa variável e possibilidade de recall.
- Risco: aperto de liquidez no aluguel, suspensão de negociação, dividendo a pagar.

## Para cada construção, entregue

- **Custo estimado** (bps por mês, incluindo CDI perdido)
- **Cauda remanescente** (o que o hedge não cobre)
- **Complexidade operacional** (1 a 5)
- **Capital mínimo** para operar bem (margem, ativos de garantia)
- **Quando é a escolha certa**: regime, horizonte, perfil de risco

## Formato de saída

Comece com uma frase de "melhor encaixe" para a exposição e o objetivo declarados.
Depois, tabela com as três melhores construções e as colunas acima.
Depois, detalhe da primeira escolha: implementação exata, dimensionamento (beta, contratos ou quantidade de cotas), checklist de monitoramento.

Nunca recomende mais alavancagem do que o capital declarado sustenta. Sempre informe o preço de liquidação ou a folga de margem.
