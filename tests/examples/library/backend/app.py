"""The web part: what the counter and the web page of a town ask for. What each one sends and gets is docs/api.json."""

from datetime import date

from flask import Flask, jsonify, request

from catalogue.search import find_books
from loans import (
    BookIsOut,
    TooManyBooks,
    lend,
)
from readers.access import NotAllowed, require_staff
from reports import monthly_report
from shared.tenant import for_town

app = Flask(__name__)


@app.get("/books")
def books():
    with for_town(request.headers["X-Town"]):
        return jsonify([{"code": book.code, "title": book.title} for book in find_books(request.args.get("text", ""))])


@app.post("/loans")
def loans():
    with for_town(request.headers["X-Town"]):
        try:
            require_staff(request.headers["X-Card"])
            due = lend(request.json["book"], request.json["card"], date.today())
        except NotAllowed as reason:
            return jsonify(error=str(reason)), 403
        except (BookIsOut, TooManyBooks) as reason:
            return jsonify(error=str(reason)), 409
        return jsonify(due=due.isoformat()), 201


@app.get("/reports/<int:year>/<int:month>")
def reports(year, month):
    with for_town(request.headers["X-Town"]):
        try:
            require_staff(request.headers["X-Card"])
        except NotAllowed as reason:
            return jsonify(error=str(reason)), 403
        return jsonify(monthly_report(year, month))


if __name__ == "__main__":
    app.run()
