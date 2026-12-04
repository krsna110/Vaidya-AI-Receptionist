"""Run python -m unittest test_api from the backend directory."""
import os
from datetime import date, timedelta
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

import httpx


class ClinicApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, DATABASE_URL=f"sqlite:///{Path(temp.name) / 'test.db'}",
                   ADMIN_USERNAME="test-staff", ADMIN_PASSWORD="test-only", JWT_SECRET=uuid.uuid4().hex,
                   GROQ_API_KEY="", GEMINI_API_KEY="", GOOGLE_CALENDAR_ALLOW_OAUTH_FLOW="false")
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
                                  cwd=Path(__file__).parent, env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        def stop():
            if os.name == "nt" and server.poll() is None:
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"], check=True, stdout=subprocess.DEVNULL)
            else:
                server.terminate()
            server.wait(timeout=10)
        cls.addClassCleanup(stop)
        cls.client = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False)
        cls.addClassCleanup(cls.client.close)
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Test server exited before startup")
            try:
                if cls.client.get("/health").is_success:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(.15)
        else:
            raise RuntimeError("Test server did not become ready")
        token = cls.client.post("/auth/token", data={"username":"test-staff","password":"test-only"}).raise_for_status().json()
        cls.headers = {"Authorization": "Bearer " + token["access_token"]}

    def setUp(self):
        self.session = uuid.uuid4().hex

    def say(self, message):
        return self.client.post("/webhook", json={"session_id": self.session, "message": message}).raise_for_status().json()

    def test_callback_during_booking(self):
        self.assertIn("name", self.say("Book an appointment")["response"])
        self.assertEqual(self.say("Request a callback")["intent"], "CALLBACK")
        self.assertIn("10-digit", self.say("abc")["response"])
        self.assertIn("staff queue", self.say("0000000000")["response"])
        self.assertIn("contact number", self.say("Demo Visitor")["response"])
        rows = self.client.get("/callbacks", headers=self.headers).raise_for_status().json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["phone"], "0000000000")
        url = f"/callbacks/{rows[0]['id']}/complete"
        self.assertEqual(self.client.post(url).status_code, 401)
        for _ in range(2):
            self.assertTrue(self.client.post(url, headers=self.headers).raise_for_status().json()["completed"])
        self.assertTrue(self.client.get("/callbacks", headers=self.headers).json()[0]["completed_at"])

    def test_booking_reserves_and_cancellation_releases_slot(self):
        day = date.today() + timedelta(days=7)
        if day.weekday() == 6:
            day += timedelta(days=1)

        def slots():
            result = self.client.get("/slots", params={"date": day.isoformat()}, headers=self.headers)
            return result.raise_for_status().json()

        slot = slots()[0]
        for message in ("Book an appointment", "Demo Patient", "0000000002", day.isoformat(), slot, "Dental review"):
            reply = self.say(message)
        self.assertEqual(reply["state"], "CONFIRM")
        self.assertEqual(self.say("yes")["state"], "BOOKED")
        self.assertNotIn(slot, slots())
        self.assertEqual(self.say("cancel")["state"], "CANCELLED")
        self.assertIn(slot, slots())

    def test_staff_records_require_login(self):
        for path in ("/callbacks", "/appointments", "/patients"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_faq_and_date_prompt(self):
        self.assertIn("Sundays", self.say("Clinic hours")["response"])
        for message in ("Book an appointment", "Demo Visitor", "0000000001"):
            response = self.say(message)
        self.assertIn("date", response["response"])
        self.assertIn("valid date", self.say("31 February")["response"])


if __name__ == "__main__":
    unittest.main()
