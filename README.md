# Vaidya AI Receptionist

A fictional Pune clinic with a patient reception, staff desk and interactive research lab. The core demo runs on one computer. Use fictional patient details.

## Run on Windows

From the repository root with Python 3.13 and Node 22 installed:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r medical-receptionist/requirements.txt
npm.cmd ci --prefix vaidyai-web
npm.cmd run build --prefix vaidyai-web
cd medical-receptionist
..\.venv\Scripts\python -m alembic upgrade head
..\.venv\Scripts\python seed_demo.py
..\.venv\Scripts\python semantic_search.py
..\.venv\Scripts\python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The encoder download runs once for multilingual semantic retrieval. The guide also supports offline lexical retrieval if the encoder is absent. The seed is repeatable and creates local staff credentials when a new environment file is needed. Existing environment files must define `ADMIN_PASSWORD`. Sign in as `admin` with the value in `medical-receptionist/.env`.

## Demo walkthrough

1. Open [reception](http://127.0.0.1:8000/chat). Schedule a visit, select a site through its doctor, and choose an open time. Try “Available slots”, “Reschedule my visit”, or “Cancel”. Chat cancellation and rescheduling require explicit confirmation.
2. Request a callback, supply fictional digits and keep the tab open. At the [staff desk](http://127.0.0.1:8000/admin), inspect the conversation, send a reply, and mark it called. Browser dictation and read-aloud depend on browser support and microphone permission.
3. Staff can search visits, move or cancel bookings, inspect demand and callback activity, and review original lead-time reminder estimates. Admins can upload a public clinic PDF, TXT or Markdown file, then ask a related question in reception. Retrieved answers show the document title.
4. Open the [Next.js research lab](http://127.0.0.1:8000/lab/) for model results and an interactive no-show estimator. Only the aggregate model weights and metrics are committed.
5. Create individual accounts from the backend directory with `python manage_staff.py USERNAME admin|staff|doctor`. Admins can publish guides; staff can manage visits and callbacks; doctors have read access. The first sign-in can also use the configured bootstrap administrator.

## Evaluation

Run `python -m unittest discover -v` from the backend directory. HTTP tests use a temporary database and server. Run `python research/evaluate_routing.py` and `python research/evaluate_bookings.py` for the authored 102 intent examples and 108 synthetic booking conversations. Multilingual booking scenarios share templates and use numeric dates and structured details. Metrics are for these fixtures; independent patient validation remains outstanding.

The no-show logistic regression uses booking lead time and visit weekday. Training used 84,071 earlier visits. A later set of 26,451 visits yielded 0.692 ROC AUC, compared with 0.500 for the prevalence baseline. Use the estimate only for administrative reminder research. To reproduce, install NumPy and scikit-learn in a research environment, download the original zip and run `python research/train_noshow.py PATH_TO_ZIP`. [Original Brazilian dataset](https://www.kaggle.com/datasets/joniarroba/noshowappointments)

A credentialed benchmark is available as `python research/compare_providers.py gemini|groq|tools --limit 10`. It sends synthetic prompts and can incur charges. Live provider scores are not included. See [deployment and integration settings](DEPLOYMENT.md) and the [project audit](PROJECT-AUDIT.md).
