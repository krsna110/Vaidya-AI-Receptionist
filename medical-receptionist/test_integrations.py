from datetime import date, datetime, timedelta
from types import SimpleNamespace
import os
import unittest
from unittest.mock import MagicMock, patch
from calendar_service import GoogleCalendarService
from messaging import deliver
from noshow import predict


class CalendarTests(unittest.TestCase):
    def test_mixed_offsets_and_all_day_events(self):
        service = GoogleCalendarService.__new__(GoogleCalendarService)
        service.service = MagicMock()
        day = date.today() + timedelta(days=20)
        while day.weekday() > 4:
            day += timedelta(days=1)
        events = service.service.events.return_value.list.return_value.execute
        events.return_value = {
            "items": [
                {
                    "start": {"dateTime": str(day) + "T03:30:00Z"},
                    "end": {"dateTime": str(day) + "T04:00:00Z"},
                }
            ]
        }
        slots = service.get_available_slots(day)
        self.assertNotIn("09:00", slots)
        self.assertIn("09:30", slots)
        events.return_value = {
            "items": [
                {
                    "start": {"date": str(day)},
                    "end": {"date": str(day + timedelta(days=1))},
                }
            ]
        }
        self.assertEqual(service.get_available_slots(day), [])


class ReminderTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_and_consent(self):
        visit = SimpleNamespace(notifications_consent=False)
        self.assertEqual(await deliver(visit, "reminder"), "no_consent")
        visit.notifications_consent = True
        with patch.dict(os.environ, WHATSAPP_MODE="preview"):
            self.assertEqual(await deliver(visit, "reminder"), "preview")

    async def test_transport_with_mock_template(self):
        import httpx

        visit = SimpleNamespace(
            notifications_consent=True,
            patient=SimpleNamespace(phone_number="9000000042"),
            date="2027-01-06",
            time="10:30",
        )
        observed = []

        def handler(req):
            observed.append(req.content.decode())
            return httpx.Response(201, json={"status": "queued"})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.dict(
            os.environ,
            WHATSAPP_MODE="live",
            TWILIO_AUTH_TOKEN="fixture",
            TWILIO_ACCOUNT_SID="fixture",
            TWILIO_WHATSAPP_FROM="whatsapp:+10000000000",
            TWILIO_REMINDER_TEMPLATE="fixture",
        ):
            with patch("messaging.httpx.AsyncClient", return_value=client):
                self.assertEqual(await deliver(visit, "reminder"), "submitted")
        self.assertIn("ContentVariables", observed[0])

    def test_model_inference(self):
        self.assertGreater(predict(14, 0), predict(0, 0))
        self.assertLess(predict(14, 0), 1)
