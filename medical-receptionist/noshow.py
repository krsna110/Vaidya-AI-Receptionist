"""Administrative reminder research model. Monday is weekday zero."""

from bisect import bisect_left
from functools import lru_cache
import json
import math
from pathlib import Path


@lru_cache(maxsize=1)
def _model():
    path = Path(__file__).with_name("research") / "noshow_model.json"
    return json.loads(path.read_text(encoding="utf-8"))


def predict(lead_days: int, weekday: int) -> float:
    """Estimate no-show probability using the original scheduling lead and visit weekday."""
    if not isinstance(lead_days, int) or lead_days < 0:
        raise ValueError("lead_days must be a nonnegative integer")
    if not isinstance(weekday, int) or not 0 <= weekday <= 6:
        raise ValueError("weekday must be in 0..6")
    model = _model()
    bucket = bisect_left(model["lead_upper_bounds"], lead_days)
    log_odds = (
        model["intercept"]
        + model["lead_coefficients"][bucket]
        + model["weekday_coefficients"][weekday]
    )
    return 1 / (1 + math.exp(-log_odds))
