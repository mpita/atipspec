"""The tests of the languages that AtipSpec does not analyse, compared by their lines.

Each line is a test, an assertion that is firm or weak, a skip or any other, with a mark of its content. Comments are
left out, and so are the names of the tests: to rename or move one is no change. What cannot be told is said to be
unlike, and never the same."""

import re
from collections import Counter

from .trust import digest

# In Rust the tests are in the file of the code.
PATH = re.compile(r"(?:^|[a-z0-9_])(?:Tests?|Spec|IT)\.(?:java|kts?|cs|php|swift|scala|groovy|fs|vb)$|"
                  r"(?:^|/)[\w.]*Tests?/|(?:^|/)spec/.*\.rb$|\.rs$")
MARKS = {  # what makes a test of a function
    ".go": r"^func (?:Test|Fuzz|Example)|\bt\.Run\(",
    ".php": r"\bfunction test|@test\b|#\[Test\b|^(?:it|test)\(",
    ".rb": r"^(?:it|specify|scenario|example|test)\b|^def test_",
    ".rs": r"#\[(?:\w+::)*(?:test|rstest|test_case|case)\b",
    ".cs": r"\[(?:\w+, *)*(?:Fact|Theory|Test|TestMethod|TestCase|DataTestMethod)\b",
    **dict.fromkeys((".java", ".kt", ".kts"), r"@(?:\w*Test|TestFactory)\b"),
}
COMMENTS = {".rb": r"#[^\n]*", ".php": r"//[^\n]*|#(?!\[)[^\n]*|/\*.*?(?:\*/|\Z)"}
# Whatever a file holds, to read it takes a time that grows as its size does: a hook has 30 seconds.
TEXT = r"\"\"\".*?\"\"\"|\"(?:\\.|[^\"\\\n])*+\"?|`[^`]*`|'(?:\\.|[^'\\\n]){0,500}+'"
NAMED = re.compile(r"\b(func|fun|fn|def|function|void|Task|class|struct|object|mod)(?:<[^>]{0,200}>)? +(?:\([^)]{0,200}\) *)?"
                   r"(`[^`]*`|[\w.]+)")
IMPORTS = re.compile(r"(?:import|using|use|package|namespace|(?:require|include)(?:_\w+)?)\b(?! *[(.])|<\?php|[\W_]+$")
WORDS = r"\b(?=\w*?(?:assert|expect|should|verify|require|must_))\w++"
ASSERTS = re.compile(rf"(?i){WORDS}!?[(.{{ ]|\b(?:t|b|tb|f)\.(?:Error|Fatal|Fail)\w*\(|\bpanic!|\bfail\(")
# With only this in it, an assertion says nothing.
CONSTANT = re.compile(rf"(?i){WORDS}|\b(?:true|false|null|nil|none|this|self|static|if|unless|not|to|be\w*|eq|t)\b|"
                      r"[.>:] *\w+|[\W\d_]")
FIRM = re.compile(r"(?i)equal|\beq|_eq|_ne\b|same|throw|raise|panic|exception|contain|include|match|shouldbe\b|"
                  r"\.be\(\w|\bis\(|[!=]=|error|(?<!not)(?<!not_)empty|count|size|\blen\(|(?:assert|is|be)_?n(?:ul|i)l")
SKIPS = re.compile(  # and what leaves the others out
    r"\.Skip(?:f|Now)?\(|\bSkip\.\w|@(?:Disabled|Enabled|Ignore)\w*|"
    r"^//go:build|^=begin|#\[Requires|#\[cfg\((?!test\))|\bassume\w*\(|\bSkip *=|\[(?:Ignore|Explicit)\b|\.Ignore\(|"
    r"markTest(?:Skipped|Incomplete)|->(?:skip|todo|only)\(|^(?:skip|pending|[xf](?:it|describe|context))\b|"
    r"#\[ignore|^#if\b|\bif *\(?(?:false|0)\b|\bfocus: true|, :focus\b")
# What comes after it may never run.
LEAVES = re.compile(r"(?:if\b.*[){] *)?(?:return(?: +Ok\(\(\)\)|\b(?:@\w+)?)|(?:continue|next|break)\b) *(?:$|[;}]|(?:if|unless)\b)|"
                    r"(?:\} *)?(?:catch|rescue)\b|.*\bos\.Exit\(")
UNKNOWN = "how its tests are written is not known"


