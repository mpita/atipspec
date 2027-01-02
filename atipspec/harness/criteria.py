"""What reports of tests prove of the specifications in this checkout: one state for each criterion, from the files alone.

It is for whoever has the repository and nothing else, such as a pipeline. It runs no command, needs no record of the machine
where the work was done, and believes nobody: a criterion passes only when every result of the tests that it names did. The
same files give the same answer. What stops a delivery is decided by who runs it, with the exit code or with these states:

* ``PASSED``: every test that it names passed.
* ``FAILED``: one of them failed.
* ``SKIPPED``: one of them did not run although its report names it.
* ``NOT_RUN``: no report that counts has it.
* ``AMBIGUOUS``: the reports have different results that could be of it, and do not say which one is.
* ``GONE``: the test that it names is no longer in the code.
* ``NO_TEST``: it names no test, and does not say that a person checks it.
* ``ABSENT``: its test is in a repository that is not in this checkout.
* ``MANUAL``: a person checks it. It never counts as passed.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from collections import Counter
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from ..errors import AtipSpecError
from ..gitrepo import git
from ..junit import bare, covers, declared, own, read_report, report_time
from ..trust import digest, read_regular
from . import drafts, specs
from .given import waiting
from .quality import PROGRAM, TEST_PATH, listed
from .store import clean_text, unread
from .workspace import local

# The worst of the tests of a criterion is that of the criterion.
STATES = ("FAILED", "GONE", "NO_TEST", "ABSENT", "AMBIGUOUS", "SKIPPED", "NOT_RUN", "PASSED")
MANUAL = "MANUAL"
UNUSABLE = ("missing", "invalid", "empty", "stale")  # a report of which nothing counts
TITLES = re.compile(r"^\.(?:[cm]?[jt]sx?|vue|svelte)$")  # where the class of a result is a text that anybody writes
BUILT = ("target", "build", "TestResults")  # where Maven, Gradle and .NET leave the reports, inside the folder of each module


def _files(ws, given):
    """The reports asked for: a file, or every XML file directly inside a folder, as some runners leave them."""
    found = []
    for name in given:
        try:
            path = local(ws.root, name.rstrip("/"))
            found += sorted(f"{name.rstrip('/')}/{p.name}" for p in path.glob("*.xml")) if path.is_dir() else [name]
        except AtipSpecError:
            found.append(name)  # it is said below why it cannot be read
    return list(dict.fromkeys(found))


def _since(db, ws, given):
    """{repository: (when its commit was made, when the latest file of it that is not committed changed)}, in nanoseconds: a
    report from before says nothing of what is here. Without Git, or without a commit, every program and test counts."""
    found = {}
    for repo in ws.repos:
        root, commit, changed, names = ws.repository(repo), 0, 0, set()
        with suppress(OSError, ValueError, subprocess.SubprocessError):
            done = git(root, "log", "-1", "--format=%ct")
            commit = int(done.stdout.strip() or 0) * 10**9 if not done.returncode else 0
            names = listed(root, "diff", "-z", "--relative", "--no-renames", "--name-only", "HEAD") | {
                name for name in listed(root, "ls-files", "-z", "-o", "--exclude-standard") if TEST_PATH.search(name) or PROGRAM.search(name)}
        if not commit:
            names = {name for name, in db.execute("SELECT path FROM files WHERE repo=?", (repo,)) if TEST_PATH.search(name) or PROGRAM.search(name)}
        for name in names:
            path = root / name
            if path in given:
                continue  # two reports in a folder of tests: the second one changes nothing of what the first one ran
            while not os.path.lexists(path) and path != root:
                path = path.parent  # it was removed: its folder changed then
            with suppress(OSError):
                changed = max(changed, path.lstat().st_mtime_ns)
        found[repo] = commit, changed
    return found


def _stale(ws, since, repo, ran, written):
    """Whether what a report ran is from before what is in the folder of its repository."""
    inside = [since[other] for other in ws.repos if ws.repository(other).is_relative_to(ws.repository(repo))]
    second = 10**9  # what a clock leaves out
    return (ran or written) + second < max(commit for commit, _ in inside) or written < max(changed for _, changed in inside)


def _kept(root, path):
    """Whether Git has this report: its date is then that of the checkout, and not of the tests."""
    with suppress(OSError, ValueError, subprocess.SubprocessError):
        return bool(listed(root, "ls-files", "-z", "--", path.resolve().relative_to(root).as_posix()))
    return False


def _repository(ws, path):
    """The repository whose folder a report is in: the closest one."""
    place = (ws.root / path).resolve()
    return max((len(ws.repository(repo).parts), repo) for repo in ws.repos if place.is_relative_to(ws.repository(repo)))[1]


def read(db, ws, given):
    """[(what is said of a report, its cases)], in the order asked for."""
    names, found = _files(ws, given), []
    since = _since(db, ws, {ws.root / name for name in names})
    for name in names:
        said = {"path": name, "repository": None, "sha256": None, "problem": None, "detail": None, "ran": None, "cases": {}}
        cases = []
        try:
            path = local(ws.root, name)
            if not path.is_file():
                said.update(problem="missing", detail="there is no such file")
            else:
                said.update(repository=_repository(ws, name), sha256=digest(read_regular(path)))
                cases = read_report(path)
                said["cases"] = dict(sorted(Counter(case["status"] for case in cases).items()))
                ran = report_time(path)
                said["ran"] = ran and datetime.fromtimestamp(ran // 10**9, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                wanted = declared(path)
                if ran and ran > (time.time() + 86400) * 10**9:
                    said.update(problem="invalid", detail=f"it says that it ran on {said['ran']}, and that day has not come")
                elif not ran and _kept(ws.repository(said["repository"]), path):
                    said.update(problem="stale", detail="it is kept in Git and does not say when the tests ran")
                elif _stale(ws, since, said["repository"], ran, path.stat().st_mtime_ns):
                    said.update(problem="stale", detail="the tests ran before the last change: run them again")
                elif not cases:
                    said.update(problem="empty", detail="it has no test")
                elif wanted["tests"] > len(cases) or wanted["failed"] > said["cases"].get("failed", 0):
                    said.update(problem="incomplete", detail=f"it says {wanted['tests']} tests, {wanted['failed']} failed, and has "
                                f"{len(cases)}, {said['cases'].get('failed', 0)} failed")
        except (AtipSpecError, OSError, ValueError) as exc:
            said.update(problem="invalid", detail=clean_text(str(exc).replace(str(ws.root), "."), 200))
        found.append((said, [] if said["problem"] in UNUSABLE else cases))
    return found


def _said(path, case):
    """What a result says of its file, name by name: `tests.test_a.Case` is of `tests/test_a.py`. Where a test has a title,
    only what looks like a file is one: the name of a group says nothing of it."""
    kind = Path(path).suffix
    said = (case.get("file") or case["classname"]).replace("\\", "/")
    if TITLES.search(kind) and not said.endswith(kind):
        return []
    said = said.removesuffix(kind) + (f"::{case['name']}".rpartition("::")[0] if kind == ".rs" else "")
    return [part for part in re.split(r"[./$:+]+", said) if part]


def _alike(name, said):
    """How many names, from that of the file back, a file and what a result says of its own have alike. 0: it is not that file."""
    path = Path(name)
    place, its = (re.split(r"[./]", part) if part not in ("", ".") else [] for part in (path.parent.as_posix(), path.stem))
    if path.suffix == ".go" or path.name == "mod.rs":
        its = []  # the package is its folder
    names, best = [*place, *its], 0
    if path.suffix == ".php":  # `Tests\Unit` is written in `tests/Unit`
        names, said = ([part.casefold() for part in parts] for parts in (names, said))
    for end in range(1, len(said) + 1):
        size = 0
        while size < min(end, len(names)) and said[end - 1 - size] == names[-1 - size]:
            size += 1
        best = max(best, size if size >= max(1, len(its)) else 0)
    return best


class Files:
    """The files of each repository and what they say, looked at once for all the criteria."""

    def __init__(self, ws, db):
        self.ws, self.db, self.names, self.said, self.found, self.there = ws, db, {}, specs.Texts(ws), {}, {}

    def here(self, repo):
        """Whether this repository is in this checkout."""
        if repo not in self.there:
            self.there[repo] = repo in self.ws.repos and self.ws.repository(repo).is_dir()
        return self.there[repo]

    def of(self, repo, kind):
        """The names with this ending, and the same by the last part of what a runner would call each one."""
        if (repo, kind) not in self.names:
            names = [name for name, in self.db.execute("SELECT path FROM files WHERE repo=? ORDER BY path", (repo,)) if name.endswith(kind)]
            by = {}
            for name in names:
                path = Path(name)
                last = path.parent.name if kind == ".go" or path.name == "mod.rs" else path.stem
                by.setdefault(last.rpartition(".")[2].casefold(), []).append(name)
            self.names[repo, kind] = names, by
        return self.names[repo, kind]

    def text(self, repo, name):
        return self.said.text(f"file:{repo}:{name}", "replace") or ""

    def with_name(self, repo, kind, last):
        """Those where a test can have this name: a title is written between quotes, whole."""
        if (repo, kind, last) not in self.found:
            whole = re.compile("|".join(re.escape(f"{mark}{last}{mark}") for mark in "'\"`") if TITLES.search(kind)
                               else rf"(?<!\w){re.escape(last)}(?!\w)")
            self.found[repo, kind, last] = {name for name in self.of(repo, kind)[0]
                                            if whole.search(self.text(repo, name).replace("\\", "") if TITLES.search(kind) else self.text(repo, name))}
        return self.found[repo, kind, last]


def _could_be(files, repo, path, last, case, report):
    """The files of this repository that a result can be of: those that are most like what it says or, when it says nothing,
    each one that has a test with that name. One with the same name in two packages can be of both, unless the report is in the
    folder of one of them."""
    kind, root, said = Path(path).suffix, files.ws.repository(repo), _said(path, case)
    every, by = files.of(repo, kind)
    # The file of the test counts also when it is not in the index.
    alike = {name: _alike(name, said) for name in {path, *(name for part in said for name in by.get(part.casefold(), ()))}} if said else {}
    best = max(alike.values(), default=0)
    if any((root / its).is_file() for n in range(best + 1, len(said) + 1) if (its := "/".join(said[:n]) + kind) not in alike):
        return []  # it is of a file that Git ignores, such as a copy that a build makes
    if best:
        found = [name for name, size in alike.items() if size == best]
        if kind in (".go", ".rs"):  # no test comes from another file, and all those of a folder in Go are one package, with one test of each name
            has = files.with_name(repo, kind, last)
            found = [name for name in found if name == path or name in has and not (kind == ".go" and Path(name).parent == Path(path).parent)]
    else:
        its = kind == ".rs" or not TEST_PATH.search(path)  # there a test is in any file
        found = list({path, *(name for name in files.with_name(repo, kind, last) if its or TEST_PATH.search(name))})
    folder = (files.ws.root / report).resolve().parent
    if folder.is_relative_to(root):
        parts = folder.relative_to(root).parts
        folder = root.joinpath(*parts[:next((n for n, part in enumerate(parts) if part in BUILT), len(parts))])
        if folder != root:
            found = [name for name in found if (root / name).is_relative_to(folder)] or found
    return found


def _named(ws, repo, case, whole):
    """The repositories whose folder a result says that it is in. ``whole``: the folder of the report is that of this repository."""
    place = "/" + re.sub(r"[.$\\]", "/", (case.get("file") or case["classname"])) + "/"
    return {name for name, spec in ws.repos.items() if spec["path"] != "." and f"/{spec['path'].replace('.', '/')}/" in place
            and (not whole or name == repo or ws.repository(name).is_relative_to(ws.repository(repo)))}


def results(files, repo, test, reports, anywhere=False):
    """The results that name this test, and whether each is of it for sure. A report in the folder of another repository is
    never of this one, unless it is asked for (``anywhere``), and one that covers several has to say in which each test is."""
    ws, (path, _, rest) = files.ws, test.partition("::")
    last, found = bare(rest.rpartition("::")[2]) if rest else "", []
    for said, cases in reports:
        whole = said["repository"] == repo
        if not (whole or anywhere or ws.repository(repo).is_relative_to(ws.repository(said["repository"] or "root"))):
            continue
        for case in cases:
            if covers(test, case):
                could = _could_be(files, repo, path, last, case, said["path"]) if rest else [path]
                named = _named(ws, repo, case, whole)
                if path in could and (not named or repo in named):
                    found.append((case, len(could) < 2 and (whole or bool(named)), said["path"]))
    if rest and found:
        kept, sure = own(test, files.text(repo, path), [case for case, *_ in found])
        kept = set(map(id, kept))
        found = [(case, alone and sure, report) for case, alone, report in found if id(case) in kept]
    return [(case["status"], alone, report, case["id"]) for case, alone, report in found]


def _split(repo, test):
    """The repository of a test that a specification of ``repo`` names, and the test without it."""
    other = specs.OTHER.match(test)
    return (other[1], specs.OTHER.sub("", test, count=1)) if other else (repo, test)


def of_a_work(files, repo, test, reports):
    """How each result that can be of this test ended, for the work that wrote it: [status]. Those of another file, group or
    title are left out here as well. ``reports``: [(path, cases)]."""
    ws, (repo, test) = files.ws, _split(repo, test)
    if not files.here(repo):
        return []
    given = [({"path": path, "repository": _repository(ws, path)}, cases) for path, cases in reports]
    return [status for status, *_ in results(files, repo, test.replace("#", "::", 1), given, anywhere=True)]


def _state(files, repo, test, reports):
    """(state, results) of a test that a criterion names."""
    repo, test = _split(repo, test)
    if not files.here(repo):
        return "ABSENT", []
    test = test.replace("#", "::", 1)
    if not specs._alive(files.said, specs.linked(repo, test)):
        return "GONE", []
    found = results(files, repo, test, reports)
    if not found:
        return "NOT_RUN", []
    known, doubtful = ({status for status, sure, *_ in found if sure is which} for which in (True, False))
    if doubtful and (not known or doubtful != {"passed"}):  # what passed may be another one, and what failed may be this one
        return "AMBIGUOUS", found
    return ("FAILED" if "failed" in known else "PASSED" if known == {"passed"} else "SKIPPED"), found


def _criterion(files, repo, key, its, reports):
    entry = {"id": key, "text": clean_text(its["text"], 400), "state": MANUAL, "tests": []}
    if its["method"] == "manual":
        return entry
    for test in its["tests"]:
        state, found = _state(files, repo, test, reports)
        entry["tests"].append({"test": test, "state": state, "results": [
            {"report": report, "case": case, "status": status} for status, _, report, case in sorted(found, key=lambda f: (f[2], f[3], f[0]))]})
    entry["state"] = min((t["state"] for t in entry["tests"]), key=STATES.index, default="NO_TEST")
    return entry


def evaluate(db, ws, given=()):
    """What the reports ``given`` prove of the specifications in this checkout, or None when there are none. What waits for a
    person says nothing here: it is on this machine only, and nobody accepted what it adds or takes out."""
    refs, accepted, waits = [], {}, waiting(ws)
    for row in db.execute("SELECT id,repo,path,sha FROM files WHERE path GLOB '.atipspec/specs/*.md' ORDER BY repo,path"):
        ref, repo, path, sha = row
        if ref in waits and (its := specs._under(ws, ref)) is not None:  # the index has what waits in its place
            if (said := drafts.agreed(ws, ref)) is None:
                continue
            accepted[ref], sha = its, digest(said)
        refs.append((ref, repo, path, sha))
    if not refs:
        return None
    reports, pages, files = read(db, ws, given), [], Files(ws, db)
    broken = {ref: why for ref, why in unread(db).items() if ref not in accepted}
    for ref, repo, path, sha in refs:
        its = accepted[ref] if ref in accepted else specs.shape(ws, ref, files.said)
        page = {"repository": repo, "path": path, "sha256": sha, "retired": bool(its.get("retired")), "problem": None, "criteria": [], "lost_code": []}
        pages.append(page)
        if page["retired"]:
            continue
        wrong = [*(its.get("problems") or ()), *(f"{key} is not written as a criterion" for key in its.get("unread") or ())]
        if wrong or broken.get(ref) or not its.get("criteria"):
            page["problem"] = clean_text("; ".join(wrong) or broken.get(ref) or "no criterion can be read in it", 300)
        for key, one in sorted((its.get("criteria") or {}).items()):
            page["criteria"].append(_criterion(files, repo, key, one, reports))
            page["lost_code"] += [name for name in one["code"] if not specs._alive(files.said, specs.linked(repo, name))]
    states = Counter(one["state"] for page in pages for one in page["criteria"])
    absent = sorted(repo for repo in ws.repos if not ws.repository(repo).is_dir())
    return {
        "schema": 1,
        "summary": {**{state: states.get(state, 0) for state in (*STATES, MANUAL)}, "criteria": sum(states.values()),
                    "specifications": len(pages), "retired": sum(page["retired"] for page in pages),
                    "unreadable": sum(bool(page["problem"]) for page in pages), "reports": len(reports),
                    "unusable_reports": sum(bool(said["problem"]) for said, _ in reports), "absent_repositories": len(absent)},
        "reports": [said for said, _ in reports],
        "specifications": pages,
        "absent_repositories": absent,
    }


def verdict(found):
    """(failures, what is not proven) of an evaluation: the first ones are the exit code 1, and the second ones 2."""
    failures, open_ = [], []
    for page in found["specifications"]:
        name = f"{page['repository']}:{page['path']}" if page["repository"] != "root" else page["path"]
        for one in page["criteria"]:
            if one["state"] in ("PASSED", MANUAL):
                continue
            tests = ", ".join(t["test"] for t in one["tests"] if t["state"] == one["state"])
            (failures if one["state"] == "FAILED" else open_).append(f"{name} {one['id']} {one['state']}{': ' * bool(tests)}{tests}")
        if page["problem"]:
            open_.append(f"{name}: {page['problem']}")
    for said in found["reports"]:
        if said["problem"]:
            open_.append(f"{said['path']} {said['problem']}: {said['detail']}")
    open_ += [f"The repository {repo} is not here: its specifications were not looked at" for repo in found["absent_repositories"]]
    return failures, open_


def text(found, result, failed=(), limits=()):
    """The same, for who reads the log of a pipeline. ``failed``: all that did, whether or not a criterion names it. ``limits``: all that
    was not proven or could not be looked at, that makes the result partial as well."""
    counts = found["summary"]
    failures, open_ = verdict(found)
    told, known = {*failures}, {*open_}
    failures += [item for item in failed if item not in told]
    unseen = [clean_text(item, 600) for item in limits if item not in known]
    manual = [f"{page['path']} {one['id']}: {clean_text(one['text'], 100)}" for page in found["specifications"] for one in page["criteria"]
              if one["state"] == MANUAL]
    lost = [f"{page['path']}: {', '.join(page['lost_code'])}" for page in found["specifications"] if page["lost_code"]]
    lines = [f"{result}  {counts['PASSED']} of {counts['criteria'] - counts[MANUAL]} criteria proven by {counts['reports']} reports, in "
             f"{counts['specifications'] - counts['retired']} specifications"]
    for title, items in (("Failed", failures), ("Not proven", open_), ("Not checked", unseen), ("For a person to check", manual),
                         ("Code that is no longer there", lost)):
        lines += [f"{title} ({len(items)})", *(f"  - {re.sub(r'[ ]{2,}', ' ', item)}" for item in items)] if items else []
    return "\n".join(lines)
