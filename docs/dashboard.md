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

Several can be open at once in the same browser, each one with its own port.

Without a browser:

```bash
atipspec monitor
```

## Read it

First, what waits for you: what you decide, and where you answer. It is there only once you were asked, and it goes away as you answer. A command appears only when a terminal is the only way. Then one column per stage: Specification, Implementation, Review, Validation, Done. Each card says who is waited for: “Read the specification that is proposed”, “Implementing”, “Your assistant looks at it”. A high risk is a warning only while somebody has to decide on it; then it stays in the page of the task and in Advanced. A task that ended with something unchecked, accepted without anybody looking, or looked at before the last change, says so, and is not shown as all verified. An action that only waits for a permission, such as a push, is in what waits for you and not among the work.

Each task has a name: the heading of the new specification that it writes, or what you asked for. A “yes” or a “go ahead” never names a task, and what you agreed in the chat before goes with it. Open a card to read what was asked, which assistant works on it, what is done, what is left, its risks and each criterion that it added or changed: verified by a test, checked by the assistant, accepted or checked by a person, or not verified. Those that were already in the page are apart. IDs, checks and commands are under Technical details.

It speaks the language you write in: English, Spanish or Portuguese. Only which one is kept, never your text. The views under Advanced are in English.

To give a task another name:

```bash
atipspec title "Priority customers"
```

## It only shows what is recorded

It does not decide, run or edit anything, and does not check whether files changed since. In a new clone, run `atipspec index` first. Technical views are under Advanced.

The Knowledge explorer draws at most 40 things around the one you choose, and says how many there are. Decisions, rules and requirements stay before files and symbols, and the near before the far. A solid line is confirmed: somebody declared it, or it was read as such in the project. A dashed one is inferred by a name or a pattern. A dotted one is unknown: the index does not have one of its ends.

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