def read(name, text):
    """The marks of the lines of the tests of a file, or None when nothing here says how they are written."""
    suffix = "." + name.rpartition(".")[2]
    if suffix not in MARKS:
        return None
    if suffix == ".rs":
        # The tests may be in another file, and an expect() of Rust is no assertion.
        inside = re.search(r"#\[(?:cfg\(test\)\](?!\s*(?:pub\s+)?(?:use\b|mod\s+\w+\s*;))|(?:\w+::)*(?:test|rstest)\b)", text)
        text = text[inside.start():].replace(".expect(", ".unwrap(") if inside else ""

    def said(match):
        if match["text"]:  # one of several lines is one word
            return match[0] if "\n" not in match[0] else f'"{digest(match[0].encode())}"'
        return "@test" if "@test" in match[0] else " "

    rows, found, last, more, open_ = [], [], "", False, 0
    comments = COMMENTS.get(suffix, r"//(?!go:build)[^\n]*|/\*.*?(?:\*/|\Z)")
    for line in re.sub(f"(?P<text>{TEXT})|{comments}", said, text, flags=re.DOTALL).splitlines():
        if not (line := " ".join(line.split())):
            continue
        # An assertion of several lines is one, however it is laid out.
        last = re.sub(TEXT, '""', line)
        more = more and not ASSERTS.search(last)
        if rows and (more or re.match(r"\??\.\w|->", line)):
            rows[-1].append(line if not more or line[0] in ")]" or rows[-1][-1][-1] in "([" else " " + line)  # it goes on
        else:
            rows.append([line])
        open_ = (open_ if more else 0) + last.count("(") - last.count(")")
        more = bool(rows) and open_ > 0 and not line.endswith("{") and (more or bool(ASSERTS.search(last)))
    rows, last = [re.sub(r",(?=\))", "", "".join(row)) for row in rows], ""
    for row in rows:
        if IMPORTS.match(row):
            continue
        whole = NAMED.sub(lambda m: f"{m[1]} {'test' if m[2].lower().startswith('test') else 'x'}", row)
        bare, test, asserts = re.sub(TEXT, '""', whole), re.search(MARKS[suffix], row), ""
        if ASSERTS.search(bare):
            if re.match(r"(?:\} *else *)?(?:if|unless)\b", last):  # what decides whether it fails
                whole, bare = f"{last} {whole}", f"{last} {bare}"
            asserts = CONSTANT.sub("", bare)
        kind = "k" if SKIPS.search(row) else "r" if LEAVES.match(row) else "l"
        if asserts or "should_panic" in row:
            found.append(("s" if FIRM.search(bare) else "w") + digest(whole.encode())[:12])
        elif test or re.match(r"(?:RSpec\.)?(?:describe|context)\b", row):
            whole = bare
        found += ["t"] * bool(test)
        found += [kind + digest(whole.encode())[:12]] * (kind != "l" or not asserts)
        last = re.sub(TEXT, '""', row)
    return found


def moved(sides):
    """The lines that appear and those that disappear in all these files, [(lines before, lines now)]."""
    known = [(Counter(before or ()), Counter(now or ())) for before, now in sides]
    none = Counter()
    return sum((now - before for before, now in known), none), sum((before - now for before, now in known), none)


def weakening(path, before, now, new=None, gone=None):
    """What a file verifies less than before, or that it cannot be told ("unlike: ")."""
    if before is None or now is None:
        return [f"unlike: {path} ({UNKNOWN})"]
    lost, more = Counter(before) - Counter(now), Counter(now) - Counter(before)
    for mine, others in ((lost, new), (more, gone)):
        there = mine & (others or Counter())
        mine -= there
        if others:
            others -= there  # each one went to one place

    def fewer(kind):
        return sum(lost[line] - more[line] for line in lost | more if line[0] == kind)

    firm, weak = fewer("s"), fewer("w")
    said = ["replaced by weaker assertions"] * (firm > 0 > weak)
    said += ["fewer assertions"] * (not said and (firm > 0 or firm + weak > 0))
    said += ["fewer tests"] * (fewer("t") > 0) + ["new skipped, focused or expected-failure tests"] * (fewer("k") < 0)
    # One that returns before may never get to what it asserts.
    others = [f"unlike: {path} (its other lines changed)"] * bool(lost or fewer("r"))
    return [f"{path}: {text}" for text in said] or others
