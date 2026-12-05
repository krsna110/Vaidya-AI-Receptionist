# Deployment and integrations

## Local and container deployments

The default server uses SQLite. The compose stack builds the Next.js research page and starts FastAPI, PostgreSQL with pgvector, and Redis. Alembic upgrades old demo registers and creates new tables. Redis stores encrypted session snapshots and shared rate limits. One server worker owns the scheduler.

Before upgrading an existing register, back up the database and its encryption key. SQLite generates `.clinic-data.key` beside the database. Preserve this file across restarts. Set `CLINIC_DATA_KEY` for PostgreSQL; the value must be URL-safe base64 for 64 random bytes. Keys, OAuth files, raw training data and runtime databases belong outside Git. The app encrypts patient identifiers, notes, callback phone numbers, message bodies and saved conversation fields. Equality indexes reveal repeated values. Original backups and SQLite free pages can retain older plaintext.

For Docker, set `POSTGRES_PASSWORD`, `CLINIC_DATA_KEY` and the staff credentials. Use a URL-safe database password. Supply bootstrap credentials in `medical-receptionist/.env`. Run `docker compose up --build -d`, then `docker compose exec clinic python seed_demo.py`. To download the pinned multilingual encoder, run `docker compose exec clinic python semantic_search.py` and restart the clinic service. Mount the model directory for reuse between container replacements. Local retrieval works without this download.

For separate clinic organizations use distinct compose projects, database volumes, Redis instances, signing keys, data keys, ports and provider credentials. The demo organization contains Pune Central and Pune West locations that share a staff register. The app does not claim a shared-database tenant boundary. Set `CLINIC_PORT` on each stack. For Render, mount a persistent disk for SQLite and the key. The Python-only deployment serves reception and staff; use the Docker build to include the Next.js lab.

## Optional services

| Integration | Configuration and behavior |
|---|---|
| Gemini / Groq | Set `GEMINI_API_KEY`, `GROQ_API_KEY`, and optionally `GEMINI_MODEL` or `GROQ_MODEL`. The typed tool planner selects an intent; application handlers validate dates, identity and confirmations. |
| Google Calendar | Supply local OAuth token and client secrets or explicitly enable the interactive OAuth flow. Availability uses India time and handles all-day events. A synced event moves or cancels with the visit. Set `GOOGLE_CALENDAR_DISABLED=true` for offline testing. A single configured calendar acts as a shared availability constraint. |
| WhatsApp | Defaults to local preview. Live outbound requires explicit per-visit opt-in, `WHATSAPP_MODE=live`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, and approved template SIDs in `TWILIO_REMINDER_TEMPLATE` and `TWILIO_FOLLOWUP_TEMPLATE`. Templates receive date and time as parameters 1 and 2. Submitted status is provider acceptance. For inbound, set `TWILIO_WEBHOOK_URL` to the exact public HTTPS endpoint ending in `/whatsapp/inbound`, then configure the provider to POST there. Incoming signatures are verified; STOP disables reminders for matching visits. |
| Voice | Reception supports the browser speech recognition and synthesis APIs where available. Recognition may use the browser vendor’s speech service. Type messages when microphone permission is unavailable. |
| Emergency routing | Red-flag phrases interrupt the booking flow and display India's emergency number. This is a phrase-based routing aid with limited coverage; it does not diagnose conditions or dispatch an ambulance. [Government ERSS reference](https://www.mha.gov.in/emergency-response-support-system-erss) |

Scheduled reminders run at 09:00 India time for the following day, an extra reminder at 09:05 two days ahead for consenting bookings whose research estimate reaches 28%, and follow-ups at 18:00 for the day of the visit. The staff register, clinic hours and holidays are controlled by the backend; set the CLINIC_INFO_PATH environment variable to mount an organization-specific directory file, or use the default doctor and site definitions in `data/clinic_info.json`. Treat the prototype as a fictional demo until privacy, operational monitoring, provider delivery and independent performance have been assessed.
