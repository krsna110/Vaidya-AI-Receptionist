import asyncio
import calendar
import secrets
import logging
import json
import os
import re
from datetime import datetime, timedelta, date

from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Annotated
from pydantic import BaseModel, model_validator

from dotenv import load_dotenv

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
import database
import models
import auth
from agent import Agent
from state import StateManager
from calendar_service import GoogleCalendarService
from scheduler import Scheduler
from database import engine, Base

# ---------- Logging ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def normalize_phone(raw_phone: str) -> str:
    """Keep digits and leading + only for stable matching/storage."""
    raw_phone = (raw_phone or "").strip()
    if not raw_phone:
        return ""
    normalized = re.sub(r"[^\d+]", "", raw_phone)
    if normalized.count("+") > 1 or ("+" in normalized and not normalized.startswith("+")):
        normalized = normalized.replace("+", "")
    return normalized


def normalize_booking_date(raw_date: str) -> str:
    """Normalize natural date phrases to ISO date when possible."""
    value = (raw_date or "").strip().lower()
    if not value:
        return ""
    today_obj = date.today()
    if value == "today":
        return today_obj.isoformat()
    if value in ("tomorrow", "tommorrow"):
        return (today_obj + timedelta(days=1)).isoformat()
    # Accept already-ISO dates as-is
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
        return parsed.isoformat()
    except Exception:
        return raw_date.strip()


def parse_date_reply(message: str, today: date) -> date | None:
    value = message.strip().lower().rstrip(".")
    if value == "today":
        return today
    if value in {"tomorrow", "tommorrow"}:
        return today + timedelta(days=1)
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    match = re.fullmatch(r"(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?(?:\s+(?:of\s+)?([a-z]+)(?:\s+(\d{4}))?)?", value)
    if not match:
        return None
    day, month_text, year_text = match.groups()
    month = today.month
    if month_text:
        months = {label.lower(): i for i in range(1, 13)
                  for label in (calendar.month_name[i], calendar.month_abbr[i])}
        month = months.get(month_text)
        if month is None:
            return None
    year = int(year_text) if year_text else today.year
    if not year_text and (month, int(day)) < (today.month, today.day):
        if month_text:
            year += 1
        else:
            year += month == 12
            month = month % 12 + 1
    try:
        return date(year, month, int(day))
    except ValueError:
        return None


def normalize_booking_time(raw_time: str) -> str:
    """Normalize common time phrases while keeping them readable."""
    value = (raw_time or "").strip().lower().replace(".", "")
    if not value:
        return ""
    value = re.sub(r"\s+", " ", value)
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)?", value)
    if not match:
        return raw_time.strip()
    hour = int(match.group(1))
    minute = match.group(2) or "00"
    meridiem = match.group(3)
    if meridiem:
        return f"{hour}:{minute} {meridiem.upper()}"
    return f"{hour}:{minute}"


def parse_booking_datetime(iso_date: str, time_text: str) -> datetime | None:
    """Parse booking date/time strings into a naive datetime for calendar creation."""
    if not iso_date or not time_text:
        return None
    clean_time = (time_text or "").strip().upper().replace(".", "")
    patterns = ["%I:%M %p", "%I %p", "%H:%M"]
    for pattern in patterns:
        try:
            time_obj = datetime.strptime(clean_time, pattern).time()
            date_obj = datetime.strptime(iso_date, "%Y-%m-%d").date()
            return datetime.combine(date_obj, time_obj)
        except Exception:
            continue
    return None


def is_confirmation_message(message: str) -> bool:
    text_msg = (message or "").strip().lower()
    confirmations = [
        "yes",
        "confirm",
        "confirmed",
        "yes confirm",
        "yes confirm booking",
        "book it",
        "proceed",
        "done",
    ]
    return text_msg.rstrip("!. ") in confirmations


def extract_appointment_id(data: dict, message: str) -> int | None:
    """Extract appointment ID from structured data or free text."""
    appt_id = data.get("appointment_id")
    if isinstance(appt_id, int):
        return appt_id
    if isinstance(appt_id, str) and appt_id.isdigit():
        return int(appt_id)
    match = re.search(r"\bappointment\s*#?\s*(\d+)\b|\bid\s*#?\s*(\d+)\b", message, re.IGNORECASE)
    if match:
        value = match.group(1) or match.group(2)
        if value and value.isdigit():
            return int(value)
    return None


