"""Idempotent upgrade for pre-existing prototype registers."""

from sqlalchemy import inspect, text
from privacy import PrivateText


def upgrade(conn):
    if conn.dialect.name == "postgresql":
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS clinic_vectors (digest VARCHAR PRIMARY KEY, embedding vector(384) NOT NULL)"
            )
        )
    columns = {
        "appointments": {
            "date": "VARCHAR",
            "time": "VARCHAR",
            "reason": "VARCHAR",
            "google_event_id": "VARCHAR",
            "reminder_status": "VARCHAR",
            "followup_status": "VARCHAR",
            "doctor": "VARCHAR DEFAULT 'Dr. Nila Rao'",
            "created_at": "TIMESTAMP",
            "calendar_reference": "VARCHAR",
            "attendance": "VARCHAR DEFAULT 'scheduled'",
            "extra_reminder_status": "VARCHAR",
            "notifications_consent": "BOOLEAN DEFAULT FALSE",
        },
        "conversations": {"session_id": "VARCHAR", "sender_type": "VARCHAR"},
        "users": {"role": "VARCHAR DEFAULT 'staff'"},
    }
    for table, additions in columns.items():
        existing = {col["name"] for col in inspect(conn).get_columns(table)}
        for name, declaration in additions.items():
            if name not in existing:
                conn.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
                )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS active_doctor_slot ON appointments(doctor,date,time) WHERE is_confirmed"
        )
    )
    protect = {
        "patients": ["name", "phone_number", "email"],
        "appointments": ["reason", "description"],
        "callback_requests": ["phone"],
        "conversations": ["message"],
        "conversation_states": ["data"],
    }
    for table, fields in protect.items():
        pk = "user_id" if table == "conversation_states" else "id"
        for field in fields:
            column_type = PrivateText(table + "." + field)
            rows = conn.execute(
                text(
                    f"SELECT {pk},{field} FROM {table} WHERE {field} IS NOT NULL AND {field} NOT LIKE 'siv1.%'"
                )
            ).all()
            for key, value in rows:
                conn.execute(
                    text(f"UPDATE {table} SET {field}=:val WHERE {pk}=:key"),
                    {
                        "key": key,
                        "val": column_type.process_bind_param(value, conn.dialect),
                    },
                )
