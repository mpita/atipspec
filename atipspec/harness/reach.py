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
from .gives import AS_READ, GIVES, LOADS, PAGES, STAR, TYPE, reading
from .modules import Modules, gone, unsure
from .policy import MANY, name_of, unproven
from .quality import DECLARED, NAMED, asserted, committed
from .reader import SCRIPT
from .store import get
from .takes import ALL, ANY, TYPE as ONLY
from .workspace import local

FEW = 8
ANYBODYS = {*dir(dict), *dir(list), *dir(set), *dir(str)}  # methods that are written everywhere: `.get` says nothing of a class
OF_TESTS = re.compile(r"(?:^|/)(?:conftest\.py$|(?:tests?|__tests__|e2e|cypress|playwright)/)")


def _shared(name):
    """Whether it is something that tests are made of, and not one of them: what each test checks is compared by itself."""
    return bool(OF_TESTS.search(name)) and not NAMED.search(name)


class Taken:
    """What a file takes of another: its ``names``, its ``types``, that only the language of a page looks at when it runs, ``whole`` when it
    only loads it or gives all of it, ``could`` when it is one of the files that an import could mean, and ``any`` when which names it uses
    is only known while it runs. ``text()``: what the file holds."""

    def __init__(self, path, links, text):
        """``links``: [(the name that an import takes, or None when it only could be of this file, its marks: see takes.py)]."""
        self.names, self.types, self.whole, self.could, self.any, self.page, self.text = set(), set(), False, False, False, path.endswith(PAGES), text
        for name, marks in links:
            self.could |= name is None
            self.any |= ANY in marks
            self.whole |= ALL in marks or not marks and not name
            self.types.update(mark[1:] for mark in marks if mark[0] == ONLY)
            self.names.update(mark for mark in (name, *marks) if mark and mark[0] not in (ONLY, ALL, ANY))

    def loads(self):
        return bool(self.names or self.whole or self.any or self.could)


def _plain(names):
    """Of these, those that the file gives a name to, and not how it gives them nor what a class has."""
    return {name for name in names if name and not name.startswith((GIVES, STAR, "_")) and "." not in name}


def _altered(was, now):
    """(the names that are not what they were, the types that are not, the new names)"""
    old, new = was["names"], now["names"]
    fresh = new.keys() - old.keys()
    types = {name for name in old if new.get(name) != old[name] and all(mark.startswith(TYPE) for mark in (old[name], new.get(name, TYPE)))}
    altered = {name for name in old if new.get(name) != old[name]} - types | ({LOADS} & fresh)
    if (says := {"__all__", f"{STAR} "}) & fresh and not says & old.keys():  # it begins to say which ones it gives to who takes all of them
        altered |= {all_of for name in _plain(old) if (all_of := f"{STAR} {name}") not in new}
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


def _acting(was, now, altered, types, fresh):
    """Of what changed or is new, what is there for what it does when the file is loaded, as long as nobody takes it: what is registered
    somewhere else, or an import that the file does not use. Everybody who loads the file has it. A new one in capitals is only a value, and
    a new one that a package imports is one more that it gives."""
    return (altered | {name for name in fresh if not name.isupper()} - now["hands"]) & {*was["alone"], *now["alone"]}


def _counted(was, now, altered, types, fresh, already, its):
    """Of what changed in a file, what another one takes: its names, that are none when it is the whole file or nothing tells them. None when
    it takes nothing of it. ``already``: it was written before the work, so a new name that it takes is no news for it."""
    known = altered | fresh if already else altered
    hit = {name for name in its.names if name in known or GIVES + name in known} | (its.names | its.types if its.page else its.names & {"__doc__"}) & types
    classes = its.names | (now["uses"].get("default", set()) if "default" in its.names else set())
    hit |= {name for name in fresh if already and name.partition(".")[0] in classes and (its_own := name.partition(".")[2]) and its_own not in ANYBODYS and re.search(rf"\.\s*{re.escape(its_own)}\b", its.text())}
    new = fresh if its.any else fresh & now["acts"] if its.whole else {name for name in fresh if re.search(rf"\b{re.escape(name)}\b", its.text())} if its.could else ()
    if new or altered and (its.any or its.whole or its.could):
        hit |= _plain(name.removeprefix(f"{STAR} ") for name in altered)
    elif not hit and not (its.names and LOADS in altered):
        # A name that the file does not write comes from all that another one has, or is put together while it runs. If it has neither, it
        # was not understood.
        unknown = {name for name in its.names - was["names"].keys() - now["names"].keys() if not name.startswith("__")}
        others = {name for name in was["names"] if name.startswith(STAR) and " " not in name or name == "__getattr__"}
        if not unknown or not (altered & others if others and "default" not in unknown else altered):
            return None
    return sorted(hit - {LOADS})


