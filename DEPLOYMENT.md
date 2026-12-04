# Hosting the clinic demo

The FastAPI process serves the reception page, staff desk and API from one origin. The `vaidyai-web` folder contains design references.

The Render blueprint uses `medical-receptionist` as its working directory. Set `ADMIN_PASSWORD` privately and mount a persistent disk at `/var/data` for the SQLite register. The blueprint requests a paid disk-backed service when you deploy it. This repository can also run locally with the setup in [the project README](README.md).

Run a single Uvicorn worker so the scheduler starts once. To populate a new demo database, run `python seed_demo.py` against that database. A new database otherwise starts empty.

After startup, check `/health` for `"status":"ok"`, open `/chat`, then sign in at `/admin`. Configure external AI and calendar credentials separately if required.
