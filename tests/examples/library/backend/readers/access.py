"""Who may do what."""

from shared.tenant import current_town

from .cards import reader


class NotAllowed(Exception):
    pass


def require_staff(card):
    who = reader(card)
    if not who or not who.staff:
        raise NotAllowed(f"Only who works in the library of {current_town()} can do this")
    return who
