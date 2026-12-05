from privacy import PrivateText
from clinic_clock import now
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import relationship
from database import Base
import datetime


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(PrivateText("patients.name"), index=True)
    phone_number = Column(PrivateText("patients.phone_number"), unique=True, index=True)
    email = Column(PrivateText("patients.email"), unique=True, index=True)

    appointments = relationship("Appointment", back_populates="patient")
    conversations = relationship("Conversation", back_populates="patient")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    start_time = Column(DateTime, default=datetime.datetime.now)
    end_time = Column(DateTime)
    description = Column(PrivateText("appointments.description"), index=True)
    is_confirmed = Column(Boolean, default=False)
    date = Column(
        String
    )  # Storing date as string for simplicity with current calendar_service
    time = Column(String)  # Storing time as string
    reason = Column(PrivateText("appointments.reason"))  # Storing reason directly
    google_event_id = Column(String, nullable=True)
    doctor = Column(
        String, nullable=False, default="Dr. Nila Rao", server_default="Dr. Nila Rao"
    )
    created_at = Column(DateTime, default=now)
    calendar_reference = Column(String, nullable=True)
    attendance = Column(String, default="scheduled", server_default="scheduled")
    extra_reminder_status = Column(String)
    notifications_consent = Column(Boolean, default=False)
    reminder_status = Column(
        String, nullable=True
    )  # e.g., "pending_reminder", "sent", "failed"
    followup_status = Column(
        String, nullable=True
    )  # e.g., "pending_followup", "sent", "failed"

    patient = relationship("Patient", back_populates="appointments")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"))
    session_id = Column(String, index=True, nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.now)
    sender_type = Column(String, nullable=True)  # 'USER' or 'AI'
    speaker = Column(String)  # 'patient' or 'receptionist'
    message = Column(PrivateText("conversations.message"))

    patient = relationship("Patient", back_populates="conversations")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    role = Column(String, default="staff")
    hashed_password = Column(String)
    created_at = Column(DateTime, default=datetime.datetime.now)


class CallbackRequest(Base):
    __tablename__ = "callback_requests"

    id = Column(Integer, primary_key=True)
    session_id = Column(String, unique=True, nullable=False)
    phone = Column(PrivateText("callback_requests.phone"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.datetime.now)
    completed_at = Column(DateTime, nullable=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True)
    actor = Column(String, nullable=False)
    action = Column(String, nullable=False)
    record_id = Column(Integer)
    created_at = Column(DateTime, default=now)


class TurnMetric(Base):
    __tablename__ = "turn_metrics"
    id = Column(Integer, primary_key=True)
    session_id = Column(String, index=True)
    intent = Column(String)
    language = Column(String)
    latency_ms = Column(Integer)
    booked = Column(Boolean, default=False)
