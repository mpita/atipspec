from shared.tenant import current_town

CENTS = {"oakham": 10}  # what a town says for itself
OTHERWISE = 20  # AD-21


def fine(days_late):
    """In cents, as AD-2 says."""
    return max(0, days_late) * CENTS.get(current_town(), OTHERWISE)