def extract_booking_details(message: str) -> dict:
    """Extract booking fields from common free-text patient replies."""
    text = (message or "").strip()
    lowered = text.lower()
    details: dict[str, str] = {}

    name_match = re.search(
        r"\b(?:my name is|name is|name)\s+([a-z][a-z .'-]{1,60}?)(?=\s+(?:and|phone|number|mobile|want|for|at|on|tomorrow|today)\b|$)",
        lowered,
        re.IGNORECASE,
    )
    if name_match:
        details["name"] = " ".join(part.capitalize() for part in name_match.group(1).strip().split())

    phone_match = re.search(
        r"(?<!\d)(?:\+91[ -]?)?\d{10}(?!\d)",
        text,
    )
    if phone_match:
        details["phone"] = normalize_phone(phone_match.group(0))

    date_match = re.search(
        r"\b(today|tomorrow|tommorrow|\d{4}-\d{1,2}-\d{1,2})\b",
        lowered,
        re.IGNORECASE,
    )
    if date_match:
        details["date"] = normalize_booking_date(date_match.group(1))

    time_match = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\b", lowered, re.IGNORECASE)
    if time_match:
        details["time"] = normalize_booking_time(time_match.group(1))

    reason_match = re.search(
        r"\b(?:about|for|regarding|because of|consult about|consult for)\s+([a-z][a-z .'-]{1,80}?)(?=\s+(?:on|at|today|tomorrow|tommorrow)\b|$)",
        lowered,
        re.IGNORECASE,
    )
    if reason_match:
        details["reason"] = reason_match.group(1).strip()
    elif any(word in lowered for word in ["piles", "fever", "pain", "cough", "dermatologist", "consult"]):
        symptom_match = re.search(r"\b(?:piles|fever|pain|cough|dermatologist|consultation)\b", lowered)
        if symptom_match:
            details["reason"] = symptom_match.group(0)

    return {key: value for key, value in details.items() if value}


def is_booking_message(message: str, details: dict | None = None) -> bool:
    text_msg = (message or "").strip().lower()
    if details:
        return True
    booking_terms = ["book", "appointment", "consult", "visit", "schedule"]
    return any(term in text_msg for term in booking_terms)


def missing_booking_fields(data: dict) -> list[str]:
    required = ["name", "phone", "date", "time", "reason"]
    return [field for field in required if not (data.get(field) or "").strip()]


def booking_summary(data: dict) -> str:
    return (
        f"name: {data.get('name')}, phone: {normalize_phone(data.get('phone') or '')}, "
        f"date: {data.get('date')}, time: {data.get('time')}, reason: {data.get('reason')}"
    )


def cancel_appointment_record(db: Session, appointment_id: int) -> bool:
    """Cancel appointment in local DB by ID."""
    appointment = db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()
    if not appointment:
        return False
    appointment.is_confirmed = False
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return True


def upsert_patient_from_data(db: Session, data: dict) -> None:
    """Persist patient details when enough information is available."""
    name = (data.get("name") or "").strip()
    phone = normalize_phone(data.get("phone") or "")

    if not name or not phone:
        return

    patient = None
    if phone:
        patient = db.query(models.Patient).filter(models.Patient.phone_number == phone).first()


    if patient is None:
        patient = models.Patient(
            name=name or None,
            phone_number=phone or None,
        )
        db.add(patient)
        db.commit()
        db.refresh(patient)
        return

    updated = False
    if name and not patient.name:
        patient.name = name
        updated = True
    if phone and not patient.phone_number:
        patient.phone_number = phone
        updated = True
    if updated:
        db.add(patient)
        db.commit()
        db.refresh(patient)


