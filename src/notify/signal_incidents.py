"""Alertas persistentes de incidentes da geração semanal de sinais."""

import logging
import os
from datetime import date

from src.db.connection import get_cursor
from src.notify.telegram_sender import send_message

logger = logging.getLogger(__name__)

REASON_LABELS = {
    "missing_closes": "Aguardando fechamentos válidos",
    "later_execution": "Recuperação exige revisão de operações posteriores",
    "previous_orders_pending": "Aguardando ordens do ciclo anterior",
    "generation_failed": "Falha na geração",
    "recovery_required": "Recuperação do lote pendente",
    "delivery_pending": "Entrega do relatório pendente",
    "generation_window_closed": "Lote pendente após a janela de recuperação",
    "generation_blocked": "Gravação do lote bloqueada",
}


def _execution_url() -> str:
    repository = os.getenv("GITHUB_REPOSITORY")
    run_id = os.getenv("GITHUB_RUN_ID")
    if not repository or not run_id:
        return ""
    server = os.getenv("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    return f"\nExecução: {server}/{repository}/actions/runs/{run_id}"


def _send_notice(message: str) -> bool | None:
    try:
        return send_message(message, parse_mode="", raise_on_uncertain=True)
    except Exception:
        # O provedor pode ter aceitado o envio antes de perdermos a resposta.
        logger.error("Entrega do alerta de sinais sem confirmação. Revisão necessária.")
        return None


def report_signal_incident(signal_date: date, reason: str, detail: str) -> None:
    """Alerta uma vez por lote e motivo, repetindo somente recusas confirmadas."""
    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO signal_incidents (signal_date, reason, detail)
               VALUES (%s, %s, %s)
               ON CONFLICT (signal_date, reason) DO UPDATE
               SET detail = EXCLUDED.detail, updated_at = now(),
                   opened_at = CASE WHEN signal_incidents.resolved_at IS NOT NULL
                                    THEN now() ELSE signal_incidents.opened_at END,
                   alert_status = CASE WHEN signal_incidents.resolved_at IS NOT NULL
                                       THEN 'pending' ELSE signal_incidents.alert_status END,
                   resolution_status = CASE WHEN signal_incidents.resolved_at IS NOT NULL
                                            THEN 'pending' ELSE signal_incidents.resolution_status END,
                   resolved_at = NULL""",
            (signal_date, reason, detail),
        )
        cur.execute(
            """UPDATE signal_incidents SET alert_status = 'sending', updated_at = now()
               WHERE signal_date = %s AND reason = %s AND resolved_at IS NULL
                 AND alert_status IN ('pending', 'failed')
               RETURNING reason""",
            (signal_date, reason),
        )
        claimed = cur.fetchone()
    if claimed is None:
        return

    message = (
        f"🚨 QuantB3 | Sinais de {signal_date:%d/%m/%Y}\n"
        f"Motivo: {REASON_LABELS.get(reason, reason)}\n{detail}{_execution_url()}"
    )
    sent = _send_notice(message)
    if sent is None:
        return
    with get_cursor() as cur:
        cur.execute(
            """UPDATE signal_incidents SET alert_status = %s, updated_at = now()
               WHERE signal_date = %s AND reason = %s AND alert_status = 'sending'""",
            ("sent" if sent else "failed", signal_date, reason),
        )


def resolve_signal_incident(signal_date: date) -> None:
    """Encerra os incidentes do lote e confirma a resolução de alertas entregues."""
    with get_cursor() as cur:
        cur.execute(
            """UPDATE signal_incidents SET resolved_at = now(), updated_at = now()
               WHERE signal_date = %s AND resolved_at IS NULL""",
            (signal_date,),
        )
        cur.execute(
            """UPDATE signal_incidents SET resolution_status = 'sending', updated_at = now()
               WHERE signal_date = %s AND resolved_at IS NOT NULL
                 AND alert_status = 'sent' AND resolution_status IN ('pending', 'failed')
               RETURNING reason""",
            (signal_date,),
        )
        reasons = [row["reason"] for row in cur.fetchall()]
    if not reasons:
        return

    message = (
        f"✅ QuantB3 | Sinais de {signal_date:%d/%m/%Y}\n"
        "Geração e entregas confirmadas. Incidente resolvido.\n"
        f"Motivos encerrados: {', '.join(REASON_LABELS.get(reason, reason) for reason in reasons)}"
        f"{_execution_url()}"
    )
    sent = _send_notice(message)
    if sent is None:
        return
    with get_cursor() as cur:
        cur.execute(
            """UPDATE signal_incidents SET resolution_status = %s, updated_at = now()
               WHERE signal_date = %s AND reason = ANY(%s) AND resolution_status = 'sending'""",
            ("sent" if sent else "failed", signal_date, reasons),
        )
