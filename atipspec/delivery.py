"""Parse the artifacts of a delivery: spec.md, plan.md, review.md, deferred.md,
the evidence files written by `atipspec verify`, and initiative roadmaps.

The grammar is deliberately small and line based so that a model or a person
can write the files by hand and the CLI can still read them without ambiguity.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
from pathlib import Path, PureWindowsPath
import re

from . import frontmatter
from .gitrepo import conflict
from .locale import NO_COMMANDS, empty_pattern, section_pattern

ID_SUFFIX = r"(?:[A-Z0-9]+-)*[0-9]{3,}"
REQ_PATTERN = rf"REQ-{ID_SUFFIX}"
AC_PATTERN = rf"AC-{ID_SUFFIX}"
REQ_HEADING = re.compile(rf"^#{{2,4}}\s+({REQ_PATTERN})(?:\s*\[(remove)\])?\s*:\s*(\S.*?)\s*$", re.I)
AC_LINE = re.compile(rf"^\s*[-*]\s+({AC_PATTERN})(?:\s*\[\s*(test|manual)\s*\])?\s*:\s*(\S.*?)\s*$", re.I)
AC_HEADING = re.compile(rf"^#{{3,6}}\s+({AC_PATTERN})(?:\s*\[\s*(test|manual|invariant)\s*\])?\s*:\s*(\S.*?)\s*$", re.I)
AC_LIKE = re.compile(rf"^\s*[-*]\s+{AC_PATTERN}\b", re.I)
AC_PLACEHOLDER = re.compile(rf"^\s*[-*]\s+{AC_PATTERN}\s*:\s*$", re.I)
# What answers for a criterion, nested under it: `  - Test: path::name` and `  - Code: path`. It is no part of
# the statement, so it can follow the code.
LINK = re.compile(r"^\s+[-*]\s+(?:\*\*)?(?:(tests?|pruebas?|testes?)|code|código)(?:\*\*)?\s*:\s*(\S.*?)\s*$", re.I)
TASK_HEADING = re.compile(r"^#{2,4}\s+(T\d+)\s*:\s*(\S.*?)\s*$")
FIELD = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(Covers|Verify|Tests|Manual|Report|Proof)(?:\*\*)?\s*:\s*(.*?)\s*$", re.I)
PROOF_ITEM = re.compile(rf"^\s*[-*]\s+({AC_PATTERN})\s*:\s*(\S.*?)\s*$", re.I)
LIST_ITEM = re.compile(r"^\s*[-*]\s+(\S.*?)\s*$")
HEADING2 = re.compile(r"^##\s+(.+?)\s*$")
HEADING = re.compile(r"^#{1,6}\s")
# After the verdict, separators up to the pointer; a dot that starts a path,
# as in `PASS. .atipspec/...`, is the pointer's.
VERDICT = re.compile(rf"^\s*[-*]\s+({AC_PATTERN})\s*:\s*(PASS|FAIL)\b(?:[\s:—–-]|\.(?![\w/]))*(.*?)\s*$", re.I)
FINDING = re.compile(r"^\s*[-*]\s+(F\d+)\s*\[(blocker|major|minor)\]\s*:\s*(\S.*?)\s*$", re.I)
DEFERRED = re.compile(rf"^\s*[-*]\s+(F\d+|{AC_PATTERN}|{REQ_PATTERN})\s*:\s*(\S.*?)\s*$", re.I)
REQ_ID = re.compile(rf"\b{REQ_PATTERN}\b", re.I)
AC_ID = re.compile(rf"\b{AC_PATTERN}\b", re.I)
OPEN_QUESTIONS = section_pattern("open_questions")
ASSUMPTIONS = section_pattern("assumptions")
REQUIREMENTS = section_pattern("requirements")
# The sections a guided delivery's spec.md decides: an empty one is undecided.
# A feature states its intent and what it leaves out; a fix, the defect.
FEATURE_SECTIONS = ("intent", "out_of_scope", "quality")
DECIDED_SECTIONS = {meaning: section_pattern(meaning) for meaning in (*FEATURE_SECTIONS, "defect", "fits", "risks")}
EMPTY_ITEM = empty_pattern()
# What an author writes before deciding: `TBD`, `TODO`, `...`.
PLACEHOLDER = re.compile(r"^(?:tbd|tba|todo|por definir|a definir)?[\W_]*$", re.I)
COMMENT = re.compile(r"<!--.*?-->", re.S)


@dataclass
class Criterion:
    id: str
    text: str
    requirement: str
    line: int
    method: str = "test"     # test, or manual: a person observes it
    title: str | None = None
    steps: list[tuple[str, str]] = field(default_factory=list)
    form: str = "statement"
    tests: list[str] = field(default_factory=list)
    code: list[str] = field(default_factory=list)


@dataclass
class Requirement:
    id: str
    title: str
    remove: bool
    line: int
    body: list[str] = field(default_factory=list)
    criteria: list[Criterion] = field(default_factory=list)
    section: str = ""        # the ## heading it is written under


@dataclass
class Spec:
    meta: dict
    title: str | None
    requirements: list[Requirement]
    open_questions: list[str]
    problems: list[str]
    assumptions: list[str] = field(default_factory=list)
    # Lines of each decided section outside any requirement, by meaning; a
    # missing key means the section is missing.
    sections: dict[str, list[str]] = field(default_factory=dict)
    # What is no criterion, no link of one and no decided section, comments and code included: (where, line).
    rest: list[tuple[str, str]] = field(default_factory=list)

    @property
    def criteria(self) -> list[Criterion]:
        return [criterion for requirement in self.requirements for criterion in requirement.criteria]

    @property
    def quality_requirements(self) -> set[str]:
        """Requirements that state a quality attribute: those the Quality
        attributes section names, and those written under that heading."""
        named = {ident.upper() for line in self.sections.get("quality", []) for ident in REQ_ID.findall(line)}
        return named | {req.id for req in self.requirements if DECIDED_SECTIONS["quality"].match(req.section)}

    @property
    def status(self):
        return self.meta.get("status")

    def _list(self, key: str) -> list[str]:
        value = self.meta.get(key)
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return [str(value)] if value else []

    @property
    def capability(self) -> str | None:
        value = self.meta.get("capability")
        return str(value) if value else None

    @property
    def kind(self) -> str:
        """feature, or fix: a defect repair with a regression criterion and one task."""
        return "fix" if self.meta.get("kind") == "fix" else "feature"

    @property
    def impact(self) -> list[str]:
        """Living specs and contract sections this delivery reads or affects."""
        names = ([self.capability] if self.capability else []) + self._list("impact")
        return list(dict.fromkeys(names))


@dataclass
class Task:
    id: str
    title: str
    line: int
    covers: list[str] = field(default_factory=list)
    verify: list[str] = field(default_factory=list)
    verify_none: bool = False
    tests: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    report: str | None = None                        # JUnit XML the Verify commands write
    proof: dict[str, str] = field(default_factory=dict)   # AC id -> test id in that report


@dataclass
class Plan:
    meta: dict
    tasks: list[Task]
    problems: list[str]
    final: Task | None = None

    @property
    def scope(self) -> list[str]:
        """Globs of the files the tasks may touch; empty means undeclared."""
        value = self.meta.get("scope")
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return [str(value)] if value else []


@dataclass
class Finding:
    id: str
    severity: str
    text: str


@dataclass
class Review:
    meta: dict
    verdicts: dict[str, tuple[str, str]]
    findings: list[Finding]
    problems: list[str]

    @property
    def tree(self):
        return self.meta.get("tree")

    @property
    def reviewer(self) -> str | None:
        value = self.meta.get("reviewer")
        return str(value).strip() or None if value is not None else None

    @property
    def session(self) -> str:
        """`isolated`: the reviewer never saw the author's conversation. A
        review that does not say counts as `shared`."""
        value = self.meta.get("session")
        return "shared" if value is None else str(value).strip().lower()


@dataclass
class Evidence:
    path: Path
    task: str
    tree: str | None
    result: str
    finished: str
    commands: list[dict]
    data: dict = field(default_factory=dict)


# The patterns of a line take time with the square of its length.
LONGEST_LINE = 5000


def _lines(text: str) -> tuple[dict, list[str], list[str]]:
    """Split frontmatter, blank out HTML comments and fenced code, keep line numbers. Returns what it blanked too."""
    if any(len(line) > LONGEST_LINE for line in text.splitlines()):
        raise ValueError(f"a line has more than {LONGEST_LINE} characters")
    meta, body = frontmatter.split(text)
    end = body.rfind("-->") + 3  # a comment that nothing closes is text
    hidden = COMMENT.findall(body[:end])
    body = COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), body[:end]) + body[end:]
    lines = []
    in_code = False
    for line in body.splitlines():
        fence = line.strip().startswith("```")
        in_code ^= fence
        if fence or in_code:
            hidden.append(line)
        lines.append("" if fence or in_code else line)
    return meta, lines, hidden


STEP_WORDS = {
    "GIVEN": "GIVEN", "DADO": "GIVEN", "DADA": "GIVEN", "DADOS": "GIVEN", "DADAS": "GIVEN",
    "WHEN": "WHEN", "CUANDO": "WHEN", "QUANDO": "WHEN",
    "THEN": "THEN", "ENTONCES": "THEN", "ENTÃO": "THEN", "ENTAO": "THEN",
    "AND": "AND", "Y": "AND", "E": "AND", "BUT": "BUT", "PERO": "BUT", "MAS": "BUT",
    "INVARIANT": "INVARIANT", "INVARIANTE": "INVARIANT",
}
STEP = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(" + "|".join(STEP_WORDS) + r")(?:\*\*)?(?:\s*:\s*|\s+|$)(.*?)\s*$", re.I)


def _validate_scenario(spec: Spec, criterion: Criterion, source: str) -> None:
    words = [word for word, _ in criterion.steps]
    prefix = f"{source} line {criterion.line}: {criterion.id}"
    if criterion.form == "invariant":
        if not words or any(word not in ("INVARIANT", "THEN", "AND", "BUT") for word in words):
            spec.problems.append(f"{prefix} needs an INVARIANT or THEN assertion")
    elif "WHEN" not in words or "THEN" not in words:
        spec.problems.append(f"{prefix} scenario needs WHEN and THEN with observable outcomes")
    else:
        stage = -1
        for word in words:
            if word in ("AND", "BUT"):
                continue
            new_stage = {"GIVEN": 0, "WHEN": 1, "THEN": 2}.get(word, -1)
            if new_stage < stage or new_stage < 0:
                spec.problems.append(f"{prefix} steps must follow GIVEN, WHEN, THEN order")
                break
            stage = new_stage
    if words and words[0] in ("AND", "BUT"):
        spec.problems.append(f"{prefix} cannot start with AND or BUT")
    if any(not value for _, value in criterion.steps):
        spec.problems.append(f"{prefix} has an empty scenario step")
    criterion.text = "; ".join(f"{word.capitalize()} {value}" for word, value in criterion.steps)


def parse_spec(text: str, source: str = "spec.md") -> Spec:
    """A delivery's spec.md, a living spec or an authored document; `source`
    names the file in the problems found."""
    try:
        meta, lines, hidden = _lines(text)
    except ValueError as exc:
        return Spec({}, None, [], [], [f"{source} cannot be read: {exc}"], rest=[("", text)])
    spec = Spec(meta, None, [], [], [], rest=[("", text) for text in hidden])
    section = ""
    decided: str | None = None
    current: Requirement | None = None
    scenario: Criterion | None = None
    statement: Criterion | None = None
    requirement_depth = 0

    def kept(line):
        spec.rest.append((current.criteria[-1].id if current and current.criteria else "", line))

    for number, line in enumerate(lines, 1):
        link = LINK.match(line) if statement or scenario or current and current.criteria else None
        if link:
            linked = current.criteria[-1]
            (linked.tests if link.group(1) else linked.code).extend(
                name.strip("` ") for name in re.findall(r"`[^`]+`|[^,`]+", link.group(2)) if name.strip("` "))
            current.body.append(line)
            statement = None
            continue
        if statement is not None:
            # An indented line continues the criterion statement before it.
            if line[:1].isspace() and line.strip() and not LIST_ITEM.match(line):
                statement.text += " " + line.strip()
                current.body.append(line)
                continue
            statement = None
        if spec.title is None and line.startswith("# "):
            spec.title = line[2:].strip() or None
            continue
        requirement = REQ_HEADING.match(line)
        if requirement:
            scenario = None
            requirement_depth = len(line) - len(line.lstrip("#"))
            current = Requirement(requirement.group(1).upper(), requirement.group(3),
                                  bool(requirement.group(2)), number, section=section)
            spec.requirements.append(current)
            kept(line)
            continue
        criterion_heading = AC_HEADING.match(line)
        if criterion_heading:
            depth = len(line) - len(line.lstrip("#"))
            if current is None or depth <= requirement_depth:
                spec.problems.append(f"{source} line {number}: {criterion_heading.group(1)} must be nested under a requirement")
                kept(line)
                scenario = None
                continue
            ident, method, title = criterion_heading.groups()
            scenario = Criterion(ident.upper(), "", current.id, number,
                                 "manual" if method and method.lower() == "manual" else "test",
                                 title=title, form="invariant" if method and method.lower() == "invariant" else "scenario")
            current.criteria.append(scenario)
            current.body.append(line)
            continue
        heading = HEADING2.match(line)
        if heading:
            section = heading.group(1)
            decided = next((meaning for meaning, pattern in DECIDED_SECTIONS.items() if pattern.match(section)), None)
            current = None
            scenario = None
            if decided:
                spec.sections.setdefault(decided, [])
            elif not REQUIREMENTS.match(section):
                kept(line)
            continue
        if HEADING.match(line):
            current = None
            scenario = None
            kept(line)
            continue
        if scenario is not None:
            current.body.append(line)
            step = STEP.match(line)
            if step:
                scenario.steps.append((STEP_WORDS[step.group(1).upper()], step.group(2)))
            elif line.strip():
                # Indented continuation belongs to the previous step. Unmarked
                # prose must not silently replace an observable assertion.
                if line[:1].isspace() and scenario.steps:
                    word, value = scenario.steps[-1]
                    scenario.steps[-1] = (word, value + " " + line.strip())
                else:
                    spec.problems.append(f"{source} line {number}: expected a scenario step (GIVEN/WHEN/THEN)")
                    kept(line)
            continue
        criterion = AC_LINE.match(line)
        if criterion:
            if current is None:
                spec.problems.append(f"{source} line {number}: {criterion.group(1).upper()} is outside a requirement")
                kept(line)
            else:
                statement = Criterion(criterion.group(1).upper(), criterion.group(3), current.id, number,
                                      (criterion.group(2) or "test").lower())
                current.criteria.append(statement)
                current.body.append(line)
            continue
        if AC_LIKE.match(line) and not AC_PLACEHOLDER.match(line):
            spec.problems.append(f"{source} line {number}: malformed criterion line; use `- AC-001: text` or `- AC-001 [manual]: text`")
            kept(line)
            if current is not None:
                current.body.append(line)
            continue
        if OPEN_QUESTIONS.match(section) or ASSUMPTIONS.match(section):
            item = LIST_ITEM.match(line)
            if item and not EMPTY_ITEM.match(item.group(1)):
                (spec.open_questions if OPEN_QUESTIONS.match(section) else spec.assumptions).append(item.group(1))
        if current is not None:
            current.body.append(line)
        if current is None and decided:
            if line.strip() not in ("", "-", "*"):
                spec.sections[decided].append(line.strip())
        elif line.strip():
            kept(line)
    if spec.title is None and isinstance(meta.get("title"), str):
        spec.title = meta["title"]
    for criterion in spec.criteria:
        if criterion.form != "statement":
            _validate_scenario(spec, criterion, source)
    return spec


# What a person reads of a living specification before its criteria, and the states that no longer ask for anything.
PAGE = {"intent": "goal", "out_of_scope": "out of scope", "fits": "where it fits", "risks": "risks"}
RETIRED = ("superseded", "retired", "rejected")


def capability(text: str) -> str | None:
    """The one that a living specification says that it is of, as living() has it, for who looks for it in many: its first lines say it."""
    try:
        if not text.startswith("---") or any(len(line) > LONGEST_LINE for line in text.splitlines()):
            return None
        meta, _ = frontmatter.split(text)
    except ValueError:
        return None
    return None if meta.get("status") in RETIRED else Spec(meta, None, [], [], []).capability


def living(text: str, name: str) -> dict:
    """What a living specification says: its criteria with their links, its page and everything else (`rest`), as it is
    written."""
    spec = parse_spec(text, name)
    retired = spec.meta.get("status") in RETIRED
    found = [] if retired else [(f"{r.id}: {r.title}", c) for r in spec.requirements for c in r.criteria]
    ids = [c.id for _, c in found] + ([] if retired else [r.id for r in spec.requirements])
    marks = conflict(text)
    read, criteria = {c.id for c in spec.criteria}, {}
    for under, c in found:  # with a number that is written twice there are two criteria, and none hides the other
        key = next(key for key in (c.id, *(f"{c.id} ({n})" for n in range(2, len(found) + 2))) if key not in criteria)
        criteria[key] = {"text": f"{c.title}: {c.text}" if c.title else c.text, "method": c.method, "under": under, "tests": c.tests, "code": c.code}
    page = {name: [line for item in spec.sections.get(name, []) if not PLACEHOLDER.match(
        line := (LIST_ITEM.match(item) or [item, item])[1])] for name in PAGE}
    rest = [*spec.rest, *(("", line) for name in ("quality", "defect") for line in spec.sections.get(name, [])),
            *(("", f"Out of scope: {line}") for line in page["out_of_scope"])]
    return {
        "unread": [key for key in re.findall(r"^[ \t]*(?:[-*]|#{3,6})[ \t]+\**(AC-[\w-]+)", text, re.M | re.I)
                   if key.upper() not in read],
        "criteria": criteria,
        "problems": [*spec.problems, *["it is not UTF-8 text"] * ("\ufffd" in text),
                     *[f"unresolved Git conflict, line {marks}"] * bool(marks),
                     *(f"{key} is written twice" for key in sorted(set(ids)) if ids.count(key) > 1),
                     *(f"{r.id} is marked [remove]: take it out instead" for r in spec.requirements if r.remove)],
        "page": {name: " ".join(lines) for name, lines in page.items()},
        "rest": [] if retired else [(f"under {where}: " if where else "") + " ".join(line.split()) for where, line in rest],
        "capability": None if retired else spec.capability,
        "retired": retired,
    }


def _clean_command(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == "`" and value[-1] == "`":
        value = value[1:-1].strip()
    return value


def leaves_project(path: str) -> bool:
    """Whether a path a plan names is absolute or climbs out with `..` on any
    platform. Windows reads `/` and `\\` as separators and `C:` as a drive, so a
    plan with `/etc/hosts`, `C:\\x` or `..\\x` is refused on Linux, macOS and
    Windows alike."""
    windows = PureWindowsPath(path)
    return bool(windows.anchor) or ".." in windows.parts


def parse_plan(text: str) -> Plan:
    try:
        meta, lines, _ = _lines(text)
    except ValueError as exc:
        return Plan({}, [], [f"plan.md frontmatter: {exc}"])
    plan = Plan(meta, [], [])
    current: Task | None = None
    listing: str | None = None      # "verify" or "proof" while reading that field's list items
    for number, line in enumerate(lines, 1):
        if re.match(r"^##\s+(?:Final verification|Verificación final|Verificação final)\s*$", line, re.I):
            if plan.final is not None:
                plan.problems.append(f"plan.md line {number}: duplicate final verification section")
            current = Task("FINAL", "Final verification", number)
            plan.final = current
            listing = None
            continue
        task = TASK_HEADING.match(line)
        if task:
            current = Task(task.group(1), task.group(2), number)
            plan.tasks.append(current)
            listing = None
            continue
        if HEADING.match(line):
            current = None
            listing = None
            continue
        if current is None:
            continue
        fld = FIELD.match(line)
        if fld:
            name, value = fld.group(1).lower(), fld.group(2)
            listing = None
            if name == "covers":
                current.covers = [ident.upper() for ident in REQ_ID.findall(value)]
                if value and not current.covers:
                    plan.problems.append(f"plan.md line {number}: Covers must list REQ ids")
            elif name in ("tests", "manual"):
                setattr(current, name, AC_ID.findall(value.upper()))
            elif name == "report":
                current.report = _clean_command(value) or None
                if not current.report:
                    plan.problems.append(f"plan.md line {number}: Report needs the path of a JUnit XML file")
                elif leaves_project(current.report):
                    plan.problems.append(f"plan.md line {number}: Report must be a relative path inside the project")
                    current.report = None
            elif name == "proof":
                listing = "proof"
                item = PROOF_ITEM.match("- " + value) if value else None
                if item:
                    current.proof[item.group(1).upper()] = _clean_command(item.group(2))
                elif value:
                    plan.problems.append(f"plan.md line {number}: Proof entries look like `- AC-001: test id`")
            else:
                listing = "verify"
                if value.lower() in NO_COMMANDS:
                    current.verify_none = True
                    listing = None
                elif value:
                    current.verify.append(_clean_command(value))
            continue
        if listing == "verify":
            item = LIST_ITEM.match(line)
            if not line.strip():
                listing = None
            elif item:
                command = _clean_command(item.group(1))
                if command.lower() in NO_COMMANDS:
                    current.verify_none = True
                elif command:
                    current.verify.append(command)
            else:
                listing = None
        elif listing == "proof":
            item = PROOF_ITEM.match(line)
            if not line.strip():
                listing = None
            elif item:
                current.proof[item.group(1).upper()] = _clean_command(item.group(2))
            elif LIST_ITEM.match(line):
                plan.problems.append(f"plan.md line {number}: Proof entries look like `- AC-001: test id`")
            else:
                listing = None
    if plan.final is not None and not plan.final.verify:
        plan.problems.append("Final verification needs executable Verify commands: list under `Verify:` the commands "
                             "that run the tests, or omit the section for manual-only changes")
    return plan


def verification_task(plan: Plan, task: Task) -> Task:
    """Final checks run once and can back multiple task/criterion mappings.

    Per-task Verify remains useful during development. It is never silently
    deduplicated: effects and intentional repetition cannot be inferred from
    command strings. A Final verification section explicitly selects sharing.
    """
    if plan.final is None:
        return task
    return replace(task, id="FINAL", verify=plan.final.verify, report=plan.final.report,
                   proof={ident: proof for ident, proof in plan.final.proof.items() if ident in task.tests})


def without_task_titles(text: str) -> str:
    """plan.md with every task heading reduced to its id: `### T1:`, and
    nothing else changed."""
    return "".join(re.sub(r"^(#{2,4}\s+T\d+\s*:)[^\r\n]*", r"\1", line) if TASK_HEADING.match(line) else line
                   for line in text.splitlines(keepends=True))


def plan_commitments(text: str) -> str:
    """Approved design/scope/final checks, excluding operational decomposition.

    Task edits still face coverage/scope validation and invalidate candidate
    evidence. In guided plans with final verification they do not require a
    new human decision just because the implementation gained a subtask.
    """
    meta, body = frontmatter.split(text)
    lines = []
    skipping = False
    for line in body.splitlines():
        if re.match(r"^##\s+(Tasks|Tareas|Tarefas)\s*$", line, re.I) or TASK_HEADING.match(line):
            skipping = True
            continue
        if HEADING2.match(line):
            skipping = False
        if not skipping:
            lines.append(line)
    return frontmatter.compose(meta, "\n".join(lines).strip() + "\n")


def parse_review(text: str) -> Review:
    try:
        meta, lines, _ = _lines(text)
    except ValueError as exc:
        return Review({}, {}, [], [f"review.md frontmatter: {exc}"])
    review = Review(meta, {}, [], [])
    for number, line in enumerate(lines, 1):
        verdict = VERDICT.match(line)
        if verdict:
            ident = verdict.group(1).upper()
            if ident in review.verdicts:
                review.problems.append(f"review.md line {number}: {ident} has two verdicts")
            review.verdicts[ident] = (verdict.group(2).upper(), verdict.group(3))
            continue
        finding = FINDING.match(line)
        if finding:
            ident = finding.group(1).upper()
            if any(item.id == ident for item in review.findings):
                review.problems.append(f"review.md line {number}: duplicate finding {ident}")
            review.findings.append(Finding(ident, finding.group(2).lower(), finding.group(3)))
        elif re.match(rf"^\s*[-*]\s+(?:{AC_PATTERN}|F\d+)\b", line, re.I):
            review.problems.append(f"review.md line {number}: malformed verdict or finding")
    return review


def parse_deferred(text: str) -> tuple[dict[str, str], list[str]]:
    try:
        _, lines, _ = _lines(text)
    except ValueError as exc:
        return {}, [f"deferred.md frontmatter: {exc}"]
    entries: dict[str, str] = {}
    problems: list[str] = []
    for number, line in enumerate(lines, 1):
        match = DEFERRED.match(line)
        if match:
            ident = match.group(1).upper()
            if ident in entries:
                problems.append(f"deferred.md line {number}: {ident} is listed twice")
            entries[ident] = match.group(2)
    return entries, problems


def load_evidence(directory: Path) -> tuple[dict[str, Evidence], list[str]]:
    """Latest evidence per task, by finish time, plus unreadable files."""
    latest: dict[str, Evidence] = {}
    problems: list[str] = []
    if not directory.is_dir():
        return latest, problems
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            evidence = Evidence(path, str(data["task"]), data.get("tree"), str(data["result"]),
                                str(data.get("finished", "")), list(data.get("commands", [])), data)
            if not re.fullmatch(r"T[1-9][0-9]*|FINAL", evidence.task):
                raise ValueError("invalid task id")
            if not all(isinstance(command, dict) for command in evidence.commands):
                raise ValueError("commands must be objects")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"evidence {path.name} is unreadable: {exc}")
            continue
        current = latest.get(evidence.task)
        if current is None or evidence.finished >= current.finished:
            latest[evidence.task] = evidence
    return latest, problems


ROADMAP_ITEM = re.compile(r"^\s*[-*]\s+([a-z0-9][a-z0-9-]*)\s*:\s*(\S.*?)\s*$")


@dataclass
class Roadmap:
    meta: dict
    title: str | None
    deliveries: list[tuple[str, str]]
    problems: list[str]


def parse_roadmap(text: str) -> Roadmap:
    """An initiative's roadmap: `- <delivery-slug>: title` lines under Deliveries."""
    try:
        meta, lines, _ = _lines(text)
    except ValueError as exc:
        return Roadmap({}, None, [], [f"roadmap.md frontmatter: {exc}"])
    roadmap = Roadmap(meta, None, [], [])
    section = ""
    for line in lines:
        if roadmap.title is None and line.startswith("# "):
            roadmap.title = line[2:].strip() or None
            continue
        heading = HEADING2.match(line)
        if heading:
            section = heading.group(1).lower()
            continue
        if section.startswith("deliver"):
            item = ROADMAP_ITEM.match(line)
            if item:
                roadmap.deliveries.append((item.group(1), item.group(2)))
    if roadmap.title is None and isinstance(meta.get("title"), str):
        roadmap.title = meta["title"]
    return roadmap
