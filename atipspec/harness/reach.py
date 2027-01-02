"""What a change alters of what other files already used: a function, a class or a value. How many files use it raises nothing.

What a file gives is compared, name by name, with what it gave when the work started: see gives.py. One that was there is altered when its
mark is another, when it is gone, or when it uses one that is altered: what a private function does is what those that call it do. A new
one alters nobody, unless it takes the place of another. What cannot be read counts as altered: then a test is asked for as long as
somebody uses the file."""

from __future__ import annotations

import json
import re
from collections import Counter
from contextlib import suppress
from functools import cache

from ..errors import AtipSpecError
from ..trust import digest, read_regular
from .gives import AS_READ, CODE, GIVES, LOADS, PAGES, STAR, TYPE, reading
from .modules import Modules, gone, unsure
from .policy import MANY, name_of, unproven
from .quality import TEST_PATH, committed
from .store import get
from .workspace import local

FEW = 8
# What tests are made of: nobody is asked to prove it.
OF_TESTS = re.compile(TEST_PATH.pattern + r"|(?:^|/)(?:conftest\.py$|(?:e2e|cypress|playwright)/)")


class Taken:
    """What a file takes of another: its ``names``, its ``types``, that only the language of a page looks at when it runs, ``whole`` when it
    only loads it or gives all of it, ``could`` when it is one of the files that an import could mean, and ``any`` when which names it uses
    is only known while it runs."""

    def __init__(self, path, text):
        self.names, self.types, self.whole, self.could, self.any, self.page, self.text = set(), set(), False, False, False, path.endswith(PAGES), text


# What is no code of a file, to see where the name of a module is alone: then it is given to something, and what is used of it is not written.
NOT_CODE = {
    True: re.compile(r"""("{3}|'{3})[\s\S]*?\1|"(?:[^"\\\n]|\\.)*+"|'(?:[^'\\\n]|\\.)*+'|\#[^\n]*+|^[ \t]*+(?:from\b[^\n]*?\bimport\b[ \t]*+(?:\([^)]*+\)|[^\n(]*+)|import\b[^\n]*+)""", re.M),
    False: re.compile(r"""()"(?:[^"\\\n]|\\.)*+"|'(?:[^'\\\n]|\\.)*+'|//[^\n]*+|/\*[\s\S]*?\*/|\bimport\b[^'"`;()=]*?\bfrom\b"""),
}


def taken(path, text, links):
    """``text()`` is what the file holds, and ``links`` what its imports of the other one say: [(as it is written, the name that it takes)]."""
    its = Taken(path, text)
    for spec, name in links:
        if spec == STAR:
            its.could, its.any = True, its.any or "getattr" in text()
        elif name:
            its.names.add(name)
        elif not path.endswith(".py"):
            _of_script(its, text(), spec)
        elif spec.endswith("#"):
            its.whole = True
        else:
            own = re.split(r"[.#]", spec)[-1]
            _through(its, text(), set(re.findall(rf"\b{re.escape(own)}[ \t]+as[ \t]+(\w+)", text())) or {own}, python=True)
    return its


def _through(its, text, names, *, python):
    """What is used of a module by the name that it has in a file."""
    called = rf"(?<![\w$])(?:{'|'.join(map(re.escape, sorted(names)))})"
    used = set(re.findall(called + r"\s*(?:\?\.|\.)\s*([^\W\d][\w$]*)", text))
    alone = re.search(rf"(?<!\.){called}(?![\w$])(?!\s*(?:\?\.|\.|:|=(?!=)))", NOT_CODE[python].sub(" ", text))
    its.names |= used
    its.any |= bool(alone)
    its.whole |= not used and not alone


def _of_script(its, text, spec):
    said = re.escape(spec)
    clauses = re.findall(rf"\b(import|export)\b(\s*type\b(?!\s*(?:,|from\b)))?((?:(?!\b(?:import|export)\b|\bfrom\s*['\"`])[^'\"`;()=])*+)\bfrom\s*(['\"`]){said}\4", text)
    for what, only, clause, _ in clauses:
        before, _, inside = clause.partition("{")
        for words in filter(None, (one.split() for one in inside.partition("}")[0].split(","))):
            apart = len(words) > 1 and words[0] == "type"
            (its.types if only or apart else its.names).add(words[apart])
        for one in filter(None, (one.strip() for one in before.split(","))):
            if one[0] != STAR:
                (its.types if only else its.names).add("default")
            elif one == STAR or what == "export":
                its.whole |= not only
            elif not only:
                _through(its, text, {one.split()[-1]}, python=False)
    its.whole |= not clauses or len(re.findall(rf"(['\"`]){said}\1", text)) > len(clauses)  # it is loaded in another way


