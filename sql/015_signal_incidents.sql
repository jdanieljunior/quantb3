BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'signal_batches'
          AND column_name = 'reconciled_at'
    ) THEN
        ALTER TABLE public.signal_batches ADD COLUMN reconciled_at timestamptz;
        -- Só considera ciclos cobertos por uma reconciliação concluída.
        UPDATE public.signal_batches AS batch
        SET reconciled_at = now()
        WHERE EXISTS (
            SELECT 1 FROM public.runs r
            WHERE r.job = 'portfolio_reconciliation' AND r.status = 'success'
              AND r.log ~ 'Ordens FILLED: [1-9]'
              AND substring(r.log FROM 'Data operacional: ([0-9]{4}-[0-9]{2}-[0-9]{2})')::date
                  > (SELECT MAX(o.exec_date) FROM public.orders o
                     WHERE o.signal_date = batch.signal_date AND o.status = 'FILLED')
              AND r.started_at >= batch.negotiation_started_at
        );
    END IF;
END $$;

-- Consultas antigas sem ordens não iniciaram uma negociação do lote.
UPDATE public.signal_batches AS batch
SET negotiation_started_at = NULL
WHERE batch.report IS NULL
  AND batch.negotiation_started_at IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM public.orders AS orders
      WHERE orders.signal_date = batch.signal_date
  );

CREATE TABLE IF NOT EXISTS public.signal_incidents (
    signal_date date NOT NULL,
    reason text NOT NULL,
    detail text NOT NULL,
    opened_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    alert_status text NOT NULL DEFAULT 'pending'
        CHECK (alert_status IN ('pending', 'sending', 'sent', 'failed')),
    resolution_status text NOT NULL DEFAULT 'pending'
        CHECK (resolution_status IN ('pending', 'sending', 'sent', 'failed')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (signal_date, reason)
);

ALTER TABLE public.signal_incidents ENABLE ROW LEVEL SECURITY;

COMMIT;
