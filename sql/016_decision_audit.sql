-- Auditoria das decisões: sinal, modelo, parâmetros e universo.
-- Migração apenas em arquivo. NÃO aplicar no banco de produção sem revisão.
--
-- Append-only: linhas não podem ser alteradas nem apagadas (trigger abaixo).
-- Idempotente: o mesmo conteúdo (content_hash) não gera duplicata.
-- RLS habilitado sem políticas: anon e authenticated não leem; a chave de
-- serviço (usada pelos jobs) continua acessando.

BEGIN;

CREATE TABLE IF NOT EXISTS public.decision_audit (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recorded_at         timestamptz NOT NULL DEFAULT now(),
    signal_date         date NOT NULL,
    decision_type       text NOT NULL
        CHECK (decision_type IN ('signal_plan', 'execution', 'reconciliation')),
    schema_version      smallint NOT NULL DEFAULT 1,
    model_fingerprint   text NOT NULL CHECK (char_length(model_fingerprint) = 64),
    code_version        text,
    params              jsonb NOT NULL,
    universe            text[] NOT NULL,
    universe_hash       text NOT NULL CHECK (char_length(universe_hash) = 64),
    payload             jsonb NOT NULL,
    content_hash        text NOT NULL CHECK (char_length(content_hash) = 64),
    CONSTRAINT decision_audit_content_unique UNIQUE (signal_date, decision_type, content_hash)
);

CREATE INDEX IF NOT EXISTS decision_audit_signal_date_idx
    ON public.decision_audit (signal_date);

CREATE OR REPLACE FUNCTION public.decision_audit_block_change()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    RAISE EXCEPTION 'decision_audit é append-only: % bloqueado', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

DROP TRIGGER IF EXISTS decision_audit_no_update ON public.decision_audit;
CREATE TRIGGER decision_audit_no_update
    BEFORE UPDATE OR DELETE ON public.decision_audit
    FOR EACH ROW EXECUTE FUNCTION public.decision_audit_block_change();

ALTER TABLE public.decision_audit ENABLE ROW LEVEL SECURITY;

COMMIT;