def counted(was, now, its):
    """The same, when it is the only one that uses the file, and it was written before."""
    if was is None or now is None:
        return []
    what = _altered(was, now)
    hit = _counted(was, now, *what, True, its)
    acting = _acting(was, now, *what) - its.names
    return sorted(acting) if hit is None and acting and its.loads() else hit


# In a project


NOTHING = {"names": {}, "takes": {}, "alone": []}


def noted(ws, refs, before, began):
    """What the files that a work takes give before it changes them, to compare it at its end: nothing else may have it. What another
    work left in one and nobody verified is no start: it is compared with what there was before that. ``began``: how each of those started."""
    found = {}
    for ref in refs:
        if ref in before and (name := name_of(ref)).endswith((".py", *SCRIPT)):
            raw = its = None
            if other := began.get(ref):
                its = _given(ws, other, ref) if ref in other["before"] else NOTHING
            else:
                with suppress(OSError, AtipSpecError):
                    raw = read_regular(local(ws.repository(ref.split(":")[1]), name))
                    its = reading(name, raw)
            if other or its and digest(raw) == before[ref]:
                found[ref] = {"of": AS_READ + before[ref], **({field: its[field] for field in NOTHING} if its else dict.fromkeys(NOTHING))}
                if _shared(name):
                    found[ref]["checks"] = asserted(name, raw) if not other else _checked(ws, other, ref) if ref in other["before"] else {}
    return found


def _held(ws, start, ref, held=None):
    """(what was noted of a file when a work started, or None, and else what a commit has of it, or None)"""
    note = (start.get("names") or {}).get(ref)
    if note and note["of"] == AS_READ + str(start["before"][ref]):
        return note, None
    return None, (committed(ws, start, [ref]) if held is None else held()).get(ref)


def _given(ws, start, ref, held=None):
    """What a file gave when a work started. None when nothing says it."""
    note, raw = _held(ws, start, ref, held)
    return reading(name_of(ref), raw) if note is None else note if note["names"] is not None else None


def _checked(ws, start, ref, held=None):
    """What a file that tests share checked when a work started."""
    note, raw = _held(ws, start, ref, held)
    return asserted(name_of(ref), raw) if note is None else note.get("checks") or {}


def _imports(db, owners, of=""):
    """(who, what its import says, what it means, the files that it could mean, what it takes: see takes.py) of these files, as the index has
    it. ``of``: only of that one."""
    for who, *its in db.execute("SELECT owner,specs,means,takes FROM imports WHERE owner IN (SELECT value FROM json_each(?)) AND instr(means,?)",
                                (json.dumps(owners), of)):
        for spec, meant, marks in zip(*(lines.split("\n") for lines in its)):
            if spec and of in meant:
                target, *could = meant.split("\t")
                yield who, spec, target, could, marks.split()


