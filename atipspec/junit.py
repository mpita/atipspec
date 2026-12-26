"""JUnit XML reports: the interchange format every test framework can emit,
read here to bind acceptance criteria to the tests that actually ran.

Only `testcase` elements are used: an id built from classname and name, and a
status derived from the child elements (failure, error, skipped)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import xml.etree.ElementTree as ElementTree

from .errors import AtipSpecError

MAX_REPORT_BYTES = 16_000_000
# What runners write in the attributes ``status`` or ``result`` of a test, when they do not say it with an element.
SAID_FAILED = {"failed", "failure", "fail", "error", "errored", "broken", "timeout", "timedout", "crashed"}
SAID_NOT_RUN = {"skipped", "skip", "notrun", "notexecuted", "disabled", "suppressed", "ignored", "pending", "inactive", "todo"}
SUITES = ("testsuite", "testsuites")


def _tag(element) -> str:
    return element.tag.rpartition("}")[2] if isinstance(element.tag, str) else ""


def _status(case) -> str:
    tags = {_tag(child) for child in case}
    said = {re.sub(r"[\s_-]", "", case.get(name) or "").lower() for name in ("status", "result")}
    if tags & {"failure", "error"} or said & SAID_FAILED:
        return "failed"
    return "skipped" if "skipped" in tags or said & SAID_NOT_RUN else "passed"


def read_report(path: Path) -> list[dict]:
    """Test cases of one JUnit XML file: [{id, name, classname, status}]."""
    if not path.is_file():
        raise AtipSpecError(f"test report not found: {path}")
    if path.stat().st_size > MAX_REPORT_BYTES:
        raise AtipSpecError(f"test report larger than {MAX_REPORT_BYTES} bytes: {path}")
    try:
        root = ElementTree.parse(path).getroot()
    except ElementTree.ParseError as exc:
        raise AtipSpecError(f"test report is not valid XML: {path}: {exc}") from exc
    cases = []
    for case in (element for element in root.iter() if _tag(element) == "testcase"):
        name = (case.get("name") or "").strip()
        classname = (case.get("classname") or "").strip()
        if not name:
            continue
        cases.append({"id": f"{classname}.{name}" if classname else name, "name": name,
                      "classname": classname, "status": _status(case), **({"file": case.get("file")} if case.get("file") else {})})
    return cases


def report_time(path: Path) -> int | None:
    """The run time a JUnit report states about itself (testsuite `timestamp`), in nanoseconds, or
    None. One without a zone is local time or UTC, as each runner likes: the latest that the file allows."""
    try:
        for _, element in ElementTree.iterparse(path, events=("start",)):
            if _tag(element) in SUITES and element.get("timestamp"):
                moment = datetime.fromisoformat(element.get("timestamp").strip())
                times = [moment] if moment.tzinfo else [moment.astimezone(), moment.replace(tzinfo=timezone.utc)]
                times = sorted(int(t.timestamp() * 1e9) for t in times)
                return times[-1] if times[-1] <= path.stat().st_mtime_ns else times[0]
            if _tag(element) == "testcase":
                return None
    except (ElementTree.ParseError, ValueError, OSError):
        return None
    return None


def declared(path: Path) -> dict:
    """How many tests a report says that it has and that failed, by the counts of its suites: a run that was cut short says
    more than what it wrote, and so does one that failed outside of any test. A count that is not a number says nothing."""
    def count(element, *names):
        return sum(int(n) for name in names if (n := (element.get(name) or "").strip()).isdigit())

    try:
        root = ElementTree.parse(path).getroot()
    except (ElementTree.ParseError, OSError):
        return {"tests": 0, "failed": 0}
    found, own = {}, _tag(root) == "testsuites" and root.get("name") == "pytest tests"
    for suite in reversed(list(root.iter())):  # what is inside comes first
        if _tag(suite) not in SUITES:
            continue
        inner = [found[each] for each in suite if _tag(each) in SUITES]
        tests, failed = count(suite, "tests"), count(suite, "failures", "errors")
        if own or suite.get("name") == "pytest":
            # It counts each subtest and writes only the test: those numbers are never of the tests that it has. It writes
            # nothing until the end, so a run that was cut short has no report.
            tests, failed = 0, 0 if any(_tag(case) == "testcase" and _status(case) == "failed" for case in suite) else failed
        failed += sum(_tag(each) in ("failure", "error") for each in suite)
        found[suite] = max(tests, sum(n for n, _ in inner)), max(failed, sum(n for _, n in inner))
    tests, failed = found.get(root, (0, 0))
    return {"tests": tests, "failed": failed}


def matches(proof: str, case: dict) -> bool:
    """Whether a Proof entry names this test case: the full id, the bare name,
    a dotted suffix, `Class::name`, or `path/to/file.py::name`."""
    proof = proof.strip()
    name, classname, ident = case["name"], case["classname"], case["id"]
    if proof in (name, ident, f"{classname}::{name}"):
        return True
    if ident.endswith("." + proof):
        return True
    if "::" in proof and classname:
        module, _, rest = proof.partition("::")
        module = module.removesuffix(".py").replace("/", ".").replace("\\", ".")
        candidate = f"{module}.{rest.replace('::', '.')}"
        return candidate == ident or ident.endswith("." + candidate)
    return False


def bare(name: str) -> str:
    """The name of a test without what runners add to it: its parameters, or the data it ran with."""
    inner = re.sub(r"\[\d+\]$", "", name)
    data = re.search(r"\bwith data set ", name)
    starts = [data.start() if data else -1, name.find("[") if name.endswith("]") else -1,
              *(inner.find(first) if inner.endswith(last) else -1 for first, last in ("()", "{}"))]
    cut = min((start for start in starts if start >= 0), default=None)
    return name if cut is None else name[:cut].rstrip()


def _same_file(path: str, dotted: list[str]) -> bool:
    """Whether a dotted name is of this file. Runners start in different folders, so either can be the longer one."""
    own = [*Path(path).parent.parts, Path(path).stem]
    size = min(len(own), len(dotted))
    return own[-size:] == dotted[-size:]


def _elsewhere(path: str, case: dict) -> bool:
    """Whether the report says that this case, not of Python, is from another file, package or class."""
    place, own = (case.get("file") or case["classname"]).replace("\\", "/").removeprefix("./"), Path(path)
    if "/" in place and place.endswith(own.suffix):
        return not (f"/{place}".endswith(f"/{path}") or f"/{path}".endswith(f"/{place}"))
    if own.suffix == ".go":
        return own.parent.name not in ("", place.rpartition("/")[2])
    return own.suffix in (".java", ".kt", ".cs", ".php") and "." in place and own.stem not in re.split(r"[.$/]", place)


def covers(test: str, case: dict) -> bool:
    """Whether the case is this test of a specification. Runners name the module from different folders and
    add the parameters to the name; the file has to be the same one, when the report says it."""
    name = bare(case["name"])
    path, _, rest = test.partition("::")
    if not rest or "." not in path:
        return matches(test, {**case, "id": case["id"][: len(case["id"]) - len(case["name"])] + name, "name": name})
    *groups, last = rest.split("::")
    if not path.endswith(".py"):
        return not _elsewhere(path, case) and any(
            _ends(said, last) for said in (name, case["name"]))
    parts = case["classname"].replace("/", ".").removesuffix(".py").split(".")
    return last in (name, case["name"]) and set(groups) <= set(parts) and any(
        part == Path(path).stem and _same_file(path, parts[:n]) for n, part in enumerate(parts, 1))


NAMED = r"\b(?:def|void|fun|func|fn|function|Task|ValueTask)\s+(?:\([^)\n]*\)\s*)?`?{}`?\s*(?:<[^>\n]*>\s*)?\("
TITLED = re.compile(r"\b(?:it|test|specify|scenario|example)\b[^'\"`;{}]{0,200}?(['\"`])((?:\\.|(?!\1).)*)\1")


def own(test: str, text: str, cases: list[dict]) -> tuple[list[dict], bool]:
    """Of the results that have the name of this test, all of its file, those that are of it by what the file (``text``) says,
    and whether that is sure: another class or group of the same file can have one with that name."""
    path, _, rest = test.partition("::")
    *groups, last = rest.split("::")
    kind, stem = Path(path).suffix, Path(path).stem
    titles = [re.sub(r"\\(.)", r"\1", title) for _, title in TITLED.findall(text)]
    longer = tuple(title for title in titles if len(title) > len(last) and last in title)
    mine = [case for case in cases if case["name"] == last or not any(_ends(case["name"], title) for title in longer)]
    if kind == ".py":
        right = [case for case in mine if case["classname"].replace("/", ".").removesuffix(kind).split(".")[-len(groups) - 1:] == [stem, *groups]]
    else:
        whole = re.compile(r"(?<!\w)" + r"\W+".join(map(re.escape, [*(groups or [stem]), last])) + "$")
        right = [case for case in mine if any(whole.search(f"{case['classname'].removesuffix(kind)} {name}") for name in (case["name"], bare(case["name"])))]
    if right:
        return right, True
    there = titles.count(last) + len(re.findall(NAMED.format(re.escape(bare(last))), text))
    return mine, there < 2 or len({(case["classname"], bare(case["name"])) for case in mine}) >= there


def _ends(said: str, title: str) -> bool:
    return said == title or said.endswith((" " + title, "." + title, "::" + title))


def unloadable(path: str, case: dict) -> bool:
    """Whether this failed case says that this file could not even be loaded."""
    named = re.sub(r"^unittest\.loader\.\w+\.", "", case["id"])
    return (not case["classname"] or named != case["id"]) and _same_file(
        path, named.replace("/", ".").removesuffix(".py").split("."))


def recorded_cases(data: dict) -> list[dict]:
    """The test cases an evidence record carries, in the shape `matches` expects."""
    cases = []
    for case in data.get("tests") or []:
        if not isinstance(case, dict):
            continue
        ident = str(case.get("id", ""))
        name = str(case.get("name") or ident.rsplit(".", 1)[-1])
        classname = str(case.get("classname") if case.get("classname") is not None
                        else (ident[: -len(name) - 1] if ident.endswith("." + name) else ""))
        cases.append({"id": ident, "name": name, "classname": classname, "status": case.get("status")})
    return cases


def find_all(proof: str, cases: list[dict]) -> list[dict]:
    """Every test case a Proof entry names: a parametrized test, or a name
    shared by several classes, is several cases."""
    return [case for case in cases if matches(proof, case)]


def find(proof: str, cases: list[dict]) -> dict | None:
    """The case a Proof entry names: the first that did not pass, when one
    did not, so a Proof counts as passed only when all of its cases passed."""
    found = find_all(proof, cases)
    return next((case for case in found if case["status"] != "passed"), found[0] if found else None)
