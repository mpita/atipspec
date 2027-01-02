"""What a decision says: `.atipspec/decisions/<name>.md`, in the same form as what a specification says, so that both are proposed, shown and
accepted in the same way.

Its title is what is decided. The rest is free text, and all of it is accepted: each paragraph and each item of a list is a line that a
person reads, with the part of the page that it is in, as a sentence says something else under another title. What is in its first
fields is a hint for who looks for it, and no part of what they accept, but for the one that says that it is out of force."""

from __future__ import annotations

import re

from .. import frontmatter
from ..delivery import RETIRED
from ..gitrepo import conflict

HEADING = re.compile(r"[ ]{0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+(?:\[([ xX])\][ \t]+)?(.*)")
LABEL = re.compile(r"[ ]{0,3}[*_]{0,2}[^\W\d_a-zà-ÿ][\w ]{1,24}:[*_]{0,2}[ \t]+\S")  # `Why: ...` begins another thing, also with no empty line before it
FENCE = re.compile(r"[ ]{0,3}(`{3,}|~{3,})")
FIELDS = re.compile(r"---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.DOTALL | re.MULTILINE)
# What a page says of itself before anybody accepts it. With their yes that is over, and it cannot go on saying it.
WAITS = re.compile(r"(?mi)^status[ \t]*:[ \t]*[\"']?(?:proposed|draft)[\"']?[ \t]*(?:#[^\r\n]*)?\r?\n")
PROPOSED = re.compile(r"(?i)(?:status|state|estado|situação)[\W_]*(?:proposed|draft|propuest[oa]|borrador|propost[oa]|rascunho)[\W_]*")
# What ends in `:` is under any heading, what comes after it is under that, and the items of a list are under both, each one as far as it is from the edge.
SAYS, SAID, ITEMS = 7, 8, 9
LONG, NAMED = 400, 100  # characters: a longer paragraph is read by its sentences, and what something is under is said by how it begins


def _sentences(text):
    """A paragraph as the lines that a person reads: whole or, when it is long, each sentence by itself. None is so long that nobody reads it."""
    found = []
    for said in re.split(r"(?<=[.;!?…])\s+", text) if len(text) > LONG else [text]:
        while len(said) > LONG:
            at = said.rfind(", ", LONG // 2, LONG) + 1 or said.rfind(" ", LONG // 2, LONG)
            found.append(said[:at if at > 0 else LONG].strip())
            said = said[at if at > 0 else LONG:].strip()
        found.append(said)
    return found


def _lines(body):
    """(The title, each thing that it says under it). A paragraph that goes on in several lines is one thing, and a line of a table or of a
    block of code is one each. What says what a thing is goes with it, as under another one it may say the opposite: the headings that it is
    under, the line that ends in `:` just before it and the item that it is inside. A title with nothing under it says something by itself."""
    title, found, under, open_, fence, rows, level, item, last = None, [], [], None, None, False, SAYS, None, None

    def add(text):
        found.append(": ".join([*(name for _, name, _ in under), text]))
        for one in under:
            one[2] = True

    def close():
        """What was being read ends. What comes next may be under it: see enter."""
        nonlocal open_, last
        if open_ is None:
            return
        text, before, open_ = " ".join(" ".join(open_).split()), len(found), None
        for said in _sentences(text) if text else ():
            add(said)
        name = re.sub(r"^([*_]{1,3})(.*?)(:?)\1(:?)$", r"\2\3\4", text)
        ends, name = name.endswith(":"), name.rstrip(" :")
        last = [level, name if len(name) <= NAMED else name[:NAMED].rpartition(" ")[0] + "…", ends or item, before if ends and len(name) <= NAMED else None] if name else None

    def enter(to):
        """What comes now, as far as this from the edge, is under what was just read if that ends in `:`, or if it is an item and this is inside it. What
        only says what comes after it is no thing by itself."""
        nonlocal last
        its, last = last, None
        if not its or to <= its[0] or not its[2]:
            return leave(to)
        leave(its[0])
        if its[3] is not None:
            del found[its[3]:]
        under.append([its[0], its[1], True])

    def leave(to):
        while under and under[-1][0] >= to:
            _, name, said = under.pop()
            if not said:
                add(name)

    for line in body.splitlines():
        here = ITEMS + len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
        row, rows = rows, False
        if fence:
            if re.match(rf"[ ]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$", line):
                fence = None
            elif line.strip():
                add(line.rstrip().expandtabs(4))  # in code, how far it is from the edge may be what it says
        elif mark := FENCE.match(line):
            close()
            enter(here)
            fence = mark[1]
        elif heading := HEADING.match(line):
            close()
            last = None
            leave(len(heading[1]))
            if title is None and len(heading[1]) == 1 and heading[2]:
                title = heading[2]
            elif heading[2]:
                under.append([len(heading[1]), heading[2].rstrip(" :"), False])
        elif not line.strip():
            close()
        elif its := ITEM.match(line):
            close()
            enter(here)
            open_, level, item = [(f"[{its[1].lower()}] " if its[1] else "") + its[2]], here, True  # which one is chosen is what it says
        elif line.lstrip().startswith("|"):
            close()
            if not row:
                enter(here)
            rows = True
            if re.search(r"[^|\s:-]", line):
                add(" ".join(line.split()))
        else:
            if LABEL.match(line):
                close()
            if open_ is None:
                part = here > ITEMS and (last and last[0] >= ITEMS or any(one[0] >= ITEMS for one in under))  # of an item
                level = here - 1 if part else SAID if last and last[2] and last[0] < ITEMS else SAYS
                enter(level)
                open_, item = [], False
            open_ = [*open_, line]
    close()
    leave(0)
    return title, found


def each(text):
    """Each thing that a text says, in the form of a page, with what it is under."""
    return _lines(text)[1]


def read(text):
    """What a decision says, with the names that the parts of a specification have: it has no criteria, so nothing of it waits for a test."""
    meta, body, wrong = {}, (text := text.removeprefix("\ufeff")), []  # some editors begin a file with that, and it says nothing
    try:
        meta, body = frontmatter.split(text)
    except ValueError as exc:
        wrong.append(f"it cannot be read: {exc}")
    title, lines = _lines(body)
    named = meta.get("title") if isinstance(meta.get("title"), str) else None
    retired, marks, waits = meta.get("status") in RETIRED, conflict(text), meta.get("status") in ("proposed", "draft")
    lines = [line for line in lines if line.strip()]
    title, more = (title, [named] if named and named != title else []) if title else (named, [])
    if waits:  # in its place, it says that this is not in force: that is no detail
        more = [*more, f"status: {meta['status']}"]
    return {
        "criteria": {}, "unread": [], "page": {}, "capability": None, "retired": retired, "title": title, "waits": waits,
        "problems": [*wrong, *["it is not UTF-8 text"] * ("\ufffd" in text), *[f"unresolved Git conflict, line {marks}"] * bool(marks)],
        "rest": [] if retired else [*[f"# {title}"] * bool(title), *more, *lines],
        "said": [*more, *lines],
    }


def accepted(raw):
    """What its file has once a person accepts it: the same, without the field that says that it is only proposed."""
    found = FIELDS.match(text := raw.decode("utf-8", "surrogateescape").removeprefix("\ufeff"))
    if not found or not WAITS.search(found[1]):
        return raw
    left, rest = WAITS.sub("", found[1]), text[found.end():]
    return (f"{text[:found.start(1)]}{left}{text[found.end(1):found.end()]}{rest}" if left.strip() else rest).encode("utf-8", "surrogateescape")


def taken_out(raw):
    """The same page, that says that it is no longer decided: what is proposed when somebody takes its file away."""
    found = FIELDS.match(text := raw.decode("utf-8", "surrogateescape").removeprefix("\ufeff"))
    if not found:
        return ("---\nstatus: retired\n---\n" + text).encode("utf-8", "surrogateescape")
    end = "\r\n" if "\r\n" in found[0] else "\n"
    fields = "".join(line for line in found[1].splitlines(keepends=True) if not re.match(r"(?i)status[ \t]*:", line))
    return f"{text[:found.start(1)]}status: retired{end}{fields}{text[found.end(1):]}".encode("utf-8", "surrogateescape")


def still_proposed(said):
    """The line of a page that says in its own text that nobody accepted it yet, as `## Status` and `Proposed` under it, or None."""
    return next(filter(PROPOSED.fullmatch, (said or {}).get("said", ())), None)


def in_force(said):
    """Whether a page, as it was read, says that something is decided now."""
    return bool(said and said.get("rest")) and not said.get("waits")


def told(old, new, lang, *, label=True):
    """What a person reads of a decision before they accept it: what is decided, with what it says and did not; and what was decided until
    now or is no longer said, as that. All of it, as their yes is to what they read. Without the ``label`` that says that it is a decision, where
    nothing else is asked with it."""
    from .chat import decides

    was, now = old if in_force(old) else {}, new or {}
    before = was.get("said", [])
    if not now or now["retired"]:
        named = was.get("title") or now.get("title") or next(iter(before), None)  # one without a title is known by what it says first
        return [decides("out", named, lang), *(decides("gone", line, lang) for line in before if line != named)] if named else []
    common = [line for line in now["said"] if line in before]
    moved = [line for line in before if line in common] != common
    return [decides("new", now["title"], lang) if label else now["title"], *(line for line in now["said"] if moved or line not in before),
            *([decides("was", was["title"], lang)] if was.get("title") and was["title"] != now["title"] else []),
            *(decides("gone", line, lang) for line in before if line not in now["said"])]
