import smtplib
from email.message import EmailMessage

from shared.tenant import current_town

from .templates import as_page


def deliver(reader, text):
    message = EmailMessage()
    message["Subject"] = "Your book"
    message["From"] = f"{current_town()}@libraries.example"
    message["To"] = f"{reader.card}@readers.example"
    message.set_content(text)
    message.add_alternative(as_page(text), subtype="html")
    with smtplib.SMTP("localhost") as server:
        server.send_message(message)
