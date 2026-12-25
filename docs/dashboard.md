# Dashboard

See what is waiting for you without reading a log. It is local and read-only.

## Open it

```bash
atipspec monitor --web --open
```

The printed address carries a token generated at each start. It serves only your machine (127.0.0.1). Keep that terminal open. If the port is busy (`address already in use`), pick another:

```bash
atipspec monitor --web --port 8790
```

Without a browser:

```bash
atipspec monitor
```

## Read it

First, what waits for you, with the command that answers it. Then one column per stage: Specification, Implementation, Review, Validation, Done. Each task has a name: the heading of the specification that it writes, or the first sentence of your request. Open a card to read what was asked, which assistant works on it, what is done, what is left, its risks and each criterion: verified by a test, checked by a person or not verified. IDs, checks and commands are under Technical details.

To give a task another name:

```bash
atipspec title "Priority customers"
```

## It only shows what is recorded

It does not decide, run or edit anything, and does not check whether files changed since. In a new clone, run `atipspec index` first. Technical views are under Advanced.

## In the terminal

```bash
atipspec tasks
atipspec task show
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```
