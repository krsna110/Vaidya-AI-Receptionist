# Vaidya AI Receptionist

Run the clinic locally with Python 3.13 and PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r medical-receptionist/requirements.txt
cd medical-receptionist
..\.venv\Scripts\python seed_demo.py
..\.venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/chat for reception or http://127.0.0.1:8000/admin for the staff register. The seed command creates 18 fictional patients and appointments and skips previously seeded identities. It creates a private `.env` on first use. Read the local `ADMIN_PASSWORD` value to sign in as `admin`. If you already have an environment file, configure `ADMIN_PASSWORD` and `JWT_SECRET` there.

Try “Clinic hours”, “Services and fees”, or “Book an appointment”. Choose an available half-hour visit during clinic hours. After confirmation you can cancel the visit in the same chat. The register uses SQLite, stored locally in `medical-receptionist/sql_app.db`. Use fictional details in this demonstration.

Gemini and Groq are optional providers configured with `GEMINI_API_KEY` and `GROQ_API_KEY`. Without credentials, reception uses local booking rules and clinic information. Google Calendar requires separate OAuth setup. Reminder jobs update local status only.

Select **Request a callback** during a conversation, then enter a fictional number. Staff can review the queue and mark calls complete from the staff desk. Typing **back** exits the number prompt and preserves booking progress.

Run the regression suite from the backend directory with `python -m unittest discover -v` in the project virtual environment. The HTTP suite launches a temporary server and database. See [the project audit](PROJECT-AUDIT.md) for coverage and open findings.