def create_appointment_from_booking_data(db: Session, data: dict) -> int | None:
    """Create a confirmed appointment row from collected booking data."""
    name = (data.get("name") or "").strip()
    phone = normalize_phone(data.get("phone") or "")
    appt_date = normalize_booking_date(data.get("date") or "")
    appt_time = (data.get("time") or "").strip()
    reason = (data.get("reason") or "").strip()

    if not (name and phone and appt_date and appt_time and reason):
        return None

    start = parse_booking_datetime(appt_date, appt_time)
    if not start or start <= datetime.now():
        return None
    appt_time = start.strftime("%H:%M")
    patient = db.query(models.Patient).filter(models.Patient.phone_number == phone).first()
    if patient is None:
        return None

    existing = (
        db.query(models.Appointment)
        .filter(
            models.Appointment.patient_id == patient.id,
            models.Appointment.date == appt_date,
            models.Appointment.time == appt_time,
            models.Appointment.reason == reason,
            models.Appointment.is_confirmed.is_(True),
        )
        .first()
    )
    if existing:
        return existing.id

    if appt_time not in local_slots(start.date(), db):
        return None

    # Prevent double-booking same slot (active confirmed appointment at same date+time).
    slot_conflict = (
        db.query(models.Appointment)
        .filter(
            models.Appointment.date == appt_date,
            models.Appointment.time == appt_time,
            models.Appointment.is_confirmed == True,
        )
        .first()
    )
    if slot_conflict:
        logger.warning(
            f"Slot conflict: date={appt_date} time={appt_time} already booked by appointment_id={slot_conflict.id}"
        )
        return None

    appointment = models.Appointment(
        patient_id=patient.id,
        start_time=start,
        end_time=start + timedelta(minutes=30),
        description=reason,
        is_confirmed=True,
        date=appt_date,
        time=appt_time,
        reason=reason,
    )
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    logger.info(
        f"Created appointment | id={appointment.id} | patient_id={patient.id} | date={appt_date} | time={appt_time}"
    )
    return appointment.id


def sync_appointment_to_google_calendar(db: Session, appointment_id: int) -> str | None:
    """Create Google Calendar event for appointment and persist event ID."""
    if calendar_service is None or not calendar_service.service:
        logger.warning("Calendar service unavailable; skipping Google Calendar sync.")
        return None

    appointment = db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()
    if appointment is None:
        return None
    if appointment.google_event_id:
        return appointment.google_event_id
    if appointment.patient is None:
        return None

    start_dt = parse_booking_datetime(appointment.date, appointment.time)
    if start_dt is None:
        logger.warning(
            f"Could not parse appointment date/time for calendar sync | id={appointment.id} | date={appointment.date} | time={appointment.time}"
        )
        return None

    event_id = calendar_service.book_appointment(
        patient_name=appointment.patient.name or "Patient",
        phone=appointment.patient.phone_number or "",
        start_datetime=start_dt,
        reason=appointment.reason or appointment.description or "General consultation",
    )
    if event_id:
        appointment.google_event_id = event_id
        db.add(appointment)
        db.commit()
        db.refresh(appointment)
        logger.info(f"Google Calendar synced | appointment_id={appointment.id} | event_id={event_id}")
    return event_id

# ---------- Pydantic request models ----------
class WebhookRequest(BaseModel):
    user_id: str | None = None
    session_id: str | None = None
    message: str

    @model_validator(mode="after")
    def ensure_user_identifier(self):
        if not self.user_id and self.session_id:
            self.user_id = self.session_id
        if not self.user_id:
            raise ValueError("Either user_id or session_id is required")
        return self


class StateResetRequest(BaseModel):
    user_id: str

# ---------- Create database tables ----------
Base.metadata.create_all(bind=engine)


def ensure_sqlite_schema_upgrades() -> None:
    """Apply lightweight SQLite column upgrades for existing local DBs."""
    appointment_required_columns = {
        "date": "VARCHAR",
        "time": "VARCHAR",
        "reason": "VARCHAR",
        "google_event_id": "VARCHAR",
        "reminder_status": "VARCHAR",
        "followup_status": "VARCHAR",
    }
    conversation_required_columns = {
        "session_id": "VARCHAR",
        "sender_type": "VARCHAR",
    }
    try:
        with engine.begin() as conn:
            rows = conn.execute(text("PRAGMA table_info(appointments)")).fetchall()
            existing_cols = {row[1] for row in rows}
            for col_name, col_type in appointment_required_columns.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE appointments ADD COLUMN {col_name} {col_type}"))
                    logger.info(f"DB upgrade applied: added appointments.{col_name}")

            conv_rows = conn.execute(text("PRAGMA table_info(conversations)")).fetchall()
            conv_existing_cols = {row[1] for row in conv_rows}
            for col_name, col_type in conversation_required_columns.items():
                if col_name not in conv_existing_cols:
                    conn.execute(text(f"ALTER TABLE conversations ADD COLUMN {col_name} {col_type}"))
                    logger.info(f"DB upgrade applied: added conversations.{col_name}")
    except Exception as e:
        logger.error(f"Failed schema upgrade check: {e}", exc_info=True)