def _altered(was, now):
    """(the names that are not what they were, the types that are not, the new names)"""
    old, new = was["names"], now["names"]
    fresh = new.keys() - old.keys()
    types = {name for name in old if new.get(name) != old[name] and all(mark.startswith(TYPE) for mark in (old[name], new.get(name, TYPE)))}
    altered = {name for name in old if new.get(name) != old[name]} - types | ({LOADS} & fresh)
    # What was of the language, or came with all that another file has, is now another thing.
    others = (fresh if any(name.startswith(STAR) and " " not in name for name in old) else fresh & now["hides"]) | types & {"__doc__"}
    while True:
        known = altered | others
        more = {name for name, uses in now["uses"].items() if name in old and not new[name].startswith(TYPE)
                and (not uses.isdisjoint(known) or name in now["any"] and (altered or fresh))}
        more |= {name.partition(".")[0] for name in altered if "." in name} & old.keys()
        if more <= altered:
            return altered, types, fresh
        altered |= more


def counted(was, now, its):
    """Of what changed in a file, what another one takes: its names, that are none when it is the whole file or nothing tells them. None
    when it takes nothing of it."""
    if was is None or now is None:
        return []
    return _counted(was, now, *_altered(was, now), False, its)


def _counted(was, now, altered, types, fresh, already, its):
    """``already``: it was written before the work, so a new name that it takes is no news for it."""
    known = altered | fresh if already else altered
    hit = {name for name in its.names if name in known or GIVES + name in known} | (its.names | its.types if its.page else set()) & types
    if "__doc__" in types and "__doc__" in its.text():
        hit.add("__doc__")
    new = fresh if its.any else fresh & now["acts"] if its.whole else {name for name in fresh if re.search(rf"\b{re.escape(name)}\b", its.text())} if its.could else ()
    if new or altered and (its.any or its.whole or its.could):
        hit |= {name for name in altered if not name.startswith((GIVES, STAR, "_")) and "." not in name}
    elif not hit and not (its.names and LOADS in altered):
        # A name that the file does not write comes from all that another one has, or is put together while it runs.
        unknown = its.names - was["names"].keys() - now["names"].keys()
        if not unknown or not (altered if "default" in unknown else {name for name in altered if name.startswith(STAR) and " " not in name or name == "__getattr__"}):
            return None
    return sorted(hit - {LOADS})


# In a project


NOTHING = {"names": {}, "takes": {}}


def noted(ws, refs, before, began):
    """What the files that a work takes give before it changes them, to compare it at its end: nothing else may have it. What another
    work left in one and nobody verified is no start: it is compared with what there was before that. ``began``: how each of those started."""
    found = {}
    for ref in refs:
        if ref in before and name_of(ref).endswith((".py", *CODE)):
            raw = its = None
            if other := began.get(ref):
                its = _given(ws, other, ref) if ref in other["before"] else NOTHING
            else:
                with suppress(OSError, AtipSpecError):
                    raw = read_regular(local(ws.repository(ref.split(":")[1]), name_of(ref)))
                    its = reading(name_of(ref), raw)
            if other or its and digest(raw) == before[ref]:
                found[ref] = {"of": AS_READ + before[ref], **({name: its[name] for name in NOTHING} if its else dict.fromkeys(NOTHING))}
    return found


def _given(ws, start, ref, held=None):
    """What a file gave when a work started: as it was noted, or as a commit has it. None when nothing says it."""
    note = (start.get("names") or {}).get(ref)
    if note and note["of"] == AS_READ + str(start["before"][ref]):
        return note if note["names"] is not None else None
    return reading(name_of(ref), (committed(ws, start, [ref]) if held is None else held()).get(ref))


