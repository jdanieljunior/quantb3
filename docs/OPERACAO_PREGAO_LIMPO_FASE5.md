# Pregão Limpo — Fase 5: robustez e testes ponta a ponta

Data: 13/12/2026. Escopo: teste de semana completa, auditoria de decisões,
separação teste/produção e higiene de credenciais.

## 1. Redução 10 → 8 (bug P0 "redução vira BUY")

**Resultado: não reproduzido na versão atual; bug reproduzido na versão arquivada.**

- Commit `4194c15` (antes da correção `0178886`): mesma carteira gera
  `BUY 8` para T0 e sinal `BUY`. Confirma o achado 1 de `docs/MEMORIAIS_DESCRITIVOS.md`.
- Commit atual: `SELL 2` para T0, sinal `SELL` com alvo 8, sem nenhuma compra do ativo reduzido.
- Varredura: cerca de 20.000 semanas aleatórias (seed fixa, entradas inválidas ignoradas)
  em `prepare_weekly_orders` sem nenhum caso de compra em ativo reduzido ou de SELL com quantidade diferente de `atual − alvo`.
- Cobertura nova: `tests/test_semana_ponta_a_ponta.py` (plano, execução, razão
  reconstruído e 150 semanas aleatórias com invariantes). A regressão
  `tests/test_order_budget.py::test_reduction_is_a_sale...` já existia.

Não houve mudança em `src/model/ranking.py`.

## 2. Auditoria de decisões

- `src/audit/decision_log.py`: registro com `model_fingerprint` (LightGBM, variáveis,
  horizonte, liquidez), `params` de execução e risco, `universe` (lista ordenada e hash)
  e `payload` (ranking, ordens, sinais). Hash SHA-256 de conteúdo canônico.
- `sql/016_decision_audit.sql`: tabela `public.decision_audit`, append-only
  (trigger bloqueia UPDATE/DELETE), idempotente por `content_hash`, RLS habilitado.
- `src/db/repositories.py::record_decision_audit`: insert com `ON CONFLICT`.
- `src/jobs/monday.py`: após gravar o plano, grava o registro `signal_plan`.
  **Sem a migração aplicada, o job segue normalmente e registra
  "Auditoria não gravada" no log.** Falha de auditoria não bloqueia o sinal.
- Execução (`tuesday`) e reconciliação (`wednesday`) ainda não gravam na auditoria.
  Os tipos já existem no `CHECK`; fica para a próxima fase.

## 3. Separação teste e produção

Situação atual (verificada no código e nos workflows):

- Há uma única variável `DATABASE_URL`. Todos os workflows usam `secrets.DATABASE_URL`.
- Nenhum workflow usa `environment:`, então não há segredos separados por ambiente.
- Não há referência ao projeto Supabase de produção no código (`grep` limpo).
- Os testes em `tests/` não tocam no banco.

O que você precisa fazer no Supabase:

1. Criar um projeto Supabase separado para testes ou homologação (ex.: `quantb3-test`).
2. Aplicar nele `sql/schema.sql` e as migrações de `sql/011` a `sql/016`, nessa ordem.
3. No GitHub, criar um *Environment* `test` com `DATABASE_URL` apontando para o projeto de teste.
   Só depois, se quiser um ensaio semanal, adicionar `environment: test` a um workflow de teste.
4. **Produção**: aplicar `sql/016_decision_audit.sql` somente após revisão, em janela
   sem job rodando (segunda 18:30 BRT ou terça). A migração é idempotente.
5. Revisar o `ENV` do Render/GitHub: `ENV=production` deve existir só no ambiente de produção.

Não alterei código de conexão: uma guarda por nome de projeto precisa do ref do
projeto de produção, que não está no repositório. Se você me passar o ref
(ou o nome que prefere usar), eu adiciono a guarda.

## 4. Credencial `tok.txt`

- A pasta local `CockpitB3` não é um repositório git. O `tok.txt` existe lá.
- No repositório clonado: `tok.txt` não é rastreado (`git ls-files` vazio) e
  não há histórico do arquivo (`git log --all -- tok.txt` vazio).
- O `.gitignore` não cobria `tok.txt`. Adicionei `tok.txt` e `*.token`.
- Não li o conteúdo do arquivo.

Recomendação: mesmo sem versionamento, **gire a credencial** no provedor
correspondente e apague o arquivo da pasta local (ou mova para um cofre de senhas).
Qualquer cópia em nuvem sincronizada (OneDrive) também deve ser removida.

## 5. Verificação

- `python -m pytest -q`: 246 testes passando. Um ambiente sem `lightgbm` impede a
  coleta de 9 módulos; após `pip install -r requirements.txt`, os 85 testes anteriores passam.
- O SQL de `016` não foi executado contra um Postgres nesta sessão.
- `pyflakes` limpo nos arquivos alterados.
