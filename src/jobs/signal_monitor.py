"""Verifica o lote e as entregas a partir de um agendador externo."""

from datetime import datetime

from src.db.repositories import get_signal_batch, get_signal_deliveries, oldest_missing_signal_date
from src.jobs.signal_schedule import BRAZIL_TZ, expected_signal_date, signal_deadline
from src.notify.email_sender import configured_email_recipients
from src.notify.signal_incidents import report_signal_incident, resolve_signal_incident


def check_signal_batch(now: datetime) -> str | None:
    signal_date = oldest_missing_signal_date(expected_signal_date(now))
    if now < signal_deadline(signal_date):
        return None

    batch = get_signal_batch(signal_date)
    if batch["report"] is None:
        if batch["has_signals"]:
            return None  # Lote anterior à migração, sem histórico de entrega por destinatário.
        return f"QuantB3: lote de sinais de {signal_date:%d/%m/%Y} ausente após a janela de recuperação."

    statuses = get_signal_deliveries(signal_date)
    pending = []
    if statuses.get(("telegram", "")) != "sent":
        pending.append("Telegram")
    recipients = configured_email_recipients()
    if not recipients or any(statuses.get(("email", email)) != "sent" for email in recipients):
        pending.append("e-mail")
    if pending:
        channels = " e ".join(pending)
        return f"QuantB3: lote de {signal_date:%d/%m/%Y} gerado com entrega pendente por {channels}."
    return None


def main() -> int:
    now = datetime.now(BRAZIL_TZ)
    try:
        signal_date = oldest_missing_signal_date(expected_signal_date(now))
        alert = check_signal_batch(now)
    except Exception:
        print("QuantB3: monitor independente não conseguiu consultar o estado dos sinais no banco.")
        return 2
    if alert is None:
        if now >= signal_deadline(signal_date):
            resolve_signal_incident(signal_date)
        print("QuantB3: nenhuma pendência de sinais após a janela de recuperação.")
        return 0
    print(alert)
    reason = "missing_closes" if get_signal_batch(signal_date)["report"] is None else "delivery_pending"
    report_signal_incident(signal_date, reason, alert)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
