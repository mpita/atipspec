"""Deterministic evidence for changes since a cooperative task started.

Test strength is compared per test, not only by totals: removed tests, fewer or trivial
assertions, new skips or focused tests, assertions replaced by weaker forms, changed
expected literals, relaxed test configuration and disabled CI checks. Every signal is
static and explainable; none proves behaviour, which only executed reports can show.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
from contextlib import suppress

from .. import testlines
from ..errors import AtipSpecError
from ..gitrepo import contents, git, history, lineage
from ..junit import read_report, report_time
from ..trust import date_time, digest, read_regular
from . import drafts
from .store import conflicts, unread
from .tracking import REPORT, SETTLED, commit_of, delicate, difference, drifted, footprint, given_back, revisions
from .workspace import local

TEST_PATH = re.compile(r"(^|/)(test[s]?/|test_|__tests__/)|[._](test|spec)\.")
CONFIG_PATH = re.compile(
    r"(^|/)(pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml|\.coveragerc|jest\.config\.\w+|vitest\.config\.\w+|"
    r"karma\.conf\.\w+|\.mocharc\.\w+|package\.json|phpunit\.xml|codecov\.ya?ml)$"
)
CI_PATH = re.compile(r"(^|/)(\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.yml|Jenkinsfile|azure-pipelines\.yml)$")
PROGRAM = re.compile(r"\.(?:py|[cm]?[jt]sx?|vue|svelte|go|rs|rb|java|kt|cs|php|swift)$")
# Configuration patterns that exclude, deselect or tolerate failing checks.
RELAXING = re.compile(
    r"(--deselect|--ignore(?:-glob)?=?|-k\s+['\"]?not\b|testPathIgnorePatterns|coveragePathIgnorePatterns|"
    r"modulePathIgnorePatterns|\bomit\s*=|fail_under\s*=\s*0\b|--cov-fail-under=0|"
    r"continue-on-error:\s*true|\|\|\s*true\b|--no-verify|allow_failure:\s*true|passWithNoTests|"
    r"--exitfirst=0|pragma:\s*no cover|istanbul ignore|c8 ignore)",
    re.IGNORECASE,
)
STRONG = re.compile(r"assert(?:Equals?|(?:Not|Almost|Count|Dict|List)Equal|(Not)?In|Raises(Regex)?|Regex|Greater|Less)")


def _literal(node):
    try:
        return repr(ast.literal_eval(node))
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _python(text, every=False):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None
    tests = {}
    skips = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            skips += sum(bool(re.search(r"\b(skip|skipIf|skipUnless|xfail|expectedFailure)\b", ast.unparse(decorator)))
                         for decorator in node.decorator_list)
            if not every and not node.name.startswith("test"):
                continue
            strong = weak = trivial = 0
            expected = []
            for inner in ast.walk(node):
                if isinstance(inner, ast.Assert):
                    test = inner.test
                    if isinstance(test, ast.Constant) and bool(test.value):
                        trivial += 1
                    elif isinstance(test, ast.Compare):
                        strong += 1
                        expected.extend(filter(None, map(_literal, test.comparators)))
                    else:
                        weak += 1
                elif isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute):
                    attr = inner.func.attr
                    if attr in ("skipTest", "skip") or attr.startswith("pytest.skip"):
                        skips += 1
                    if not attr.startswith("assert"):
                        continue
                    args = inner.args
                    if attr in ("assertTrue", "assertIsNotNone") and args and isinstance(args[0], ast.Constant):
                        trivial += 1
                    elif STRONG.fullmatch(attr):
                        strong += 1
                        expected.extend(filter(None, map(_literal, args[1:])))
                    else:
                        weak += 1
            tests[node.name] = {"strong": strong, "weak": weak, "trivial": trivial, "expected": sorted(expected), "times": tests.get(node.name, {}).get("times", 0) + 1}
        elif isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if re.fullmatch(r"(pytest\.)?(skip|importorskip)|unittest\.skip\w*", name):
                skips += 1
    return {"tests": tests, "skips": skips, "focus": 0}


SCRIPTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte")
JS_TEST = re.compile(r"\b(?:it|test)(\.only|\.skip|\.todo)?\s*\(\s*(['\"`])(.+?)\2")


def _javascript(text):
    tests = {}
    blocks = list(JS_TEST.finditer(text))
    for i, match in enumerate(blocks):
        its = _expects(text[match.end() : blocks[i + 1].start() if i + 1 < len(blocks) else len(text)])
        tests[match.group(3)] = {**its, "times": tests.get(match.group(3), {}).get("times", 0) + 1}
    return {
        "tests": tests,
        "skips": len(re.findall(r"\b(?:it|test|describe)\.(?:skip|todo)\b|\bx(?:it|describe|test)\s*\(", text)),
        "focus": len(re.findall(r"\b(?:it|test|describe)\.only\b|\bf(?:it|describe)\s*\(", text)),
    }


def _expects(body):
    """What a piece of a script checks."""
    strong = len(re.findall(r"\.(?:toBe|toEqual|toStrictEqual|toThrow|toContain|toMatch|toHaveLength|toBeCloseTo)\(", body))
    weak = len(re.findall(r"\.(?:toBeTruthy|toBeFalsy|toBeDefined|toBeUndefined|toBeNull)\(", body))
    trivial = len(re.findall(r"expect\(\s*(?:true|1)\s*\)\.(?:toBe\(\s*(?:true|1)\s*\)|toBeTruthy\(\))", body))
    expected = sorted(re.findall(r"\.(?:toBe|toEqual|toStrictEqual)\(\s*([^()]{1,80})\)", body))
    return {"strong": strong - trivial, "weak": weak, "trivial": trivial, "expected": expected}


def asserted(name, raw):
    """How much each function that tests share checks: {its name: [what it compares with a value, all that it checks]}."""
    text = (raw or b"").decode("utf-8", "replace")
    found = (_python(text, every=True) or {"tests": {}})["tests"] if name.endswith(".py") else {"": _expects(text)}
    return {its: [what["strong"], what["strong"] + what["weak"]] for its, what in found.items()}


# What each check rests on, so nobody reads more into a result than it gives (shown with every check).
# deterministic: computed from files, the index and the reports given; repeatable.
# heuristic: pattern analysis of tests (assertion counting, expected values); can miss or over-report.
# human: only a person can settle it (functional acceptance, the decision on HIGH or CRITICAL work).
BASIS = {"objective": "human", "risk": "human", "test strength": "heuristic", "test expectations": "heuristic", "feature": "heuristic"}


def _kind(name):
    kinds = (("test", TEST_PATH), ("test", testlines.PATH), ("config", CONFIG_PATH), ("ci", CI_PATH))
    return next((kind for kind, path in kinds if path.search(name)), None)


def committed_shapes(ws, asked):
    """The shape of each test or check file as committed when the work started, for files changed before AtipSpec saw it (a
    shell command). ``asked``: {file: the revisions then}. None when it is not committed or git is unavailable."""
    places, found = {}, dict.fromkeys(asked)
    for key, was in asked.items():
        _, repo, name = key.split(":", 2)
        commit = str(commit_of(was, repo) or "")
        if _kind(name):
            places.setdefault(repo, {})[key] = f"{commit if re.fullmatch('[0-9a-f]{7,64}', commit) else 'HEAD'}:./{name}"
    for repo, its in places.items():
        held = _held(ws, repo, its.values())
        found.update({key: _shape(place, held[place].decode("utf-8", "replace")) for key, place in its.items() if place in held and len(held[place]) <= 1_000_000})
    return found


def committed(ws, start, files):
    """What these files held when the work started, of those that a commit has as they were: {file: content}. In Windows, Git leaves
    a text with other ends of line than the ones that it keeps."""
    found = {}
    for repo in {ref.split(":", 2)[1] for ref in files}:
        for commit in dict.fromkeys((str(commit_of(start.get("revisions"), repo) or "HEAD"), "HEAD")):
            places = {f"{commit}:./{ref.split(':', 2)[2]}": ref for ref in files if ref.split(":", 2)[1] == repo and ref not in found}
            for place, raw in _held(ws, repo, places).items() if places else ():
                if start["before"][places[place]] in (digest(raw), digest(raw.replace(b"\n", b"\r\n"))):
                    found[places[place]] = raw
    return found


def held_before(ws, start, task, files):
    """What these test files held when the work began or first touched them, and what the commit of then has of the others. Its end is
    compared with this, and a proposal says with this which tests go: the two cannot differ."""
    known = {**start.get("tests", {}), **task.get("_tests", {})}
    return known, committed_shapes(ws, dict.fromkeys(sorted({*files} & {*(start.get("before") or {})} - known.keys()), start.get("revisions")))


# How a file of tests is called, and where they are: whoever runs them looks for one or the other.
NAMED = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test|[^/]*(?:Tests?|Spec)|[^/]*[._](?:test|spec)|__tests__/[^/]+)\.\w+$|\.bats$")
HOME = re.compile(r"(?:^|/)(?:tests?|__tests__|spec)/")
CODE = re.compile(PROGRAM.pattern[:-2] + r"|dart|exs?|c|cc|cpp|cxx|m|mm|scala|groovy|fs|vb|clj|hs|lua|pl|t|bats|sh)$")
# What declares a test, and what else may check something in a file beside the tests that are read one by one.
DECLARED = re.compile(r"\b(?:it|test)(?:\.\w+)*\s*[(`]|\bdef\s+test")
BESIDE = re.compile(r"^assert\b|\bload_tests\b|\.each\b|\bspecify\b|^class\s+\w+\s*\((?!\s*(?:unittest\.)?TestCase\s*\))|"
                    r"^(?!(?:describe|it|test|before\w*|after\w*|jest|vi|sys|unittest|import|require|if|for|from)\b)[\w.]+\(", re.M)


def _still_run(name, other):
    """Whether whoever runs the tests of one file runs those of the other: it is code as it was, and is called or placed as tests are."""
    scripts = name.endswith(SCRIPTS) and other.endswith(SCRIPTS)
    return ((scripts or name.rpartition(".")[2] == other.rpartition(".")[2]) and _kind(other) == "test" and bool(NAMED.search(other) or not NAMED.search(name))
            and bool(HOME.search(other) or not HOME.search(name) or scripts and NAMED.search(other)) and not (other.endswith(".go") and re.search(r"(?:^|/)(?:[_.][^/]*$|testdata/)", other)))


def _has_tests(name, shape):
    """Whether a file has tests, or is called as one of them and is a program."""
    return bool(shape.get("cases") or any(row[0] in "tsw" for row in shape.get("lines") or ()) or CODE.search(name) and NAMED.search(name))


def tests_gone(before, after, paths, held, allowed, let):
    """The test files that are there no more, {file: what a person is asked, or None}. That one is gone is a fact, and only another fact says that
    nothing was lost: they had let it go (``allowed``), this work leaves the same content with another name where tests are run, it was
    empty, or their yes to a proposal named each test that it had, and it had nothing else (``let``). That its tests may be in other files is no fact: they are asked.
    One that is not called as a test, and where no test was seen, is in no answer. ``held``: what was read of each one."""
    new, found = {}, {}
    for path, sha in after.items():
        if path not in before:
            new.setdefault(sha, []).append(path.split(":", 2)[2])
    for path in paths:
        name, shape = path.split(":", 2)[2], held.get(path) or {}
        tests = shape.get("cases") or {}
        if path in allowed or before[path] == digest(b"") or any(_still_run(name, other) for other in new.get(before[path], ())) or (
                tests and shape.get("only") and all((path, test) in let and case.get("times") == 1 for test, case in tests.items())):
            found[path] = None
        elif _has_tests(name, shape):
            found[path] = f"{path}: test file deleted"
    return found


def _held(ws, repo, places):
    """What files held in a commit, of those that were there, each as `commit:./path`."""
    with suppress(OSError, ValueError, subprocess.SubprocessError, AtipSpecError):  # it may not be registered any more
        return contents(ws.repository(repo), places)
    return {}


def listed(root, *args):
    done = git(root, *args)
    if done.returncode:
        raise ValueError("git cannot tell")
    return {item.strip("\n") for item in done.stdout.decode("utf-8", "replace").split("\0")} - {""}


def brought(root, starts, head):
    """The files that the commits of others changed from each of these commits to ``head``, each with the commit that has it as
    they left it: see history(). A file that was changed here afterwards is taken as it was before that."""
    known, first, commits = lineage(root, frozenset(starts), head)
    changed, found = history(root, ".", head, f"{first}..{head}" if first else head) if known else {}, {}
    for start in known:
        earlier, found[start] = {start}, {}
        for commit in reversed(commits):
            earlier.update(commits[commit][1:] if commit in earlier else ())
        if any(p in earlier and p != start and commits.get(p, "-")[0] == made[0] for c, made in commits.items() if c not in earlier for p in made[1:]):
            continue  # a merge went back to before it, and Git does not list what that threw away
        for name, done in changed.items():
            its = [entry for entry in done if entry[0] not in earlier]
            ours = [(commit, before[0]) for commit, others, before, _ in its if not others]
            if its and not ours:
                found[start][name] = head
            elif ours and ours[-1][1] in [after for _, others, _, after in its if others]:
                found[start][name] = f"{ours[-1][0]}^"
    return found


def compared(ws, db, works):
    """What each work is compared with, of (its record, its task): what there was when it started and, of the files that others
    changed since, what they left. The only rule of whose a change is: it looks at contents and never at the state of the task.
    In a repository that the work only depends on, any change matters."""
    from . import access

    works = [({**start, **{field: dict(start.get(field) or {}) for field in ("before", "access", "tests")}}, task) for start, task in works]
    actual, current = revisions(db), footprint(db)
    for repo in ws.repos:
        now = commit_of(actual, repo)
        moved = [(start, task, was) for start, task in works if repo not in task.get("dependencies", ()) and (
            was := commit_of(start.get("revisions"), repo)) not in (None, "", now)]
        if not now or not moved:
            continue
        try:
            found = brought(ws.repository(repo), {was for *_, was in moved}, now)
            touched = any(found.values()) and {*listed(ws.repository(repo), "diff", "-z", "--relative", "--no-renames", "--name-only", now),
                                               *drafts.held(ws.repository(repo))}  # the index has the draft of a page in its place, and nobody brought that
        except (OSError, ValueError, subprocess.SubprocessError):
            continue  # nothing shows that it is of others
        theirs = {}
        for start, task, was in moved:
            for name, commit in found.get(was, {}).items():
                if f"file:{repo}:{name}" in start["before"] or f"file:{repo}:{name}" in current:
                    theirs.setdefault((name, commit), []).append((start, task))
        held = _held(ws, repo, {f"{commit}:./{name}" for name, commit in theirs if commit != now or name in touched})
        for (name, commit), its in theirs.items():
            key = f"file:{repo}:{name}"
            sha, shape = current.get(key), None
            if commit == now and name not in touched:  # it is as they left it, and as the index knows it
                row = db.execute("SELECT payload FROM nodes WHERE id=?", (key,)).fetchone()
                profile = json.loads(row[0] or "null") if row else None
            else:
                raw = held.get(f"{commit}:./{name}")
                sha, profile = (None, None) if raw is None else (digest(raw), access.profile(name, raw))
                shape = _shape(name, raw.decode("utf-8", "replace")) if raw and _kind(name) else None
            for start, task in its:
                task.get("_tests", {}).pop(key, None)
                for field, value in (("before", sha), ("access", profile), ("tests", shape)):
                    start[field].pop(key, None)
                    if value:
                        start[field][key] = value
    return [start for start, _ in works]


def _shape(name, text):
    kind = _kind(name)
    if kind in ("config", "ci"):
        return {"kind": kind, "relaxing": sorted(set(m.group(0).strip().lower() for m in RELAXING.finditer(text)))}
    if not name.endswith((".py", *SCRIPTS)):
        return {"kind": "test", "lines": testlines.read(name, text)}
    shape = _python(text) if name.endswith(".py") else _javascript(text)
    if shape is None:
        return None
    tests = shape["tests"]
    return {
        "kind": "test",
        "tests": len(tests),
        "assertions": sum(t["strong"] + t["weak"] for t in tests.values()),
        "skips": shape["skips"],
        "focus": shape["focus"],
        "cases": tests,
        "only": len(DECLARED.findall(text)) == len(tests) and not BESIDE.search(text),
    }


def initial_tests(ws, paths):
    found = {}
    for key in paths:
        _, repo, name = key.split(":", 2)
        with suppress(PermissionError):  # as one that nobody had read
            if _kind(name) and (path := local(ws.repository(repo), name)).is_file() and path.stat().st_size <= 10**6:
                found[key] = _shape(name, read_regular(path).decode("utf-8", "replace"))
    return {key: shape for key, shape in found.items() if shape is not None}


def _values(literal):
    """Elements of an expected literal, so additions can be told apart from removals."""
    try:
        value = ast.literal_eval(literal)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return {literal}
    if isinstance(value, (list, tuple, set, frozenset)):
        return {repr(v) for v in value}
    if isinstance(value, dict):
        return {repr(item) for item in value.items()}
    return {repr(value)}


def weakening(path, before, after, new=None, gone=None):
    """Explainable reasons a changed test or check file may verify less. ``new``, ``gone``: testlines.moved."""
    if "lines" in before or "lines" in (after or ()):
        return testlines.weakening(path, before.get("lines"), after["lines"] if after else [], new, gone)
    if after is None:
        return [f"{path}: test file removed or unreadable"]
    if before.get("kind", "test") != "test":
        added = sorted(set(after.get("relaxing", [])) - set(before.get("relaxing", [])))
        return [f"{path}: relaxes verification ({', '.join(added)})"] if added else []
    reasons, review = [], []
    cases_before, cases_after = before.get("cases", {}), after.get("cases", {})
    if not cases_before and "tests" in before:  # records written before per-test shapes
        if after["assertions"] < before["assertions"] or after["tests"] < before["tests"]:
            reasons.append(f"{path}: fewer tests or assertions")
    for name, old in cases_before.items():
        new = cases_after.get(name)
        if new is None:
            reasons.append(f"{path}: test {name} removed")
            continue
        if new["strong"] < old["strong"]:
            detail = "replaced by weaker assertions" if new["weak"] > old["weak"] else "fewer assertions"
            reasons.append(f"{path}: {name} {detail}")
        elif new["strong"] + new["weak"] < old["strong"] + old["weak"]:
            reasons.append(f"{path}: {name} fewer assertions")
        if new["trivial"] > old["trivial"]:
            reasons.append(f"{path}: {name} asserts a constant")
        if new["expected"] != old["expected"]:
            # Expected elements present before and gone now (a changed scalar counts as removed).
            removed = sorted(set().union(*map(_values, old["expected"])) - set().union(*map(_values, new["expected"])))
            if removed:
                review.append(f"{path}: {name} no longer expects {', '.join(removed)}")
            else:
                review.append(f"{path}: {name} expected values changed (additions only)")
    if after.get("skips", 0) > before.get("skips", 0):
        reasons.append(f"{path}: new skipped or expected-failure tests")
    if after.get("focus", 0) > before.get("focus", 0):
        reasons.append(f"{path}: focused tests (.only) disable the rest of the suite")
    return reasons + [f"review: {r}" for r in review]


def _newest(ws, changed):
    """When the latest of these files changed, in nanoseconds."""
    newest = 0
    for key in changed:
        _, repo, name = key.split(":", 2)
        path = local(ws.repository(repo), name)
        if path.is_file():
            newest = max(newest, path.stat().st_mtime_ns)
    return newest


def not_given(ws, task, changed):
    """The reports of tests that ran after the last change and that nobody gave to the check, and the tests that were seen
    failing since then, also when their report is gone."""
    newest = _newest(ws, changed)
    there = sorted(path.relative_to(ws.root).as_posix() for path in ws.root.glob(".atipspec/tmp/*.xml"))
    failed = [case["id"] for case in (task.get("failed_first") or {}).values() if case["at"] >= newest]
    return [path for path in there if path not in stale_reports(ws, [path], changed)[0]] if newest else [], sorted(failed)


def stale_reports(ws, reports, changed, db=None):
    """(stale, undecidable). A report is stale when its file or its own run time is older than the
    newest change to the verified files (a touched old report keeps its old run time). A report byte
    for byte identical to one already used before that change is undecidable: a rerun cannot be
    told from a reused file without a run time, so it never counts as fresh."""
    newest, used = _newest(ws, changed), {}
    if db is not None and newest:
        from .records import unseal

        # Sealed evidence records keep the reports they used; recent ones are enough to catch a reuse.
        for row in db.execute("SELECT id,at FROM records WHERE kind='evidence' ORDER BY at DESC LIMIT 200"):
            if not _before(row["at"], newest):
                continue
            try:
                record = unseal(ws, "evidence", row["id"])
            except Exception:  # noqa: BLE001 - an unreadable record proves nothing either way
                continue
            for item in record.get("imported_junit") or []:
                used.setdefault(item.get("sha256"), []).append(row["at"])
    stale, undecidable = [], []
    for report in reports:
        path = local(ws.root, report)
        if not path.is_file() or not newest:
            continue
        run = report_time(path)
        if path.stat().st_mtime_ns < newest or (run is not None and run + 1_000_000_000 < newest):
            stale.append(report)
        elif run is None and any(_before(at, newest) for at in used.get(digest(read_regular(path)), [])):
            undecidable.append(report)
    return stale, undecidable


def _before(at, newest_ns):
    try:
        return date_time(at).timestamp() * 1e9 < newest_ns
    except (ValueError, TypeError):
        return False


def _replaced(failed, ws, reports):
    """Whether a report now supplied could make an earlier failed one good; its own result decides."""
    return failed["path"] in reports or bool(failed["cases"]) and bool(reports) and set(failed["cases"]) <= {
        case["id"] for path in reports if local(ws.root, path).is_file()
        for case in read_report(local(ws.root, path)) if case["status"] == "passed"
    }


def entry(name, status, detail, required=True, **more):
    """One check of a verification, as it is recorded. What is empty is left out."""
    return {"name": name, "status": status, "detail": detail, "required": required, **{k: v for k, v in more.items() if v}}


DEFINES = re.compile(r"^[ \t]*(?:(?:export|default|async|public|static|pub|open)[ \t]+)*(?:"
                     r"(?:def|function\*?|class|func|fn|fun|interface|struct|trait)[ \t]+(\w+)|"
                     r"(?:const|let|var)[ \t]+(\w+)[ \t]*=[ \t]*(?:async[ \t]*)?(?:function\b|\([^()\n]*\)[ \t]*=>|\w+[ \t]*=>))", re.M)


def additions(ws, start, own, after):
    """What this work adds to the program, outside its tests: the files that were not there, and the names that others define
    now and did not when it started. In doubt (a file that Git does not have), nothing."""
    code = [path for path in own if path in after and PROGRAM.search(path) and _kind(path.split(":", 2)[2]) != "test"]
    files, names, asked = [path for path in code if path not in start["before"]], [], {}
    for path in set(code) - set(files):
        _, repo, name = path.split(":", 2)
        commit = str(commit_of(start.get("revisions"), repo) or "")
        asked.setdefault(repo, {})[path] = f"{commit if re.fullmatch('[0-9a-f]{7,64}', commit) else 'HEAD'}:./{name}"
    for repo, its in asked.items():
        held = _held(ws, repo, its.values())
        for path, place in its.items():
            with suppress(OSError, ValueError, AtipSpecError):
                if place in held:
                    then, now = ({a or b for a, b in DEFINES.findall(text.decode("utf-8", "replace"))} for text in (
                        held[place], read_regular(local(ws.repository(repo), path.split(":", 2)[2]))))
                    names += sorted(now - then)
    return files, names


GIT_KEEPS = "Deleted, and Git gives it back (git checkout COMMIT -- PATH): "


def reviewed(task):
    """Whether somebody reviewed the code of this task as it is now."""
    done = (task.get("reviews") or {}).get("code") or {}
    return done.get("result") == "passed" and not done.get("stale")


def checks(db, ws, start, task, after, risk, changed, unexpected, reports, *, unattributed=(), found=None):
    outcomes = []
    failures = []
    unexpected, unattributed = delicate(unexpected, risk), delicate(unattributed, risk)

    def add(name, status, detail, required=False, items=None, report=None, spec=None, unseen=None, untested=None):
        if required and status not in SETTLED:
            detail += "".join(f". {path.split(':', 2)[2]} comes from task {left}" for path, left in (task.get("_came") or {}).items()
                              if any(path.split(":", 2)[2] in item for item in items or ()))
        outcomes.append(entry(name, status, detail, required, items=items, report=report, spec=spec, unseen=unseen, untested=untested))
        if required and status not in SETTLED:
            failures.append(detail)

    def settle(name, items, detail, fine, status="BLOCKED"):
        """A check that a person can answer for: ``items`` say exactly what, and another one is another question."""
        kept = bool(items and risk.get("approved_by")) and set(items) <= set(risk.get("approved_review") or [])
        said = f"Accepted by {risk['approved_by']}. {detail}" if kept else detail if items else fine
        add(name, "ACCEPTED" if kept else status if items else "PASSED", said, True, items=items)

    absent = {path: "taken out of Git" if repo in ws.repos and (ws.repository(repo) / name).exists() else "deleted"
              for path in changed if path not in after for _, repo, name in [path.split(":", 2)]}

    def named(paths):
        """The content is part of what the person sees: a later change of the same file is a new question."""
        return [f"{path} ({'content ' + after[path][:12] if after.get(path) else absent.get(path, 'deleted')})"
                for path in paths]

    add("objective", "UNKNOWN", task["goal"] + " — functional acceptance requires review or named criteria")
    own = [path for path in changed if path not in unattributed]
    add(
        "implementation",
        "PASSED" if own else "FAILED",
        f"{len(own)} indexed changes" if own else "No indexed implementation change. Make the change. If there is "
        f"nothing to change, a person closes it: atipspec task cancel {task['id'][:12]}",
        True,
    )
    settle("scope", named(unexpected), f"Files outside the declared scope ({len(unexpected)}): {', '.join(unexpected)}", "Scoped change", "FAILED")
    # The rest of what nobody knows who changed is named, and what it holds has the checks below.
    if items := named([path for path in unattributed if path not in after or path in (risk.get("content") or {})]):
        settle("authorship", items, f"Changed while this task was open, and nothing shows who changed them ({len(items)}): " + "; ".join(items)
               + ". Revert them, or a person confirms that they are not part of this task", "")
    before = start["before"]
    deleted = delicate([key for key in own if key in before and key not in after], risk)
    back = given_back(db, before, deleted)
    new = {sha: key for key, sha in after.items() if key not in before}
    moved = {key: new[before[key]] for key in deleted if before[key] in new}  # it has another name, and the same content: nothing was lost
    unauthorized = [key for key in deleted if key not in (task.get("authorized_deletions") or []) and key not in back and key not in moved]
    if deleted and not unauthorized and moved.keys() >= {*deleted} - {*back} - {*(task.get("authorized_deletions") or [])} and moved:
        add("deletion", "PASSED", "Another name, and the same content: " + ", ".join(f"{key} is {now}" for key, now in moved.items()), True)
    elif deleted and not unauthorized and back:
        add("deletion", "PASSED", f"{GIT_KEEPS}{', '.join(back)}", True)
    elif deleted:
        what = "Taken out of Git" if "taken out of Git" in map(absent.get, unauthorized) else "Deleted"
        settle("deletion", named(unauthorized), f"{what} without a person's authorization ({len(unauthorized)}): "
               + ", ".join(unauthorized) + f". Restore the files, or a person accepts that they are {what.lower()}",
               "A person authorized the deletion before it ran: " + ", ".join(deleted[:10]))
    new_refs = revisions(db)
    drift = [f"{repo} at {now.get('branch')} {now.get('revision')}" for repo in drifted(task, new_refs) for now in [new_refs.get(repo) or {}]]
    settle("reference revisions", drift, "Changed references: " + ", ".join(drift), "References stable")
    related = set(task["dependencies"])
    dependency_changes = [f for f in difference(before, after) if f.split(":")[1] in related]
    manifest_changes = [
        f
        for f in changed
        if re.search(r"(?:lock|package.json|requirements.*txt|pyproject.toml|go.mod|Cargo.toml)$", f)
    ]
    if dependency_changes:
        settle("dependencies", named(dependency_changes), "Dependency changed: " + ", ".join(dependency_changes), "")
    else:
        add("dependencies", "UNKNOWN" if manifest_changes else "PASSED",
            "Review dependency declarations: " + ", ".join(manifest_changes) if manifest_changes else "No dependency drift")
    if broken := {path: why for path, why in unread(db).items() if path in changed}:
        items = [f"{item}: {why}" for item, why in zip(named(broken), broken.values(), strict=True)]
        settle("static analysis", items, "AtipSpec cannot read what this work changed, so nothing in it was checked: "
               + "; ".join(items) + ". Correct it, or a person accepts it as it is", "")
    issues = conflicts(db)
    add(
        "architecture and contracts",
        "FAILED" if issues else "PASSED",
        " | ".join(issues[:5]) if issues else "No declared conflicts detected",
        True,
    )
    current = initial_tests(ws, changed)
    weakened, review = [], []
    existed = set(start.get("before") or {})
    # Changed without a captured baseline (a shell command wrote it): compare with the committed
    # version; with none, weakening cannot be ruled out and a person reviews it.
    away = [path for path in changed if path in existed and path not in after and _kind(path.split(":", 2)[2]) == "test"]
    baseline, committed = held_before(ws, start, task, {*current, *away})
    unknown = [path for path, shape in committed.items() if shape is None and path in current and current[path].get("lines") != []]
    baseline.update({path: shape for path, shape in committed.items() if shape is not None})
    from .specs import let_go

    let = let_go(db, ws, task)
    lost = tests_gone(start["before"], after, away, baseline, task.get("authorized_deletions") or (), let)
    let_go_whole = [path for path in lost if path in (task.get("authorized_deletions") or ()) and _has_tests(path.split(":", 2)[2], baseline.get(path) or {})]
    # Those that are let go with all that they had are said, as each test of a file that stays.
    accepted = [f"{path}: test {name} removed" for path, name in sorted(let) if path in lost and not lost[path]]
    baseline = {path: shape for path, shape in baseline.items() if path not in away}
    # What is there and could not be read (over 1 MB), or is gone and nobody had read.
    unlike = [f"{path} (its content was not read)" for path in changed
              if _kind(path.split(":", 2)[2]) and path not in current and path not in lost and (path in after or path not in baseline)]
    # Code of a language that writes its tests in the same file is no test, if it has none.
    current = {path: s for path, s in current.items() if s.get("lines") != [] or baseline.get(path, {}).get("lines")}
    new, gone = testlines.moved([[side.get(path, {}).get("lines") for side in (baseline, current)]
                                 for path in changed if path not in unknown])
    # One of two with the same name, or of a work that an earlier version began, is not told from the other: that is asked.
    given = {f"{path}: test {name} removed" for path, name in let if (baseline.get(path) or {}).get("cases", {}).get(name, {}).get("times") == 1}
    weakened += filter(None, lost.values())
    for path in sorted(set(changed) & set(baseline)):
        for reason in weakening(path, baseline[path], current.get(path), new, gone):
            if reason in given:
                accepted.append(reason)
                continue
            mark, _, said = reason.partition(": ")
            kind = {"review": review, "unlike": unlike}.get(mark)
            weakened.append(reason) if kind is None else kind.append(said)
    for path in sorted(set(current) - set(baseline)):
        shape = current[path]
        if shape["kind"] != "test" and shape.get("relaxing"):
            weakened.append(f"{path}: new configuration relaxes verification ({', '.join(shape['relaxing'])})")
        elif shape.get("lines", ()) is None:
            unlike.append(f"{path} ({testlines.UNKNOWN})")
        elif shape["kind"] == "test" and shape.get("focus"):
            weakened.append(f"{path}: focused tests (.only) disable the rest of the suite")
    tests_changed = [p for p in current if current[p]["kind"] == "test"]
    if weakened:
        settle("test strength", weakened, "Possible weakening: " + "; ".join(weakened)
               + (f". Not compared, read it: {', '.join(unlike)}" if unlike else ""), "")
    elif unlike:
        add("test strength", "SKIPPED", f"Not compared, read it: {', '.join(unlike)}")
    elif accepted:  # they read it with what they no longer ask for: it is not asked again
        add("test strength", "ACCEPTED", f"Accepted before it was written, with what the specification no longer asks for: {'; '.join(accepted)}")
    else:
        add("test strength", "PASSED" if tests_changed or current else "SKIPPED", f"Compared {len(current)} changed test or verification files")
    def explained(reason):
        # A removed expectation the objective names (a renamed label, a changed limit) is intended.
        values = reason.split(" no longer expects ", 1)[1].split(", ")
        goal = task["goal"].lower()
        return all(v.strip("'\"").lower() in goal for v in values if v.strip("'\""))

    removals = [r for r in review if "no longer expects" in r and not explained(r)]
    removals += [f"{path}: changed by a command before AtipSpec saw it; its earlier version is unknown"
                 for path in unknown]
    unseen = [r for r in removals if r not in set(risk.get("approved_review") or [])]
    if unseen and risk.get("approved_by"):
        # Same files, action and risk, but the work now drops behaviour the person did not see.
        add("test expectations", "BLOCKED", f"Expectations removed after the decision of {risk['approved_by']}: "
            + "; ".join(unseen[:10]), True, items=unseen)
    elif removals:
        # Existing behaviour stops being asserted, or cannot be compared: a person confirms it.
        label = "Existing expectations removed" if not unknown else "Test changes a person must review"
        settle("test expectations", removals, f"{label}: " + "; ".join(removals[:10]), "")
    elif review:
        add("test expectations", "UNKNOWN", "Review changed expectations: " + "; ".join(review[:10]))
    if "specs" in start or task.get("reviews"):  # work started by an earlier version keeps its rules
        from . import specs

        for name, status, detail, needed, items, *spec in specs.checks(
                db, ws, task, start, found or {}, risk, own, reports,
                new_tests=[case for path in tests_changed for case in current[path].get("cases", {}).keys()
                           - baseline.get(path, {}).get("cases", {}).keys()]):
            more = spec.pop() if spec and isinstance(spec[-1], dict) else {}  # who settled it, or that it was already so
            add(name, status, detail, needed, items, None, *spec)
            outcomes[-1].update(more)
        if all(map(specs.is_decision, {*(found or ()), *(task.get("specs") or ())})):
            files, names = additions(ws, start, own, after)
            lacks = ["specification", *["new test"] * (not tests_changed), *["review"] * (not reviewed(task))]
            if files or names and not tests_changed:
                add("feature", "SKIPPED", f"Without {', '.join(lacks)}. It adds " + ", ".join(
                    [*(path.split(":", 2)[2] for path in files), *names][:6]))
    elif any(re.search(r":\.atipspec/specs/", path) for path in own):
        add("specifications", "UNKNOWN", "This task is older than the agreement of specifications: nobody agreed what it changed in them")
    stale, undecidable = stale_reports(ws, reports, changed, db)
    if stale:
        add("report freshness", "FAILED", "Reports older than the latest change: " + ", ".join(stale), True)
    elif undecidable:
        add("report freshness", "UNKNOWN", "Identical to a report already used before the latest change, with no run "
            "time to tell a rerun from a reused file: rerun the tests with a runner that writes a timestamp: "
            + ", ".join(undecidable), True)
    elif reports:
        add("report freshness", "PASSED", f"{len(reports)} reports newer than the changes")
    opened = risk.get("review") or []  # changes of who may do what, each named exactly
    unseen = [r for r in opened if r not in set(risk.get("approved_review") or [])]
    approved = risk.get("approved_content") or {}
    unseen += [f"{path} {'changed after it' if path in approved else 'was not in what they saw'}"
               for path, content in (risk.get("content") or {}).items()
               if approved.get(path) != content and not any(r.startswith(path.split(":", 2)[2] + ":") for r in unseen)]
    if risk["level"] == "FORBIDDEN":
        # Never reviewable: no decision turns a forbidden change into an integrable one.
        add("risk", "FAILED", "FORBIDDEN change: it stays blocked and cannot be approved", True)
    elif (given := risk.get("authorized_before")) and not unseen:
        # They decided on it before it was written, which is what the rule asks for. How it ended is checked, and not asked again:
        # whatever else they accept at its end, the record never says that they accepted this risk then.
        from .approvals import UNSIGNED

        add("risk", "PASSED", f"{risk['level']} by a rule of this project. {'It was authorized' if set(given.values()) == {UNSIGNED} else 'A person authorized it'} before it was written: "
            + ", ".join(f"{ref.split(':', 2)[2]} ({who})" for ref, who in given.items()) + ". Nobody accepted how it ended: it was checked", True)
        outcomes[-1]["authorized"] = [ref.split(":", 2)[2] for ref in given]
    elif risk.get("approved_by") and not unseen:
        add("risk", "PASSED" if risk["level"] in ("LOW", "MODERATE") else "ACCEPTED",
            f"{risk['level']} change approved for integration by {risk['approved_by']}", True, items=opened)
    elif risk["level"] not in ("LOW", "MODERATE"):
        new = f". New since the decision of {risk['approved_by']}: {'; '.join(unseen[:10])}" if risk.get("approved_by") else ""
        add("risk", "BLOCKED", f"{risk['level']} change: a person must review and approve it before integration{new}",
            True, items=opened)
    elif risk.get("whole"):
        add("risk", "BLOCKED", "This workspace wants a person's decision on every task (approvals: all): "
            "a person must review and approve it", True)
    else:
        add("risk", "PASSED", risk["level"])
    from .policy import forbids_untested, needs_tests
    from .reach import told
    from .tracking import unsure

    required = bool(needs_tests(risk, changed, after) or needs_tests({"level": "MODERATE", "factors": ()}, unsure(task, changed), after) or task["criteria"] or weakened or removals
                    or let_go_whole and any(_has_tests(path.split(":", 2)[2], current[path]) for path in tests_changed))  # they let tests go: those that this work leaves are run
    forbidden = forbids_untested(ws, risk) or bool(task["criteria"]) and "the criteria of this task"
    given, failing = not_given(ws, task, changed) if required and not reports else ((), ())
    if not reports and required and (agreed := risk.get("untested")) and not (forbidden or given or failing):
        add("behavioral tests", "ACCEPTED", f"No test was run, and nothing proves that it works: {agreed['by']} accepted it. "
            f"Why: {agreed['reason']}", True)
    elif not reports and required:
        add("behavioral tests", "BLOCKED", f"Additional checks required. Supply a JUnit report. Run the tests so that they write {REPORT} "
            f"(python3 -m pytest --junitxml {REPORT}) and add --report {REPORT}"
            + (f". It does not end without them, whoever accepts it: {forbidden}" if forbidden else "")
            + (f". Seen failing after the last change: {', '.join(failing[:5])}" if failing else "")
            + (f". They already ran after the last change: give {', '.join(given[:3])}" if given else ""),
            True, untested=not (forbidden or given or failing))
        if why := told(risk.get("reached") or {}):
            outcomes[-1]["alters"] = why
    elif not reports:
        add("behavioral tests", "SKIPPED", "No JUnit results supplied")
    for failed in task.get("failed_reports") or []:
        if not _replaced(failed, ws, reports):
            add(
                "behavioral tests",
                "FAILED",
                f"Tests failed in {failed['path']} and no passing report has replaced it: "
                f"{', '.join(failed['cases'][:5])}. Fix them and supply that report again. An approval does not settle it",
                True,
                report=failed["path"],
            )
    return outcomes, failures
