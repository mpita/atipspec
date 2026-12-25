"""The name of a task: a few words that a person recognises in every view, before its ID.

It comes from what is already recorded, and no model is asked for it: what a person or the agent called it, the heading
of the specification that the task writes, or the first sentence of the request. Where the request was not kept, the name
says what it does come from and nothing is made up."""

from __future__ import annotations

import re

from .store import clean_text, title

LONGEST = 72
# What a client writes around a text that was pasted: nobody asked for that.
PASTED = re.compile(r"<[/\\]{0,2}pasted_content\b[^<>\n]*>")
NOBODY = "Edit workspace"  # the objective of a session that sent no request
# How people begin to ask for something. What follows is the work, when it is a verb or a thing: not "I need that you".
ASKING = re.compile(
    r"(?:(?:hola|buenas|hi|hello|hey|olá|oi)[\s,.!¿¡]+)?(?:(?:por favor|please)[\s,¿¡]+)?(?:"
    r"(?:necesito|necesitamos|quiero|queremos|quisiera|me gustaría|preciso|precisamos|quero|queremos|gostaria de)\s+(?!que\b)|"
    r"(?:i|we)(?:'d| would)? (?:need|want|like)(?: you)?(?: to)?\s+(?!that\b)|(?:can|could|would) you(?: please)?\s+|"
    r"(?:puedes|podrías|podes|você pode|pode|poderia)\s+)", re.IGNORECASE)


def unpasted(prompt):
    """A request without what the client adds to it."""
    return PASTED.sub("", prompt).strip() or prompt.strip()


def lost(goal):
    """Whether the request was not kept: there was none, or an earlier version stored only the mark of a pasted text."""
    return goal == NOBODY or not PASTED.sub("", goal or "").strip()


def short(text):
    """The first sentence of a request that says something, without how it was asked, visibly cut at a word."""
    text = " ".join(clean_text(PASTED.sub("", text), 2000).split())
    kept = ""
    for sentence in re.split(r"(?<=[^\s.]{2}[.!?;:])\s+", text):
        kept = f"{kept} {sentence}".strip()
        if len(kept.split()) > 2:
            break
    asked = kept.lstrip("¿¡ ")
    asked = (ASKING.sub("", asked, count=1) or asked).rstrip(" .!?;:,")
    return title(asked[:1].upper() + asked[1:], LONGEST)


def heading(page):
    """The heading of a specification, as a name."""
    line = next((line for line in page.split("\n") if line.startswith("# ")), "")
    return title(" ".join(line[2:].split()), LONGEST) or None


def name(task):
    """The name of a task and where it comes from."""
    if task.get("named"):
        return task["named"], "given"
    said = "" if lost(task.get("goal")) else short(task["goal"])
    if (heading := task.get("_heading")) and (len(heading.split()) > 1 or not said):  # one word names a part, and not the work
        return heading, "specification"
    if said:
        return said, "request"
    if specs := sorted(task.get("specs") or {}):
        stem = specs[0].rsplit("/", 1)[-1].removesuffix(".md").replace("-", " ").replace("_", " ")
        return title(clean_text(stem[:1].upper() + stem[1:], LONGEST), LONGEST), "specification"
    if files := sorted(task.get("changed") or task.get("files") or []):
        more = f" and {len(files) - 1} more" if len(files) > 1 else ""
        return title(f"Changes in {clean_text(files[0].split(':', 2)[-1], LONGEST)}{more}", LONGEST), "files"
    return "Work without a recorded request", "unknown"


def of(task):
    """The name that a task has, for whoever shows it."""
    return task.get("title") or name(task)[0]


def asked(text):
    """A recorded request for whoever reads it: the mark of an earlier version is no text."""
    said = PASTED.sub("", text).strip()
    return said if said and not said.startswith("[+") else f"not recorded {said}".strip()


def objective(task):
    """What was asked, or that it is not known."""
    if not lost(task.get("goal")):
        return task["goal"]
    source = {"specification": "the specification", "files": "the files it changed", "given": "whoever named it"}.get(task.get("title_from") or name(task)[1])
    return "not recorded: the request was not kept" + (f". The name comes from {source}" if source else "")
