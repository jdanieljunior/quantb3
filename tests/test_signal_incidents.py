"""Regressões de entrega e deduplicação dos alertas de sinais."""

import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from src.notify import signal_incidents as incidents


DAY = date(2026, 11, 16)


class SignalIncidentsTest(unittest.TestCase):
    def test_existing_reservation_does_not_send_another_alert(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = None
        with (
            patch.object(incidents, "get_cursor") as db,
            patch.object(incidents, "send_message") as send,
        ):
            db.return_value.__enter__.return_value = cursor
            incidents.report_signal_incident(DAY, "delivery_pending", "E-mail sem confirmação")
        send.assert_not_called()
        self.assertEqual(db.call_count, 1)

    def test_uncertain_delivery_preserves_reservation(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = {"reason": "delivery_pending"}
        with (
            patch.object(incidents, "get_cursor") as db,
            patch.object(incidents, "send_message", side_effect=TimeoutError),
        ):
            db.return_value.__enter__.return_value = cursor
            incidents.report_signal_incident(DAY, "delivery_pending", "E-mail sem confirmação")
        self.assertEqual(db.call_count, 1)

    def test_refused_alert_can_be_retried_and_contains_run_link(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = {"reason": "delivery_pending"}
        with (
            patch.object(incidents, "get_cursor") as db,
            patch.object(incidents, "send_message", return_value=False) as send,
            patch.dict(incidents.os.environ, {
                "GITHUB_REPOSITORY": "jdanieljunior/quantb3",
                "GITHUB_RUN_ID": "123",
                "GITHUB_SERVER_URL": "https://github.com",
            }),
        ):
            db.return_value.__enter__.return_value = cursor
            incidents.report_signal_incident(DAY, "delivery_pending", "Telegram enviado. E-mail pendente.")
        self.assertEqual(cursor.execute.call_args.args[1], ("failed", DAY, "delivery_pending"))
        message = send.call_args.args[0]
        self.assertIn("16/11/2026", message)
        self.assertIn("Telegram enviado. E-mail pendente.", message)
        self.assertIn("https://github.com/jdanieljunior/quantb3/actions/runs/123", message)
        self.assertEqual(send.call_args.kwargs["parse_mode"], "")

    def test_resolution_combines_open_reasons_in_one_message(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = [
            {"reason": "generation_failed"}, {"reason": "delivery_pending"},
        ]
        with (
            patch.object(incidents, "get_cursor") as db,
            patch.object(incidents, "send_message", return_value=True) as send,
        ):
            db.return_value.__enter__.return_value = cursor
            incidents.resolve_signal_incident(DAY)
        send.assert_called_once()
        self.assertIn("Falha na geração, Entrega do relatório pendente", send.call_args.args[0])
        self.assertEqual(
            cursor.execute.call_args.args[1],
            ("sent", DAY, ["generation_failed", "delivery_pending"]),
        )

    def test_resolved_incident_does_not_send_again(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = []
        with (
            patch.object(incidents, "get_cursor") as db,
            patch.object(incidents, "send_message") as send,
        ):
            db.return_value.__enter__.return_value = cursor
            incidents.resolve_signal_incident(DAY)
        send.assert_not_called()
