"""The days that a library opens."""

from datetime import timedelta

SUNDAY = 6
ALSO_CLOSED = {"wells": {0}}  # FR-14: Wells closes on Mondays too


def next_open_day(day, town):
    """That day, or the first one after it that the library opens."""
    while day.weekday() == SUNDAY or day.weekday() in ALSO_CLOSED.get(town, ()):
        day += timedelta(days=1)
    return day
