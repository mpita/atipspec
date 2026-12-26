"""The texts that AtipSpec writes in a project (a block, a skill, a rule), each with the version that wrote it and a mark of its
own content. Any version, in any clone, tells whether a person edited one and whether it is of an earlier version or of a later
one. It needs no list of what earlier versions wrote, and no record that only one machine has.
"""

from __future__ import annotations

import importlib.util
import re

from .. import __version__
from ..trust import digest

# How a line of each kind starts and ends.
KINDS = {"workspace": ("<!-- ", " -->"), "rules": ("# ", ""), "skill": ("<!-- ", " -->")}
SIGNED = r"(?P<version>\S+) (?P<sha>[0-9a-f]{12})"
SHAPES = {
    "workspace": re.compile(rf"<!-- atipspec:workspace(?: {SIGNED})? -->\n(?P<body>.*?)<!-- /atipspec:workspace -->\n?", re.DOTALL),
    "rules": re.compile(rf"# atipspec:rules {SIGNED}[^\n]*\n(?P<body>.*?)# /atipspec:rules\n?", re.DOTALL),
    "skill": re.compile(rf"\A(?P<body>.*)\n<!-- atipspec:skill {SIGNED} -->\n?\Z", re.DOTALL),
}
# What 0.5.0rc1, rc2 and rc3 wrote, without a mark: their blocks, their skills and their rule.
UNSIGNED = {"2d50e2113e9d", "8b8228c8f927", "89aefe754b62", "b77ab7819927", "2edb344d7b5b", "902d03d5818d", "3862928e542d"}
BEFORE_MARKS = "0.5.0rc1"


def _mark(text):
    return digest(text.encode())[:12]


def signed(kind, body, note=""):
    start, end = KINDS[kind]
    line = f"{start}atipspec:{kind} {__version__} {_mark(body)}{note}{end}\n"
    # The first lines of a skill are for its client: its mark goes last.
    return f"{body}\n{line}" if kind == "skill" else f"{line}{body}{start}/atipspec:{kind}{end}\n"


def found(text, kind):
    """What AtipSpec wrote in this text and nobody edited: [(as it is there, version, body)], with the line ends of Git."""
    text, its = text.replace("\r\n", "\n"), []
    for match in SHAPES[kind].finditer(text):
        if match["sha"] and _mark(match["body"]) == match["sha"]:
            its.append((match[0], match["version"], match["body"]))
        elif not match["sha"] and _mark(match[0].rstrip("\n") + "\n") in UNSIGNED:
            its.append((match[0], BEFORE_MARKS, match["body"]))
    if not its and kind != "workspace" and _mark(text) in UNSIGNED:
        its.append((text, BEFORE_MARKS, text))
    return its


def update(version=None):
    """The command that updates the program. `uv tool upgrade` keeps the number that somebody installed it with."""
    extra = "[openapi]" if importlib.util.find_spec("yaml") else ""
    name = f"atipspec{extra}{'==' + version if version else ''}"
    return f"uv tool install --upgrade {name}" if name == "atipspec" else f'uv tool install --upgrade "{name}"'


def order(version):
    """A version as something that can be compared: a candidate goes before what it is a candidate of."""
    match = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?(?:rc(\d+))?", str(version))
    return (*(int(n or 0) for n in match.groups()[:3]), int(match[4]) if match[4] else float("inf")) if match else (0, 0, 0, 0)


def settled(text, ours):
    """(what to write, the version of a later AtipSpec that wrote what is there or None). One that says the same stays as it
    is, with the version that wrote it: to update the program changes no file for that alone."""
    kind = next(kind for kind in KINDS if found(ours, kind))
    (_, _, body), later = found(ours, kind)[0], None
    for whole, version, its in found(text, kind):
        if its == body:
            return whole, None
        later = version if order(version) > order(__version__) else later
    return ours, later
