"""E-mails do QuantB3 saem com corpo HTML escapado e versão em texto simples."""

from unittest.mock import MagicMock, patch

from src.notify import email_sender as es


def test_build_html_body_escapa_texto_e_mantem_conteudo():
    html = es.build_html_body("[QuantB3] Sinais", "<script>x</script> & PETR4 | 10")
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt; &amp; PETR4 | 10" in html
    assert "<pre" in html and "<!DOCTYPE html>" in html


def test_resend_envia_html_e_texto(monkeypatch):
    monkeypatch.setattr(es, "EMAIL_PROVIDER", "resend")
    monkeypatch.setattr(es, "EMAIL_API_KEY", "k")
    monkeypatch.setattr(es, "EMAIL_FROM", "bot@example.com")
    resp = MagicMock(ok=True, status_code=200)
    with patch.object(es.requests, "post", return_value=resp) as post:
        assert es.send_email("[QuantB3] Teste", "linha 1\nlinha 2", to_email="dest@example.com")
    payload = post.call_args.kwargs["json"]
    assert payload["text"] == "linha 1\nlinha 2"
    assert "<pre" in payload["html"] and "linha 2" in payload["html"]


def test_brevo_envia_htmlcontent_e_textcontent(monkeypatch):
    monkeypatch.setattr(es, "EMAIL_PROVIDER", "brevo")
    monkeypatch.setattr(es, "EMAIL_API_KEY", "k")
    monkeypatch.setattr(es, "EMAIL_FROM", "bot@example.com")
    resp = MagicMock(ok=True, status_code=201)
    with patch.object(es.requests, "post", return_value=resp) as post:
        assert es.send_email("[QuantB3] Teste", "a <b>", to_email="dest@example.com")
    payload = post.call_args.kwargs["json"]
    assert payload["textContent"] == "a <b>"
    assert "a &lt;b&gt;" in payload["htmlContent"]


def test_smtp_envia_multipart_com_html(monkeypatch):
    monkeypatch.setattr(es, "EMAIL_PROVIDER", "smtp")
    monkeypatch.setattr(es, "EMAIL_SMTP_PASSWORD", "senha")
    monkeypatch.setattr(es, "EMAIL_FROM", "bot@example.com")
    monkeypatch.setattr(es, "EMAIL_SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(es, "EMAIL_SMTP_PORT", 465)
    server = MagicMock()
    smtp = MagicMock()
    smtp.__enter__.return_value = server
    with patch.object(es.smtplib, "SMTP_SSL", return_value=smtp):
        assert es.send_email("[QuantB3] Teste", "texto", to_email="dest@example.com")
    sent = server.send_message.call_args.args[0]
    assert sent.get_body(("plain",)).get_content().strip() == "texto"
    assert "<pre" in sent.get_body(("html",)).get_content()
