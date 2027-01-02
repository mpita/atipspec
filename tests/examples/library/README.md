# Town libraries

One program for the public libraries of several small towns: what each one has on its shelves, who has a card and what is at whose home.

## Start it

```bash
pip install -e .
python backend/app.py
```

The counter and the web page of each town talk to it as `docs/api.json` says. Each request carries the town in `X-Town`.

## Try it

```bash
python -m unittest discover -s tests -t .
```

## Where things are

- `backend/` is the program. Python looks for its modules there: `from loans.rules import due_date`.
- `tools/` has what somebody runs by hand, once in a while.
- `docs/requirements.md` is what the towns asked for, and `docs/architecture.md` how it is built.
