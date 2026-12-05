"""Create fictional clinic records. Run explicitly from the backend directory."""

from datetime import date, datetime, time, timedelta
from pathlib import Path
import secrets

from database import Base, SessionLocal, engine
from models import Appointment, Patient


def seed():
    Base.metadata.create_all(engine)
    services = ["Dental cleaning", "Family medicine consultation", "Dental review"]
    names = ["Asha", "Ira", "Dev", "Ravi", "Tara", "Mira"]
    with SessionLocal.begin() as db:
        for i in range(18):
            email = f"demo-{i + 1:02}@example.invalid"
            existing = db.query(Patient).filter_by(email=email).first()
            if existing:
                for visit in existing.appointments:
                    if visit.created_at is None and visit.start_time:
                        visit.created_at = visit.start_time - timedelta(days=1 + i % 15)
                continue
            patient = Patient(
                name=f"{names[i % 6]} {['Shah', 'Rao', 'Das'][i // 6]}",
                phone_number=f"DEMO-{i + 1:04}",
                email=email,
            )
            day = date.today() + timedelta(days=i // 3 + 1)
            if day.weekday() == 6:
                day += timedelta(days=1)
            start = datetime.combine(
                day,
                time(
                    10 + i % 3,
                    30
                    if (date.today() + timedelta(days=i // 3 + 1)).weekday() == 6
                    else 0,
                ),
            )
            db.add(
                Appointment(
                    patient=patient,
                    start_time=start,
                    end_time=start + timedelta(minutes=30),
                    date=day.isoformat(),
                    time=start.strftime("%H:%M"),
                    reason=services[i % 3],
                    description=services[i % 3],
                    created_at=start - timedelta(days=1 + i % 15),
                    is_confirmed=i % 5 != 0,
                )
            )


if __name__ == "__main__":
    env = Path(__file__).with_name(".env")
    if not env.exists():
        with env.open("x", encoding="utf-8") as config:
            config.write(
                f"ADMIN_USERNAME=admin\nADMIN_PASSWORD={secrets.token_urlsafe(18)}\nJWT_SECRET={secrets.token_urlsafe(48)}\n"
            )
    seed()
    print(
        "Demo register ready. Staff credentials are configured in medical-receptionist/.env."
    )