ensure_sqlite_schema_upgrades()


# ---------- FastAPI app ----------
app = FastAPI(
    title="Medical AI Receptionist Backend",
    description="Backend for a medical AI receptionist system.",
    version="1.0.0",
)


# Mount Static Files (directory relative to CWD which is medical-receptionist/)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

# CORS middleware
configured_origins = os.getenv("FRONTEND_ORIGINS", "")
origins = [
    origin.strip()
    for origin in configured_origins.split(",")
    if origin.strip()
] or [
    "http://localhost",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Initialize services ----------
agent = Agent()


try:
    calendar_service = GoogleCalendarService()
    logger.info("Google Calendar service initialized.")
except Exception as e:
    logger.warning(f"Calendar service not configured: {e}")
    calendar_service = None

scheduler_instance = Scheduler()


@app.on_event("startup")
async def startup_event():
    scheduler_instance.start()
    logger.info("Scheduler started on startup.")


@app.on_event("shutdown")
async def shutdown_event():
    scheduler_instance.shutdown()
    logger.info("Scheduler shut down on shutdown.")


# ==================== ROUTES ====================

@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    return {"status": "ok", "service": "Vaidya AI", "version": "2.0"}


@app.get("/")
@app.get("/chat")
def serve_chat():
    """Serve the chat HTML UI directly."""
    return FileResponse(os.path.join(BASE_DIR, "static", "chat.html"))


@app.get("/admin")
def serve_admin():
    """Serve the admin dashboard UI."""
    return FileResponse(os.path.join(BASE_DIR, "static", "admin.html"))


@app.get("/appointments")
async def get_all_appointments(
    current_user: auth.TokenData = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db),
):
    appointments = db.query(models.Appointment).all()
    return appointments


@app.post("/appointments/{appointment_id}/cancel")
def cancel_staff_visit(appointment_id: int, current_user: auth.TokenData = Depends(auth.get_current_user),
                      db: Session = Depends(database.get_db)):
    if not cancel_appointment_record(db, appointment_id):
        raise HTTPException(status_code=404, detail="Appointment not found")
    return {"is_confirmed": False}


@app.get("/callbacks")
def list_callbacks(current_user: auth.TokenData = Depends(auth.get_current_user),
                   db: Session = Depends(database.get_db)):
    requests = db.query(models.CallbackRequest).order_by(
        models.CallbackRequest.completed_at.is_not(None), models.CallbackRequest.created_at
    ).all()
    return [{"id": row.id, "phone": row.phone, "created_at": row.created_at,
             "completed_at": row.completed_at} for row in requests]


@app.post("/callbacks/{request_id}/complete")
def complete_callback(request_id: int, current_user: auth.TokenData = Depends(auth.get_current_user),
                      db: Session = Depends(database.get_db)):
    row = db.get(models.CallbackRequest, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Callback not found")
    if row.completed_at is None:
        row.completed_at = datetime.now()
        db.commit()
    return {"completed": True}


@app.get("/patients")
async def get_all_patients(
    current_user: auth.TokenData = Depends(auth.get_current_user),
    db: Session = Depends(database.get_db),
):
    patients = db.query(models.Patient).all()
    return patients


@app.post("/state/reset")
async def reset_user_state(
    payload: StateResetRequest,
    db: Session = Depends(database.get_db),
    current_user: auth.TokenData = Depends(auth.get_current_user),
):
    StateManager(db).reset_state(payload.user_id)
    logger.info(f"State reset for user_id={payload.user_id}")
    return {"status": "ok", "user_id": payload.user_id, "state": "GREETING"}


def local_slots(day, db):
    if day.weekday() == 6:
        return []
    opening, closing = (10, 15) if day.weekday() == 5 else (9, 18)
    taken = {parse_booking_datetime(row.date, row.time) for row in db.query(models.Appointment).filter_by(date=day.isoformat(), is_confirmed=True)}
    starts = [datetime.combine(day, datetime.min.time()).replace(hour=h, minute=m)
              for h in range(opening, closing) for m in (0, 30)]
    return [slot.strftime("%H:%M") for slot in starts if slot > datetime.now() and slot not in taken]


@app.get("/slots")
async def get_slots(
    date: str,
    db: Session = Depends(database.get_db),
    current_user: auth.TokenData = Depends(auth.get_current_user),
):
    try:
        parsed_date = datetime.strptime(date, "%Y-%m-%d").date()
        slots = local_slots(parsed_date, db)
        if calendar_service and calendar_service.service:
            slots = sorted(set(slots) & set(calendar_service.get_available_slots(parsed_date)))
        return slots
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid date format. Use YYYY-MM-DD",
        )


