"""Verifica o lote e as entregas a partir de um agendador externo."""

import os
from datetime import datetime

import requests

from src.db.repositories import get_signal_batch, get_signal_deliveries
from src.jobs.signal_schedule import BRAZIL_TZ, expected_signal_date, signal_deadline
from src.notify.email_sender import configured_email_recipients


def check_signal_batch(now: datetime) -> str | None:
    signal_date = expected_signal_date(now)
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
    try:
        alert = check_signal_batch(datetime.now(BRAZIL_TZ))
    except Exception:
        alert = "QuantB3: monitor independente não conseguiu consultar o estado dos sinais no banco."
    if alert is None:
        print("QuantB3: nenhuma pendência de sinais após a janela de recuperação.")
        return 0
    print(alert)
    webhook = os.getenv("SIGNAL_MONITOR_WEBHOOK_URL")
    if webhook:
        try:
            response = requests.post(webhook, json={"text": alert}, timeout=10)
            if response.ok:
                return 1
        except requests.RequestException:
            pass
        print("QuantB3: falha ao enviar o alerta ao webhook do monitor.")
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
