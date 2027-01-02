"""Which town the work is for. All that is stored belongs to one, and every query says which."""

from contextlib import contextmanager
from contextvars import ContextVar

_town = ContextVar("town")


class NoTown(LookupError):
    """Something was asked without saying the town."""


@contextmanager
def for_town(name):
    token = _town.set(name)
    try:
        yield name
    finally:
        _town.reset(token)


def current_town():
    try:
        return _town.get()
    except LookupError:
        raise NoTown("Say first which town it is for") from None