def _imports(db, owners, of=""):
    """(who, what its import says, what it means, the files that it could mean) of these files, as the index has it. ``of``: only of that one."""
    for who, specs, means in db.execute("SELECT owner,specs,means FROM imports WHERE owner IN (SELECT value FROM json_each(?)) AND instr(means,?)",
                                        (json.dumps(owners), of)):
        for spec, meant in zip(specs.split("\n"), means.split("\n")):
            if spec and of in meant:
                target, *could = meant.split("\t")
                yield who, spec, target, could


class _Work:
    """The files that a work changed, as they were when it started and as they are. ``read(ref)``: what a file holds now."""

    def __init__(self, db, ws, start, files, read):
        self.db, self.ws, self.start, self.read = db, ws, start, read
        self.there = {row[0]: row[1] for row in db.execute("SELECT id,sha FROM files WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(files),))}
        before = start["before"]
        proven = [ref for ref in files if not unproven(name_of(ref))]
        self.changed = [ref for ref in proven if ref in before and self.there.get(ref) != before[ref]]
        self.users = {ref: self.using(ref) for ref in self.changed}
        # One that was not there has as users those that are written with it. Any other already had that name for another thing.
        self.new = {ref: its for ref in proven if ref in self.there and ref not in before and (its := self.as_they_were(self.using(ref)))}
        self.readings, self.held = {}, cache(lambda: committed(ws, start, self.changed[:MANY]))
        self.text = cache(lambda ref: (read(ref) or b"").decode("utf-8", "replace"))

    def using(self, ref):
        """Who imports a file, or could. That a test uses what only tests are made of says nothing."""
        targets = [ref, gone(ref), *(() if ref in self.there else unsure(self.db, ref))]
        rows = self.db.execute("SELECT owner FROM edges WHERE target IN (SELECT value FROM json_each(?)) AND type IN ('imports','could-import') AND owner!=?", (json.dumps(targets), ref))
        return {who for who, in rows if ref not in self.there or not self.between_tests(who, ref)}

    def as_they_were(self, refs):
        now = dict(self.db.execute("SELECT id,sha FROM files WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(sorted(refs)),)).fetchall())
        return {ref for ref in refs if self.start["before"].get(ref) == now.get(ref)}

    @staticmethod
    def between_tests(*refs):
        return all(OF_TESTS.search(name_of(ref)) for ref in refs)

    def altered(self, ref):
        """(what it gave, what it gives, and what _altered says of both). None in the place of the first when nothing can tell what changed."""
        if ref not in self.readings:
            was, now = _given(self.ws, self.start, ref, self.held), reading(name_of(ref), self.read(ref)) if ref in self.there else None
            self.readings[ref] = (was, now, *_altered(was, now)) if was and now else (None, now, {LOADS}, set(), set())
        return self.readings[ref]

    def takes(self, ref, every):
        """{who: [what it takes of what changed in this file]}"""
        found, users = {}, sorted(self.users[ref])
        for some in (users,) if every else (users[:FEW], users[FEW:]):  # most times one of the first ones already says it
            if some and (every or not found):
                found.update(self._takes(ref, some, every))
        return found

    def _takes(self, ref, users, every):
        found, (was, now, *its) = {}, self.altered(ref)
        if not any(its):
            return found
        links = {who: [] for who in users}
        for who, spec, target, could in _imports(self.db, [*links], ref) if was else ():
            file, _, name = target.partition("#")
            if file == ref or ref in could:
                links[who].append((spec, name) if file == ref else (STAR, ""))
        already = self.as_they_were(links)
        for who, said in links.items():
            hit = _counted(was, now, *its, who in already, taken(name_of(who), lambda who=who: self.text(who), said or [(STAR, "")])) if was else []
            if hit is not None:
                found[who] = hit
                if not every:
                    break
        return found

    def took(self):
        """The same, of what each changed file took of another one when the work started: it may take nothing of it now."""
        found, modules, changed = {}, None, self.changed[:MANY]
        called = {re.split(r"[/:]", ref)[-1].partition(".")[0] for ref in changed}
        for who in changed:
            its = self.altered(who)[0] if who in self.there else None
            now = {spec: target for _, spec, target, _ in _imports(self.db, [who])} if its else {}
            still = {*now}
            for spec, names in its["takes"].items() if its else ():
                if spec not in now and called.isdisjoint({*re.split(r"[/.#]", spec), "index", "__init__"}):
                    continue  # of a file that is as it was
                if spec not in now:
                    modules = modules or self.modules()
                    now[spec] = modules.meant(who, spec)[0]
                file, _, name = now[spec].partition("#")
                for ref in (ref for ref in changed if ref != who and file in (ref, gone(ref)) and not self.between_tests(who, ref)):
                    _, gives, altered, *_ = self.altered(ref)
                    went = altered if gives is None or spec not in still else altered - gives["names"].keys()  # all that is known of a module that it still has
                    wanted = {name} if name else {*names} if names and not who.endswith(".py") else went
                    if altered == {LOADS} or (hit := {one for one in wanted if one in altered or GIVES + one in altered}):
                        found.setdefault(ref, {})[who] = sorted((wanted if altered == {LOADS} else hit) - {LOADS})
        return found

    def modules(self):
        """What an import meant when the work started, with the files that are there no more."""
        listed = {}
        for repo, path in [*self.db.execute("SELECT repo,path FROM files"), *(ref.split(":", 2)[1:] for ref in self.changed)]:
            listed.setdefault(repo, {})[path] = self.ws.repository(repo) / path
        return Modules(lambda: listed)


_LAST = {}  # an event of a client asks it more than once of the same files


def any_reached(db, ws, start, files, read):
    """Whether there is one: it stops at the first. See reached()."""
    asked = str(ws.root), get(db, "snapshot"), start.get("task_id"), start.get("at"), tuple(files)
    if None in asked or asked not in _LAST:
        _LAST.clear()
        _LAST[asked] = bool(reached(db, ws, start, files, read, every=False))
    return _LAST[asked]


def reached(db, ws, start, files, read, *, every=True):
    """Of these files of a work, those where something that another one already used is not what it was: {file: {"names": [what], "by": [who]}},
    with ``unknown`` when nothing tells what changed in it. ``read(ref)``: what a file holds now. Without ``every``, the first that is found."""
    work = _Work(db, ws, start, files, read)
    work.changed.sort(key=lambda ref: -len(work.users[ref]))  # how many use it only says which one is looked at first
    lost = {ref: work.users[ref] for ref in work.changed if ref not in work.there and work.users[ref]}  # others still name it
    found = {ref: dict.fromkeys(its, ()) for ref, its in (*work.new.items(), *lost.items())}
    for ref in work.changed[:MANY]:
        if found and not every:
            break
        if ref in work.there and work.users[ref] and (its := work.takes(ref, every)):
            found[ref] = its
    for ref, its in work.took().items() if every else ():
        found[ref] = {**its, **found.get(ref, {})}
    return {ref: {"names": _called(work, ref, its), "by": sorted(its), **({"unknown": True} if ref in work.there and ref not in work.new and work.altered(ref)[0] is None else {})}
            for ref, its in found.items()}


def _called(work, ref, users):
    """What changed of a file, first what most use. What it gives by default has the name of the function or class that it is."""
    names = [name for name, _ in Counter(name for its in users.values() for name in its).most_common()]
    given = (work.altered(ref)[1] or {"uses": {}})["uses"].get("default", ()) if "default" in names else ()
    return list(dict.fromkeys(next(iter(given)) if name == "default" and len(given) == 1 else name for name in names))


def _first(found):
    """[(what changed of a file, the file, who uses it)], the most used first."""
    return [(its["names"], name_of(ref), [name_of(who) for who in its["by"]], its.get("unknown")) for ref, its in sorted(found.items(), key=lambda one: (-len(one[1]["by"]), one[0]))]


def named(found):
    """The names and the files that told() says."""
    return [word for names, name, *_ in _first(found)[:2] for word in (*names[:3], name)]


def told(found):
    """What changed that others used, and who they are, in one line. Empty when nothing did."""
    def some(names, most):
        return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")

    said = []
    for names, name, by, unknown in _first(found):
        what = f"it cannot be told what changed in {name}" if unknown else f"{some(names, 3)} ({name})" if names else name
        said.append(f"{what}, used by {len(by)} file{'s' * (len(by) > 1)}: {some(by, 2)}")
    return "; ".join(said[:2]) + (f"; {len(said) - 2} more file{'s' * (len(said) > 3)}" if len(said) > 2 else "")
