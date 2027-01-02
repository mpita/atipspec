import logging

from shared.tenant import current_town

from .books import books_to_show

log = logging.getLogger(__name__)


def find_books(text):
    """The books with that word in the title or in the author, whatever its case. Without a word, none."""
    word = text.strip().casefold()
    found = [book for book in books_to_show() if word in f"{book.title} {book.author}".casefold()] if word else []
    log.info("%s looked for %r: %s books", current_town(), word, len(found))
    return found
