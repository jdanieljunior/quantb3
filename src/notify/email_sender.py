"""Notificacoes por e-mail via Brevo, Resend ou SMTP."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from typing import Optional

import requests

from config.settings import (
    EMAIL_API_KEY,
    EMAIL_FROM,
    EMAIL_PROVIDER,
    EMAIL_SMTP_HOST,
    EMAIL_SMTP_PASSWORD,
    EMAIL_SMTP_PORT,
    EMAIL_TO,
)
from src.db.repositories import get_email_recipients

logger = logging.getLogger(__name__)


def configured_email_recipients() -> list[str]:
    recipients = [row["email"] for row in get_email_recipients(active_only=True)]
    return recipients or ([EMAIL_TO] if EMAIL_TO else [])


def build_html_body(subject: str, body_text: str) -> str:
    """Monta o corpo HTML a partir do texto do relatório.

    O texto é escapado antes de entrar no HTML. Os relatórios são tabelas em
    largura fixa, então ficam em bloco pré-formatado, com fonte monoespaçada e
    quebra de linha preservada.
    """
    title = escape(subject)
    content = escape(body_text)
    return (
        "<!DOCTYPE html>"
        "<html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
        f"<title>{title}</title></head>"
        "<body style=\"margin:0;padding:16px;background:#f4f5f7;"
        "font-family:Arial,Helvetica,sans-serif;color:#1f2933;\">"
        "<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\">"
        "<tr><td align=\"center\">"
        "<table role=\"presentation\" width=\"680\" cellpadding=\"0\" cellspacing=\"0\" "
        "style=\"max-width:680px;width:100%;background:#ffffff;border-radius:6px;\">"
        "<tr><td style=\"padding:14px 20px;background:#1f3a5f;color:#ffffff;"
        "font-size:16px;font-weight:bold;border-radius:6px 6px 0 0;\">"
        f"QuantB3</td></tr>"
        "<tr><td style=\"padding:16px 20px 8px 20px;font-size:14px;font-weight:bold;\">"
        f"{title}</td></tr>"
        "<tr><td style=\"padding:0 20px 20px 20px;\">"
        "<pre style=\"margin:0;padding:12px;background:#f7f9fb;border:1px solid #e1e6ec;"
        "border-radius:4px;font-family:Consolas,'Courier New',monospace;font-size:12px;"
        "line-height:1.45;white-space:pre-wrap;word-wrap:break-word;\">"
        f"{content}</pre></td></tr>"
        "<tr><td style=\"padding:12px 20px;font-size:11px;color:#6b7785;"
        "border-top:1px solid #e1e6ec;\">"
        "Mensagem automática do QuantB3. Não responda a este e-mail.</td></tr>"
        "</table></td></tr></table></body></html>"
    )


def send_email(
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    to_email: Optional[str] = None,
    *,
    raise_on_uncertain: bool = False,
) -> bool:
    """Envia e-mail aos destinatarios ativos configurados no dashboard."""
    recipients = [to_email] if to_email else configured_email_recipients()

    if not recipients:
        logger.warning("No email recipients are configured")
        return False

    provider = EMAIL_PROVIDER.lower()
    if provider not in {"brevo", "resend", "smtp"}:
        logger.error("Unknown email provider: %s", provider)
        return False
    if provider in {"brevo", "resend"} and not EMAIL_API_KEY:
        logger.warning("Email provider API key is missing")
        return False
    if provider == "smtp" and not EMAIL_SMTP_PASSWORD:
        logger.warning("SMTP password is missing")
        return False
    if not EMAIL_FROM:
        logger.warning("Sender email is missing")
        return False

    html_body = body_html or build_html_body(subject, body_text)
    sender = {"brevo": _send_brevo, "resend": _send_resend, "smtp": _send_smtp}[provider]
    results = [
        sender(subject, body_text, html_body, recipient, raise_on_uncertain=raise_on_uncertain)
        for recipient in recipients
    ]
    return all(results)


def _send_brevo(subject: str, body_text: str, body_html: str, recipient: str, *, raise_on_uncertain: bool) -> bool:
    """Envia via Brevo API v3."""
    payload = {
        "sender": {"name": "QuantB3", "email": EMAIL_FROM},
        "to": [{"email": recipient}],
        "subject": subject,
        "htmlContent": body_html,
        "textContent": body_text,
    }
    try:
        response = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            json=payload,
            headers={"accept": "application/json", "api-key": EMAIL_API_KEY, "content-type": "application/json"},
            timeout=30,
        )
        if response.ok:
            logger.info("Email sent via Brevo: %s", subject)
            return True
        if raise_on_uncertain and response.status_code >= 500:
            raise RuntimeError("Brevo não confirmou a entrega")
        logger.error("Brevo error %s: %s", response.status_code, response.text[:200])
    except Exception as error:
        if raise_on_uncertain:
            raise
        logger.error("Brevo exception: %s", error)
    return False


def _send_resend(subject: str, body_text: str, body_html: str, recipient: str, *, raise_on_uncertain: bool) -> bool:
    """Envia via Resend API."""
    payload = {
        "from": f"QuantB3 <{EMAIL_FROM}>",
        "to": [recipient],
        "subject": subject,
        "html": body_html,
        "text": body_text,
    }
    try:
        response = requests.post(
            "https://api.resend.com/emails",
            json=payload,
            headers={"Authorization": f"Bearer {EMAIL_API_KEY}", "Content-Type": "application/json"},
            timeout=30,
        )
        if response.ok:
            logger.info("Email sent via Resend: %s", subject)
            return True
        if raise_on_uncertain and response.status_code >= 500:
            raise RuntimeError("Resend não confirmou a entrega")
        logger.error("Resend error %s: %s", response.status_code, response.text[:200])
    except Exception as error:
        if raise_on_uncertain:
            raise
        logger.error("Resend exception: %s", error)
    return False


def _send_smtp(subject: str, body_text: str, body_html: str, recipient: str, *, raise_on_uncertain: bool) -> bool:
    """Envia via SMTP autenticado, incluindo Yahoo com senha de aplicativo."""
    message = EmailMessage()
    message["From"] = f"QuantB3 <{EMAIL_FROM}>"
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body_text)
    message.add_alternative(body_html, subtype="html")

    accepted = False
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(EMAIL_SMTP_HOST, EMAIL_SMTP_PORT, context=context, timeout=30) as server:
            server.login(EMAIL_FROM, EMAIL_SMTP_PASSWORD)
            server.send_message(message)
            accepted = True
        logger.info("Email sent via SMTP: %s", subject)
        return True
    except Exception as error:
        if accepted:
            return True
        if raise_on_uncertain and not isinstance(
            error, (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused)
        ):
            raise
        logger.error("SMTP exception: %s", error)
        return False


def send_signal_report(report_text: str, signal_date: str, body_html: Optional[str] = None) -> bool:
    return send_email(f"[QuantB3] Sinais {signal_date}", report_text, body_html)


def send_trade_notes(notes_text: str, exec_date: str, body_html: Optional[str] = None) -> bool:
    return send_email(f"[QuantB3] Notas de Negociação {exec_date}", notes_text, body_html)


def send_reconcile_summary(summary: str, reconcile_date: str, body_html: Optional[str] = None) -> bool:
    return send_email(f"[QuantB3] Reconciliação {reconcile_date}", summary, body_html)