class _Work:
    """The files that a work changed, as they were when it started and as they are. ``read(ref)``: what a file holds now."""

    def __init__(self, db, ws, start, files, read):
        self.db, self.ws, self.start, self.read = db, ws, start, read
        self.there = {row[0]: row[1] for row in db.execute("SELECT id,sha FROM files WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(files),))}
        before = start["before"]
        proven = [ref for ref in files if not unproven(name_of(ref))]
        self.changed = [ref for ref in proven if ref in before and self.there.get(ref) != before[ref]]
        self.held = cache(lambda: committed(ws, start, self.changed[:MANY]))
        self.was = cache(lambda ref: _given(ws, start, ref, self.held))
        self.text = cache(lambda ref: (read(ref) or b"").decode("utf-8", "replace"))
        self.of_tests = cache(self._of_tests)
        self.altered = cache(self._altered)
        self.users = {ref: self.using(ref) for ref in self.changed}
        # One that was not there has as users those that are written with it. Any other already had that name for another thing.
        self.new = {ref: its for ref in proven if ref in self.there and ref not in before and (its := self.as_they_were(self.using(ref)))}
        self.grows = any(ref in self.there and ref not in before for ref in proven)

    def using(self, ref):
        """Who imports a file, or could. That a test uses what only tests are made of says nothing."""
        targets = [ref, gone(ref), *(() if ref in self.there else unsure(self.db, ref))]
        rows = self.db.execute("SELECT owner FROM edges WHERE target IN (SELECT value FROM json_each(?)) AND type IN ('imports','could-import') AND owner!=?", (json.dumps(targets), ref))
        return {who for who, in rows if not (self.of_tests(ref) and self.of_tests(who))}

    def as_they_were(self, refs):
        now = dict(self.db.execute("SELECT id,sha FROM files WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(sorted(refs)),)).fetchall())
        return {ref for ref in refs if self.start["before"].get(ref) == now.get(ref)}

    def _of_tests(self, ref):
        """Whether tests are made of it, and nobody is asked to prove it: it is where tests are, or is called as one and has tests. One that
        is gone is missed by who names it, and when it checks less than it did, what passes says less."""
        name = name_of(ref)
        if not OF_TESTS.search(name) and not (NAMED.search(name) and DECLARED.search(self.text(ref))):
            return False
        if ref in self.changed and ref in self.there and _shared(name):
            before, now = _checked(self.ws, self.start, ref, self.held), asserted(name, self.read(ref))
            return not any(less < many for its, was in before.items() for less, many in zip(now.get(its, was), was))
        return ref in self.there or ref not in self.changed

    def _altered(self, ref):
        """(what it gave, what it gives, and what _altered says of both). None in the place of the first when nothing can tell what changed."""
        was, now = self.was(ref), reading(name_of(ref), self.read(ref)) if ref in self.there else None
        return (was, now, *_altered(was, now)) if was and now else (None, now, {LOADS}, set(), set())

    def takes(self, ref, every):
        """{who: [what it takes of what changed in this file]}"""
        was, now, *its = self.altered(ref)
        users, found, loads = sorted(self.users[ref]), {}, []
        if was is None or not any(its):
            return dict.fromkeys(users if was is None else (), [])
        acting = _acting(was, now, *its)
        for some in (users,) if every else (users[:FEW], users[FEW:]):  # most times one of the first ones already says it
            already = self.as_they_were(some)
            for who, takes in self.taken(ref, some):
                hit = _counted(was, now, *its, who in already, takes)
                if hit is not None:
                    found[who] = hit
                    if not every:
                        return found
                acting = acting - takes.names
                loads += [who] * takes.loads()
        return {**dict.fromkeys(loads, sorted(acting)), **found} if acting else found

    def taken(self, ref, users):
        """(who, what it takes of a file) of these ones."""
        links = {who: [] for who in users}
        for who, _, target, could, marks in _imports(self.db, [*links], ref):
            file, _, name = target.partition("#")
            if file == ref or ref in could:
                links[who].append((name if file == ref else None, marks))
        for who, said in links.items():
            yield who, Taken(name_of(who), said or [(None, [])], lambda who=who: self.text(who))

    def took(self):
        """The same, of what each changed file took of another one when the work started: it may take nothing of it now, or be there no more."""
        found, modules, changed = {}, None, self.changed[:MANY]
        called = {re.split(r"[/:]", ref)[-1].partition(".")[0] for ref in changed}
        for who in changed:
            its = self.was(who)
            now = {spec: target for _, spec, target, *_ in _imports(self.db, [who])} if its else {}
            still = {*now}
            for spec, names in its["takes"].items() if its else ():
                if spec not in now and called.isdisjoint({*re.split(r"[/.#]", spec), "index", "__init__"}):
                    continue  # of a file that is as it was
                if spec not in now:
                    modules = modules or self.modules()
                    now[spec] = modules.meant(who, spec)[0]
                file, _, name = now[spec].partition("#")
                for ref in (ref for ref in changed if ref != who and file in (ref, gone(ref)) and not (self.of_tests(ref) and self.of_tests(who))):
                    _, gives, altered, _, fresh = self.altered(ref)
                    if who not in self.there and not fresh and not self.grows:
                        continue  # both went, and nothing came in their place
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
