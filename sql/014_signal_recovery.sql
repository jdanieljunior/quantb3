BEGIN;

CREATE TABLE IF NOT EXISTS public.signal_batches (
    signal_date date PRIMARY KEY,
    generated_at timestamptz,
    report text,
    negotiation_started_at timestamptz,
    CHECK ((report IS NULL) = (generated_at IS NULL))
);

CREATE TABLE IF NOT EXISTS public.signal_deliveries (
    signal_date date NOT NULL REFERENCES public.signal_batches(signal_date),
    channel text NOT NULL CHECK (channel IN ('telegram', 'email')),
    recipient text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'sending', 'sent', 'failed')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (signal_date, channel, recipient)
);

ALTER TABLE public.signal_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.signal_deliveries ENABLE ROW LEVEL SECURITY;

COMMIT;
