# Vaidya AI Receptionist project audit

## Major prototype release

The earlier 68/100 review below describes commit 7bff660. Since that review, the project added protected per-doctor slots, confirmed cancellation and rescheduling, timezone-aware calendar comparisons, named accounts and roles, encrypted fields, a staff audit trail, multilingual guide retrieval, explicit callback replies, opt-in WhatsApp adapters, browser voice, patient and staff redesigns, an evaluated no-show model and a Next.js research lab. The executable booking replay covers 108 synthetic sessions; the routing corpus contains 102 authored examples. External provider credentials, microphone recognition on a real device, medical red-flag sensitivity and real-clinic outcomes remain unverified. See the current README for reproduction instructions.

## Earlier audit

Reviewed 5 December 2026 on the clinic-demo-upgrade branch. Scope covers all 59 files tracked at the start of this audit. The new workflow and audit report are additional deliverables. Local databases, secrets, dependencies and Git internals are outside the source inventory.

## College major-project assessment

**68/100** under an illustrative software engineering and applied AI rubric. The clinic workflow is demonstrable end to end. The largest academic gap is the lack of measured AI performance on independent conversations.

| Criterion | Score | Evidence |
|---|---:|---|
| Problem and workflow coverage | 17/20 | A patient can inquire, book, cancel and request front-desk help. Staff can act on requests. |
| Engineering and persistence | 15/20 | Working APIs, persistent state, slot checks and authenticated staff actions. Concurrency and calendar consistency need work. |
| AI and research depth | 9/20 | Provider integration, history, rule-based fallback and date extraction. No measured advantage over the baseline, retrieval system or trained model. |
| Testing and reproducibility | 13/20 | Repeatable seed, isolated API suite, booking assertions, date cases and CI configuration. No load study or held-out multilingual evaluation. |
| Usability and presentation | 14/20 | Two working interfaces and a fictional Indian clinic with fees and a usable register. Patient copy is mostly English and staff analytics are basic. |

## Findings still open

| Priority | Area | Impact and corrective direction |
|---|---|---|
| High | Booking consistency, main.py and models.py | Availability is checked before insertion; the database lacks an active-slot uniqueness constraint. Independent workers can reserve the same time. Migrate existing data, enforce uniqueness for active slots and handle conflicts on commit. |
| High | Cancellation intent, agent.py and main.py | Offline cancellation uses substring matching, and a CANCEL classification can directly change a booked visit. A question about cancellation or a negated instruction could cancel it. Require a separate explicit confirmation. |
| High when calendar is enabled | Calendar service and booking mutations | Offset-aware Google event times are compared with naive local times. Overlap checks can fail and return an empty list. Confirmation checks local availability only, and local cancellation does not remove a synced event. Normalize times and reconcile both systems with retryable sync state. |
| High for real patient use | Identity and storage | Staff share one environment-configured identity. Patients rely on a session identifier. Data is stored in plain SQLite, with no individual staff audit trail or retention controls. Keep demonstrations fictional. |
| Medium | Provider resilience | Gemini runs synchronous SDK work in a thread under an asyncio timeout. A timed-out SDK call can still delay fallback during executor shutdown. Set transport timeouts; validate provider output types before merging fields. |
| Medium | Database portability and time | SQLite-specific connection settings and schema checks limit other engines. Several paths use host-local time for an India-based clinic. Validate a migration path and use an explicit clinic timezone. |
| Medium | Reminders and callbacks | Scheduler records pending statuses. No external reminder delivery or call takes place. Staff complete callbacks manually. Callback storage keeps the latest request per session, so repeat requests do not form a case history. |
| Medium | Evaluation | No representative Hindi/Hinglish corpus, intent or slot-filling scores, provider comparison, or measured human-handoff success. Five test methods establish specific behaviors only. |
| Low | Repository hygiene | Generated graph data predates the upgrades, a duplicate import-time HTTP script remains, and the design mockups are disconnected from the running application. |

## File coverage and evidence

All 59 tracked files were read. All 16 Python sources were parsed, 18 JSON files decoded, seven HTML files parsed, four PNG files passed image integrity checks, and the Render YAML was loaded. Runtime findings come from code inspection and targeted tests. HTML parsing and image integrity checks do not establish browser behavior. The patient and staff callback workflows were also exercised in Edge.

| Files or folder | Review result |
|---|---|
| Root and backend .gitignore | Exclude the environment file, local SQLite database and Python artifacts used here. |
| README.md, DEPLOYMENT.md, backend README.md | Local walkthrough, server entry points and deployment instructions are present. Live cloud deployment was not exercised. |
| render.yaml, Procfile, .python-version, runtime.txt, requirements.txt | Single-service deployment; runtime files specify Python 3.11.9 while the local verification and new CI configuration use 3.13. Several dependencies have open upper bounds. |
| main.py, state.py | Webhook, booking transitions, persistence and staff APIs reviewed. Date prompt and session preservation covered by tests. Shared-state races require further work. |
| models.py, database.py | Schema, session creation, uniqueness and DB settings reviewed. New callback table is additive. Slot uniqueness and schema migrations remain open. |
| agent.py, data/clinic_info.json | Optional providers and offline FAQ routes reviewed against clinic data. No live AI provider evaluation. |
| auth.py, check_env.py | Bearer checks tested. Environment checker now prints presence only and identifies providers as optional. |
| scheduler.py, calendar_service.py | Reminder state changes, OAuth, timestamps, availability and cancellation reviewed. No external delivery test. |
| seed_demo.py, check_db.py | Seed uses fictional identities and skips previously seeded email addresses. The DB check creates missing tables, so it is not a read-only diagnostic. |
| static/chat.html, static/admin.html, static/clinic.css | Patient and staff pages use local assets. Browser test submitted a fictional callback, signed in and marked the request completed. |
| test_api.py | Replaced a fixed-port script with an isolated HTTP suite. It checks protected endpoints, booking and release, invalid dates, callback persistence and completion. |
| test_date_reply.py, test_booking_flow.py, test_webhook.py | Date unit cases run in discovery. Remaining manual scripts now default to the local port. Importing test_webhook no longer sends a request. |
| import httpx.py | Duplicate manual probe sends an HTTP request at import time. Outside normal application and test entry points. |
| graphify-out, including hidden metadata, AST cache, index, manifest, report, graph JSON and HTML | Generated historical snapshots. Parse checks cover the artifacts. They are not used as evidence of current runtime coverage. |
| vaidyai-web design document, four HTML mockups and four PNG screenshots | Reference designs. The served pages live under medical-receptionist/static. |
| .github/workflows/clinic-tests.yml (new) | Installs dependencies, checks package consistency, and runs unittest discovery on push and pull request. |

## Verification and remaining roadmap

Five local unittest methods passed, including an isolated booking through confirmation and cancellation, six date-parser examples in one method, authenticated staff access and the callback lifecycle. Edge exercised the new workflow against the running demo. Live model providers, Google OAuth, real delivery, cloud deployment and sustained concurrent load were not exercised.

For a stronger college evaluation, build a held-out English/Hindi/Hinglish set using fictional conversations, label expected intent and booking fields, and compare the offline baseline with each provider. Report per-language intent accuracy, slot-filling F1, booking completion rate and latency. Keep live-provider measurements separate from offline tests. Other roadmap items still open include tool calling, document retrieval, voice, WhatsApp, multi-doctor scheduling and no-show prediction.
