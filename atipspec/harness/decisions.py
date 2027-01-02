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
ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+(?:\[[ xX]\][ \t]+)?(.*)")
LABEL = re.compile(r"[ ]{0,3}[*_]{0,2}[^\W\d_a-zà-ÿ][\w ]{1,24}:[*_]{0,2}[ \t]+\S")  # `Why: ...` begins another thing, also with no empty line before it
FENCE = re.compile(r"[ ]{0,3}(`{3,}|~{3,})")
FIELDS = re.compile(r"---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.DOTALL | re.MULTILINE)
# What a page says of itself before anybody accepts it. With their yes that is over, and it cannot go on saying it.
WAITS = re.compile(r"(?mi)^status[ \t]*:[ \t]*[\"']?(?:proposed|draft)[\"']?[ \t]*(?:#[^\r\n]*)?\r?\n")


def _lines(body):
    """(The title, each thing that it says under it). A paragraph that goes on in several lines is one thing, and a line of a table or of a
    block of code is one each. A title with nothing under it says something by itself."""
    title, found, under, open_, fence = None, [], [], None, None

    def close():
        nonlocal open_
        if open_:
            found.append(": ".join([*(name for _, name, _ in under), " ".join(" ".join(open_).split())]))
            for one in under:
                one[2] = True
        open_ = None

    def leave(level):
        while under and under[-1][0] >= level:
            _, name, said = under.pop()
            if not said:
                found.append(": ".join([*(other for _, other, _ in under), name]))
                for one in under:
                    one[2] = True

    for line in body.splitlines():
        if fence:
            if re.match(rf"[ ]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$", line):
                fence = None
            elif line.strip():
                open_ = [line]
                close()
        elif mark := FENCE.match(line):
            close()
            fence = mark[1]
        elif heading := HEADING.match(line):
            close()
            leave(len(heading[1]))
            if title is None and len(heading[1]) == 1 and heading[2]:
                title = heading[2]
                continue
            if heading[2]:
                under.append([len(heading[1]), heading[2].rstrip(" :"), False])
        elif not line.strip():
            close()
        elif item := ITEM.match(line):
            close()
            open_ = [item[1]]
        elif line.lstrip().startswith("|"):
            close()
            open_ = [line] if re.search(r"[^|\s:-]", line) else None
            close()
        else:
            if LABEL.match(line):
                close()
            open_ = [*(open_ or ()), line]
    close()
    leave(0)
    return title, found


def read(text):
    """What a decision says, with the names that the parts of a specification have: it has no criteria, so nothing of it waits for a test."""
    meta, body, wrong = {}, text, []
    try:
        meta, body = frontmatter.split(text)
    except ValueError as exc:
        wrong.append(f"it cannot be read: {exc}")
    title, lines = _lines(body)
    named = meta.get("title") if isinstance(meta.get("title"), str) else None
    retired, marks, waits = meta.get("status") in RETIRED, conflict(text), meta.get("status") in ("proposed", "draft")
    lines = [line for line in lines if line]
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
    found = FIELDS.match(text := raw.decode("utf-8", "surrogateescape"))
    if not found or not WAITS.search(found[1]):
        return raw
    left, rest = WAITS.sub("", found[1]), text[found.end():]
    return (f"{text[:found.start(1)]}{left}{text[found.end(1):found.end()]}{rest}" if left.strip() else rest).encode("utf-8", "surrogateescape")


def taken_out(raw):
    """The same page, that says that it is no longer decided: what is proposed when somebody takes its file away."""
    found = FIELDS.match(text := raw.decode("utf-8", "surrogateescape"))
    if not found:
        return b"---\nstatus: retired\n---\n" + raw
    end = "\r\n" if "\r\n" in found[0] else "\n"
    fields = "".join(line for line in found[1].splitlines(keepends=True) if not re.match(r"(?i)status[ \t]*:", line))
    return f"{text[:found.start(1)]}status: retired{end}{fields}{text[found.end(1):]}".encode("utf-8", "surrogateescape")


def in_force(said):
    """Whether a page, as it was read, says that something is decided now."""
    return bool(said and said.get("rest")) and not said.get("waits")


def told(old, new, lang):
    """What a person reads of a decision before they accept it: what is decided, with what it says and did not; and what was decided until
    now or is no longer said, as that. All of it, as their yes is to what they read."""
    from .chat import decides

    was, now = old if in_force(old) else {}, new or {}
    before = was.get("said", [])
    if not now or now["retired"]:
        return [decides("out", was.get("title") or "—", lang), *(decides("gone", line, lang) for line in before)]
    common = [line for line in now["said"] if line in before]
    moved = [line for line in before if line in common] != common
    return [decides("new", now["title"], lang), *(line for line in now["said"] if moved or line not in before),
            *([decides("was", was["title"], lang)] if was and was["title"] != now["title"] else []),
            *(decides("gone", line, lang) for line in before if line not in now["said"])]
