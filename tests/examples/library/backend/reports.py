"""What the town hall asks for each month."""

import calendar
from datetime import date

from shared.database import database
from shared.money import euros
from shared.tenant import current_town


def monthly_report(year, month):
    """How many books went out and what was paid for the late ones. AD-2: it names nobody."""
    first, last = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    with database() as db:
        lent, paid = db.execute(
            "SELECT count(*), coalesce(sum(paid), 0) FROM loans WHERE town=? AND lent BETWEEN ? AND ?",
            (current_town(), first.isoformat(), last.isoformat()),
        ).fetchone()
    return {"town": current_town(), "month": f"{year}-{month:02}", "lent": lent, "fines": euros(paid)}
