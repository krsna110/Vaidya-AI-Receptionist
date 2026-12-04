import unittest
from datetime import date

from main import parse_date_reply


class BookingDateTests(unittest.TestCase):
    def test_dates_at_the_booking_prompt(self):
        today = date(2026, 12, 5)
        for reply, expected in [
            ("6th december", date(2026, 12, 6)),
            ("16", date(2026, 12, 16)),
            ("the 2nd", date(2027, 1, 2)),
            ("tomorrow", date(2026, 12, 6)),
            ("31 February", None),
            ("32", None),
        ]:
            with self.subTest(reply=reply):
                self.assertEqual(parse_date_reply(reply, today), expected)
