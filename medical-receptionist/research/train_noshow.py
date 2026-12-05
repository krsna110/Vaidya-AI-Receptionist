"""Train a portable administrative no-show model on the original Kaggle ZIP.

Usage: python research/train_noshow.py PATH_TO_KAGGLE_ZIP
Only training needs numpy and scikit-learn; inference is standard library only.
"""

import argparse
import csv
import hashlib
import io
import json
from bisect import bisect_left
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)

BOUNDS = [0, 1, 3, 7, 14, 30, 60]
CUTOFF = date(2016, 6, 1)
HERE = Path(__file__).resolve().parent


def read_visits(path):
    with ZipFile(path) as archive:
        raw = archive.read("KaggleV2-May-2016.csv")
    visits = []
    excluded = 0
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        visit = date.fromisoformat(row["AppointmentDay"][:10])
        booked = date.fromisoformat(row["ScheduledDay"][:10])
        lead = (visit - booked).days
        if lead < 0 or row["No-show"] not in {"Yes", "No"}:
            excluded += 1
            continue
        visits.append((booked, visit, lead, int(row["No-show"] == "Yes")))
    return visits, excluded, hashlib.sha256(raw).hexdigest()


def matrix(rows):
    width = len(BOUNDS) + 1
    values = np.zeros((len(rows), width + 7))
    for i, (_, visit, lead, _) in enumerate(rows):
        values[i, bisect_left(BOUNDS, lead)] = 1
        values[i, width + visit.weekday()] = 1
    return values, np.array([row[3] for row in rows])


def metrics(labels, probabilities):
    return {
        key: round(float(score(labels, probabilities)), 6)
        for key, score in [
            ("roc_auc", roc_auc_score),
            ("average_precision", average_precision_score),
            ("brier", brier_score_loss),
            ("log_loss", log_loss),
        ]
    }


def train(archive):
    rows, excluded, digest = read_visits(archive)
    train_rows = [r for r in rows if r[1] < CUTOFF]
    test_rows = [r for r in rows if r[1] >= CUTOFF]
    x_train, y_train = matrix(train_rows)
    x_test, y_test = matrix(test_rows)
    estimator = LogisticRegression(C=1.0, solver="lbfgs", tol=1e-10, max_iter=1000)
    estimator.fit(x_train, y_train)
    coefs = estimator.coef_[0].tolist()
    model = {
        "format_version": 1,
        "lead_upper_bounds": BOUNDS,
        "intercept": float(estimator.intercept_[0]),
        "lead_coefficients": coefs[: len(BOUNDS) + 1],
        "weekday_coefficients": coefs[len(BOUNDS) + 1 :],
    }
    (HERE / "noshow_model.json").write_text(
        json.dumps(model, indent=2) + "\n", encoding="utf-8"
    )
    probabilities = estimator.predict_proba(x_test)[:, 1]
    base_rate = float(y_train.mean())
    result = {
        "dataset": "joniarroba/noshowappointments",
        "csv_sha256": digest,
        "sklearn_version": sklearn.__version__,
        "test_begins": CUTOFF.isoformat(),
        "raw_rows": len(rows) + excluded,
        "excluded_invalid_rows": excluded,
        "train": len(train_rows),
        "test": len(test_rows),
        "training_prevalence": base_rate,
        "test_prevalence": float(y_test.mean()),
        "model": metrics(y_test, probabilities),
        "prevalence_baseline": metrics(y_test, np.full(len(y_test), base_rate)),
    }
    (HERE / "noshow_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    train(parser.parse_args().archive)
