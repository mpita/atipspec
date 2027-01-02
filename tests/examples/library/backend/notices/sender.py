from importlib import import_module

from shared.tenant import current_town

from .templates import RECEIPT


def send_receipt(reader, book, lent):
    from loans.rules import due_date  # here, as lending imports this module

    text = RECEIPT.format(name=reader.name, title=book.title, due=due_date(lent, current_town()))
    import_module(f"notices.{reader.notices}").deliver(reader, text)
