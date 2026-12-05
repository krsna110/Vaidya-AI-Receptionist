from datetime import datetime
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Kolkata")


def now():
    """Local wall time for the existing naive clinic timestamp columns."""
    return datetime.now(ZONE).replace(tzinfo=None)
