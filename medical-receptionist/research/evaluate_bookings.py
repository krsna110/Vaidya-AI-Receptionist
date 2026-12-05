"""Replay 108 synthetic multistep visits through the production booking handler in a temporary register."""

import asyncio
from datetime import timedelta
import json
import os
from pathlib import Path
import statistics
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


async def evaluate():
    from main import WebhookRequest, measured_message
    from database import SessionLocal
    from models import Appointment, Patient
    from clinic_clock import now

    output = {}
    durations = []
    samples = 36
    with SessionLocal() as db:
        for idx, (language, openers, confirm) in enumerate(
            [
                (
                    "English",
                    [
                        "Please book a visit",
                        "Book an appointment",
                        "Schedule a checkup",
                    ],
                    "yes",
                ),
                ("Hindi", ["अपॉइंटमेंट चाहिए", "बुक करें", "मुझे मिलना है"], "हाँ"),
                (
                    "Hinglish",
                    [
                        "Appointment chahiye",
                        "Mujhe book karna hai",
                        "Visit schedule karna hai",
                    ],
                    "haan",
                ),
            ]
        ):
            successes = tp = fp = fn = 0
            for n in range(samples):
                index = idx * samples + n
                day = now().date() + timedelta(days=2 + 2 * index)
                if day.weekday() == 6:
                    day += timedelta(days=1)
                when = ["10:00", "11:00", "12:30"][n % 3]
                name = ["Demo Tara", "Demo Ira", "Demo Ravi"][n % 3]
                phone = f"000{index:07}"
                reason = ["Dental review", "Routine visit", "Family medicine"][n % 3]
                messages = [
                    openers[n % 3],
                    name,
                    phone,
                    day.isoformat(),
                    when,
                    reason,
                    confirm,
                ]
                for msg in messages:
                    start = perf_counter()
                    result = await measured_message(
                        WebhookRequest(session_id=f"benchmark-{index}", message=msg), db
                    )
                    durations.append((perf_counter() - start) * 1000)
                row = (
                    db.query(Appointment)
                    .join(Patient)
                    .filter(Patient.phone_number == phone)
                    .first()
                )
                expected = dict(
                    name=name, phone=phone, date=str(day), time=when, reason=reason
                )
                actual = (
                    {}
                    if not row
                    else dict(
                        name=row.patient.name,
                        phone=row.patient.phone_number,
                        date=row.date,
                        time=row.time,
                        reason=row.reason,
                    )
                )
                correct = sum(actual.get(k) == v for k, v in expected.items())
                tp += correct
                fp += len(actual) - correct
                fn += len(expected) - correct
                successes += int(
                    bool(row and row.is_confirmed and result["state"] == "BOOKED")
                )
            output[language] = {
                "conversations": samples,
                "successful": successes,
                "slot_f1": round(2 * tp / (2 * tp + fp + fn), 4),
            }
    return {
        "mode": "offline synthetic replay",
        "by_language": output,
        "turns": len(durations),
        "median_turn_ms": round(statistics.median(durations), 2),
        "p95_turn_ms": round(sorted(durations)[int(0.95 * len(durations))], 2),
    }


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as folder:
        os.environ.update(
            DATABASE_URL=f"sqlite:///{Path(folder) / 'replay.db'}",
            GEMINI_API_KEY="",
            GROQ_API_KEY="",
            REDIS_URL="",
            GOOGLE_CALENDAR_DISABLED="true",
            WHATSAPP_MODE="preview",
        )
        import logging

        logging.disable(logging.WARNING)
        result = asyncio.run(evaluate())
        from database import engine

        engine.dispose()
    (HERE / "booking_metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