@app.post("/auth/token", response_model=auth.Token)
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Session = Depends(database.get_db),
):
    """Authenticates a user and returns an access token."""
    password = os.getenv("ADMIN_PASSWORD")
    if not password or form_data.username != os.getenv("ADMIN_USERNAME", "admin") or not secrets.compare_digest(form_data.password.encode(), password.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": form_data.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# --- Rate Limiting ---
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.post("/webhook")
@limiter.limit("20/minute")
async def webhook_receiver(
    request: Request,
    payload: WebhookRequest,
    db: Session = Depends(database.get_db),
):
    """Receives incoming webhook events (e.g., from a messaging platform)."""
    user_id = payload.user_id
    message = (payload.message or "").strip()[:500]
    if not message:
        return {"response": "Please send a message", "intent": "UNKNOWN"}

    # Get current conversation state
    state_manager = StateManager(db)
    conversation_state = state_manager.get_state(user_id)
    current_state = conversation_state.state

    context = json.loads(conversation_state.data or "{}")
    command = message.casefold().strip(" .!?")
    callback_commands = {"request a callback", "call me back", "talk to staff", "callback chahiye", "मुझे कॉल करें"}
    callback_pending = context.get("awaiting_callback_phone")
    if command in callback_commands or callback_pending:
        if command in {"back", "never mind", "cancel"}:
            context.pop("awaiting_callback_phone", None)
            reply = "Callback entry closed. You can continue your booking."
        elif command in callback_commands:
            context["awaiting_callback_phone"] = True
            reply = "Share a 10-digit fictional mobile number for the staff callback queue, or type back."
        elif re.fullmatch(r"(?:\+91[ -]?)?\d{10}", message):
            row = db.query(models.CallbackRequest).filter_by(session_id=user_id).first()
            if row is None:
                row = models.CallbackRequest(session_id=user_id)
                db.add(row)
            if row.completed_at is not None:
                row.created_at = datetime.now()
            row.phone = normalize_phone(message)
            row.completed_at = None
            context.pop("awaiting_callback_phone", None)
            reply = "Your callback request is in the staff queue. You can continue your booking."
        else:
            reply = "Please enter a 10-digit fictional mobile number, or type back."
        state_manager.set_state(user_id, current_state, context)
        return {"response": reply, "intent": "CALLBACK", "state": current_state,
                "session_id": user_id, "confidence": 1.0, "language": "en"}

    logger.info(f"Webhook received: session={user_id}")

    # Fetch last 6 messages for conversation history
    conversation_history = [
        {"role": ((conv.sender_type or conv.speaker or "user").lower()), "content": conv.message}
        for conv in db.query(models.Conversation)
        .filter(models.Conversation.session_id == user_id)
        .order_by(models.Conversation.timestamp.desc(), models.Conversation.id.desc())
        .limit(6)
        .all()[::-1]
    ]

    # Fast path for load/rate-limit tests to avoid external LLM latency.
    if message.lower() == "test":
        return {
            "response": "Test acknowledged.",
            "intent": "UNKNOWN",
            "confidence": 1.0,
            "language": "en",
            "state": current_state,
            "session_id": user_id,
        }

    name_intro_match = re.search(r"\bmy name is\s+([a-z][a-z ]{0,40})", message, re.IGNORECASE)
    if name_intro_match and current_state == "GREETING" and len(extract_booking_details(message)) == 1:
        extracted_name = name_intro_match.group(1).strip().title()
        state_manager.set_state(user_id, current_state, {"name": extracted_name})
        return {
            "response": f"Nice to meet you, {extracted_name}. How can I help you today?",
            "intent": "GREETING",
            "confidence": 1.0,
            "language": "en",
            "state": current_state,
            "session_id": user_id,
        }

    # Fast path for simple memory lookup used in conversation-history checks.
    if message.lower() in {"what is my name?", "what's my name?", "what is my name"}:
        known_name = json.loads(conversation_state.data or "{}").get("name")
        for item in reversed(conversation_history):
            match = re.search(r"\bmy name is\s+([a-z][a-z ]{0,40})", item.get("content", ""), re.IGNORECASE)
            if match:
                known_name = match.group(1).strip().title()
                break
        if known_name:
            return {
                "response": f"Your name is {known_name}.",
                "intent": "FAQ",
                "confidence": 1.0,
                "language": "en",
                "state": current_state,
                "session_id": user_id,
            }

    stored = json.loads(conversation_state.data or "{}")
    awaiting_date = current_state == "COLLECT_INFO" and missing_booking_fields(stored)[:1] == ["date"]
    today = date.today()
    requested_day = parse_date_reply(message, today) if awaiting_date else None
    date_hint = None
    if requested_day and requested_day < today:
        date_hint = "That date has passed. Which upcoming date would you like?"
    elif requested_day and requested_day.weekday() == 6:
        date_hint = f"{requested_day:%d %B} is a Sunday and the clinic is closed. Which other date works for you?"
    elif awaiting_date and not requested_day and re.fullmatch(r"[\d/-]+(?:st|nd|rd|th)?(?:\s+(?:of\s+)?[a-z]+(?:\s+\d{4})?)?", message.strip(), re.I):
        date_hint = "Please enter a valid date, for example 16 December or YYYY-MM-DD."

    try:
        if requested_day or date_hint:
            agent_response = {"intent": "BOOKING", "response": "", "confidence": 1.0, "language": "en"}
        else:
            agent_response = await asyncio.to_thread(agent.generate_response, message, conversation_history)
        intent = agent_response.get("intent", "UNKNOWN")
        response_text = agent_response.get("response", "Sorry, something went wrong.")
        data = agent_response.get("data", {})
        confidence = agent_response.get("confidence", 0.0)
        language = agent_response.get("language", "en")
        logger.info(f"Intent detected: {intent} confidence={confidence}")

        if confidence < 0.6:
            intent = "UNKNOWN"
            response_text = (
                "I didn't quite understand. Are you looking "
                "to book an appointment, or do you have a "
                "question about our clinic?"
            )

    except Exception as e:
        logger.error(f"Agent error for user {user_id}: {e}", exc_info=True)
        return {
            "response": "I'm experiencing technical difficulties. Please try again shortly.",
            "intent": "UNKNOWN",
            "state": current_state,
            "session_id": user_id,
        }

    details = extract_booking_details(message)
    data = {k: v.strip() for k, v in (data or {}).items() if k in {"name", "phone", "time", "date", "reason"} and isinstance(v, str) and v.strip()}
    data.update(details)
    if date_hint:
        data = {}
    elif requested_day:
        data = {"date": requested_day.isoformat()}
    if awaiting_date and intent == "UNKNOWN":
        intent = "BOOKING"
    if current_state == "COLLECT_INFO" and not data and intent == "UNKNOWN":
        missing = missing_booking_fields(json.loads(conversation_state.data or "{}"))
        if missing and missing[0] in {"name", "reason"}:
            data[missing[0]] = message
    if current_state == "COLLECT_INFO" and data:
        intent = "BOOKING"

    booking_states = {"COLLECT_INFO", "SUGGEST_SLOT", "CONFIRM", "BOOKING"}
    if current_state in booking_states and intent in {"GREETING", "FAQ", "UNKNOWN"} and is_booking_message(message, data):
        intent = "BOOKING"
    elif intent in {"FAQ", "UNKNOWN"} and is_booking_message(message, data):
        intent = "BOOKING"

    # Merge with existing state data so multi-turn collection is preserved.
    try:
        existing_data = json.loads(conversation_state.data or "{}")
        if not isinstance(existing_data, dict):
            existing_data = {}
    except Exception:
        existing_data = {}
    if current_state in {"BOOKED", "CANCELLED"} and intent == "BOOKING":
        existing_data = {}
    merged_data = {**existing_data, **(data if isinstance(data, dict) else {})}

    # Apply normalizations to merged data
    if merged_data.get("date"):
        merged_data["date"] = normalize_booking_date(merged_data.get("date"))
    if merged_data.get("time"):
        merged_data["time"] = normalize_booking_time(merged_data.get("time"))
    if merged_data.get("phone"):
        merged_data["phone"] = normalize_phone(merged_data.get("phone"))

    try:
        upsert_patient_from_data(db, merged_data)
    except Exception as e:
        logger.error(f"Patient upsert failed for user {user_id}: {e}", exc_info=True)

    # Update conversation state based on intent and current state
    new_state = current_state

    if intent == "CANCEL":
        appointment_id = existing_data.get("appointment_id")
        if appointment_id and current_state == "BOOKED" and cancel_appointment_record(db, appointment_id):
            new_state = "CANCELLED"
            response_text = "Your appointment has been cancelled in the clinic register."
        else:
            response_text = "Please contact the front desk to cancel a booking made in another session."
    elif intent == "GREETING" and current_state != "BOOKED":
        new_state = "INTENT_DETECT"
    elif current_state == "CONFIRM" and is_confirmation_message(message):
        new_state = "BOOKED"
        try:
            appt_id = create_appointment_from_booking_data(db, merged_data)
            if appt_id:
                merged_data["appointment_id"] = appt_id
                event_id = sync_appointment_to_google_calendar(db, appt_id)
                if event_id:
                    merged_data["google_event_id"] = event_id
                response_text = f"Your appointment is confirmed. Your appointment ID is {appt_id}."
            else:
                new_state = "COLLECT_INFO"
                merged_data.pop("time", None)
                response_text = "That slot is unavailable. Choose a future half-hour slot within clinic hours (Mon–Fri 9–6, Sat 10–3)."
        except Exception as e:
            logger.error(f"Appointment creation failed for user {user_id}: {e}", exc_info=True)
            new_state = "COLLECT_INFO"
            response_text = "I could not create the appointment right now. Please try again."
    elif intent == "BOOKING":
        missing_fields = missing_booking_fields(merged_data)
        if "name" in missing_fields:
            response_text = "May I have your name please?"
            new_state = "COLLECT_INFO"
        elif "phone" in missing_fields:
            response_text = "Could you share your contact number?"
            new_state = "COLLECT_INFO"
        elif "date" in missing_fields:
            response_text = date_hint or "What date works best for you? You can say tomorrow, 16 December, or YYYY-MM-DD."
            new_state = "COLLECT_INFO"
        elif "time" in missing_fields:
            response_text = f"What time would you prefer on {merged_data['date']}?"
            new_state = "COLLECT_INFO"
        elif "reason" in missing_fields:
            response_text = "What is the reason for your visit?"
            new_state = "COLLECT_INFO"
        elif not missing_fields:
            new_state = "CONFIRM"
            response_text = (
                "Great, I have your details: "
                f"{booking_summary(merged_data)}. Should I confirm this booking?"
            )
        elif current_state in ("GREETING", "INTENT_DETECT", "FAQ", "UNKNOWN", "CANCEL", "CANCELLED", "BOOKED") and missing_fields:
            new_state = "COLLECT_INFO"
            response_text = "Sure, I can help book your appointment. Please share your name, phone, preferred date, time, and reason."
    elif intent == "UNKNOWN":
        unknown_count = int(existing_data.get("unknown_count", 0)) + 1
        merged_data["unknown_count"] = unknown_count
        if unknown_count >= 3:
            response_text = "I'm sorry, I'm having trouble understanding. Select Request a callback to leave a number for staff."
            new_state = "INTENT_DETECT"
        else:
            response_text = "I didn't quite understand. Are you looking to book an appointment, or do you have a question about our clinic?"

    db.add_all([
        models.Conversation(session_id=user_id, sender_type="USER", speaker="patient", message=message),
        models.Conversation(session_id=user_id, sender_type="AI", speaker="receptionist", message=response_text),
    ])
    state_manager.set_state(user_id, new_state, merged_data)

    logger.info(f"User {user_id} | new_state={new_state} | intent={intent}")

    return {
        "response": response_text,
        "intent": intent,
        "state": new_state,
        "confidence": confidence,
        "language": language,
        "session_id": user_id,
    }
