import os
import datetime
from clinic_clock import ZONE
import json
import logging

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

logger = logging.getLogger(__name__)
TOKEN_PATH = os.path.join(BASE_DIR, "token.json")
CLIENT_SECRET_PATH = os.path.join(BASE_DIR, "client_secret.json")

SCOPES = ["https://www.googleapis.com/auth/calendar"]


class GoogleCalendarService:
    def __init__(self):
        self.creds = None
        if os.getenv("GOOGLE_CALENDAR_DISABLED", "").lower() == "true":
            self.service = None
            return
        try:
            self.service = self._authenticate()
        except Exception as e:
            print(f"Calendar not configured: {e}")
            logger.warning(f"Calendar not configured: {e}")
            self.service = None

    def _authenticate(self):
        # The file token.json stores the user's access and refresh tokens, and is
        # created automatically when the authorization flow completes for the first
        # time.
        if os.path.exists(TOKEN_PATH):
            self.creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        # If there are no (valid) credentials available, let the user log in.
        if not self.creds or not self.creds.valid:
            if self.creds and self.creds.expired and self.creds.refresh_token:
                self.creds.refresh(Request())
            else:
                if (
                    os.getenv("GOOGLE_CALENDAR_ALLOW_OAUTH_FLOW", "false").lower()
                    != "true"
                ):
                    raise RuntimeError(
                        "token.json not found or invalid. Set GOOGLE_CALENDAR_ALLOW_OAUTH_FLOW=true locally "
                        "to run browser OAuth, or disable calendar sync in deployment."
                    )
                # Ensure client_secret.json is available
                if not os.path.exists(CLIENT_SECRET_PATH):
                    raise FileNotFoundError(
                        "client_secret.json not found. Please download it from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    CLIENT_SECRET_PATH, SCOPES
                )
                self.creds = flow.run_local_server(port=0)
            # Save the credentials for the next run
            with open(TOKEN_PATH, "w") as token:
                token.write(self.creds.to_json())
        try:
            service = build("calendar", "v3", credentials=self.creds)
            return service
        except HttpError as error:
            print(f"An error occurred while connecting to Google Calendar: {error}")
            return None

    def get_available_slots(
        self, date: datetime.date, duration_minutes: int = 30
    ) -> list:
        if not self.service:
            return []

        if date.weekday() == 6:
            return []
        opening, closing = (10, 15) if date.weekday() == 5 else (9, 18)
        start = datetime.datetime.combine(date, datetime.time(opening), ZONE)
        end = start.replace(hour=closing)

        def boundary(value):
            moment = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
            return moment if moment.tzinfo else moment.replace(tzinfo=ZONE)

        busy = []
        page = None
        while True:
            result = (
                self.service.events()
                .list(
                    calendarId="primary",
                    timeMin=start.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    pageToken=page,
                )
                .execute()
            )
            for event in result.get("items", []):
                if (
                    event.get("status") == "cancelled"
                    or event.get("transparency") == "transparent"
                ):
                    continue
                left, right = event["start"], event["end"]
                busy.append(
                    (
                        boundary(left.get("dateTime") or left["date"]),
                        boundary(right.get("dateTime") or right["date"]),
                    )
                )
            page = result.get("nextPageToken")
            if not page:
                break
        free = []
        step = datetime.timedelta(minutes=duration_minutes)
        while start + step <= end:
            if start > datetime.datetime.now(ZONE) and all(
                right <= start or left >= start + step for left, right in busy
            ):
                free.append(start.strftime("%H:%M"))
            start += step
        return free

    def move_appointment(self, event_id, start):
        if not self.service:
            return False
        times = {
            k: {
                "dateTime": v.replace(tzinfo=ZONE).isoformat(),
                "timeZone": "Asia/Kolkata",
            }
            for k, v in [
                ("start", start),
                ("end", start + datetime.timedelta(minutes=30)),
            ]
        }
        try:
            self.service.events().patch(
                calendarId="primary", eventId=event_id, body=times
            ).execute()
            return True
        except HttpError:
            return False

    def book_appointment(
        self,
        patient_name: str,
        phone: str,
        start_datetime: datetime.datetime,
        reason: str,
        reference: str | None = None,
    ) -> str | None:
        if not self.service:
            return None

        end_datetime = start_datetime + datetime.timedelta(minutes=30)

        event = {
            "summary": "Clinic appointment",
            "start": {
                "dateTime": start_datetime.isoformat(),
                "timeZone": "Asia/Kolkata",  # Or appropriate timezone
            },
            "end": {
                "dateTime": end_datetime.isoformat(),
                "timeZone": "Asia/Kolkata",
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 24 * 60},
                    {"method": "popup", "minutes": 10},
                ],
            },
        }

        if reference:
            event["id"] = reference
        try:
            event = (
                self.service.events().insert(calendarId="primary", body=event).execute()
            )
            return event.get("id")
        except HttpError as error:
            if reference and error.resp.status == 409:
                return reference
            logger.warning("Calendar insert failed (HTTP %s)", error.resp.status)
            return None
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            return None

    def cancel_appointment(self, event_id: str) -> bool:
        if not self.service:
            return False

        try:
            self.service.events().delete(
                calendarId="primary", eventId=event_id
            ).execute()
            print(f"Event {event_id} cancelled successfully.")
            return True
        except HttpError as error:
            if error.resp.status in (404, 410):
                return True
            else:
                print(f"An error occurred while cancelling the appointment: {error}")
            return False
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            return False

    def suggest_best_slot(
        self, date: datetime.date, duration_minutes: int = 30
    ) -> str or None:
        available_slots = self.get_available_slots(date, duration_minutes)
        if available_slots:
            # Return the earliest available slot within business hours
            return available_slots[0]
        return None


if __name__ == "__main__":
    calendar_service = GoogleCalendarService()

    # Example Usage:
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)

    print(
        f"Available slots for today ({today}): {calendar_service.get_available_slots(today)}"
    )  # Will only show slots after current time
    print(
        f"Available slots for tomorrow ({tomorrow}): {calendar_service.get_available_slots(tomorrow)}"
    )

    # To test booking, you'll need to replace these with actual patient data and desired time
    # Ensure client_secret.json is present and authentication is done.
    # try:
    #     # Example booking for tomorrow at 10:00 AM
    #     booking_datetime = datetime.datetime.combine(tomorrow, datetime.time(10, 0, 0))
    #     event_id = calendar_service.book_appointment(
    #         patient_name="John Doe",
    #         phone="123-456-7890",
    #         start_datetime=booking_datetime,
    #         reason="Dental Checkup"
    #     )
    #     print(f"Booked appointment with ID: {event_id}")

    #     if event_id:
    #         # Example cancellation
    #         # print(f"Cancelling appointment with ID {event_id}: {calendar_service.cancel_appointment(event_id)}")
    #         pass
    # except Exception as e:
    #     print(f"Booking/Cancellation test failed: {e}")

    # print(f"Suggested best slot for tomorrow: {calendar_service.suggest_best_slot(tomorrow)}")
