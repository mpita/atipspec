"""The commands of a shell line, and whether one of them runs code that comes from elsewhere.

``Reader`` splits a line the way a shell does: quotes protect, and what is inside a substitution or a document
belongs to the command that uses it. ``Trail`` keeps what the line downloads and unpacks. Nothing is run and data
is not followed step by step, so a doubt counts as a yes: the answer is only that a person decides. A script
that downloads and runs something by itself is not seen here.
"""

from __future__ import annotations

import codecs
import posixpath
import re
import sys
from contextlib import suppress
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from itertools import pairwise

DOWNLOADERS = {"curl", "wget", "http", "https", "xh", "xhs", "fetch", "aria2c", "axel", "lynx", "iwr", "irm",
               "invoke-webrequest", "invoke-restmethod", "lwp-request"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "ash", "csh", "tcsh", "pwsh", "powershell"}
INTERPRETERS = {"node", "nodejs", "deno", "bun", "ruby", "perl", "php", "lua", "rscript", "osascript", "tclsh", "tsx", "ts-node", "java"}
PYTHON = re.compile(r"(?:python|pypy)[\d.]*w?|.*\.py")
MAKE_READS = re.compile(r" (?:-f ?|--(?:make)?file[= ])(?:-|/dev/stdin)(?: |$)")
# They run the text they are given.
EVALUATORS = {"eval", "iex", "invoke-expression", "source", ".", "crontab", "at", "batch"}
# Commands that run another one, with their options that take a value.
WRAPPERS = {
    "sudo": "-u -g -h -p -C -T -U -D -R -r -t", "doas": "-u -C", "env": "-u --unset -C --chdir", "nohup": "", "time": "-f -o",
    "timeout": "-k -s", "gtimeout": "-k -s", "nice": "-n", "ionice": "-c -n -p", "command": "", "exec": "-a", "builtin": "",
    "stdbuf": "-i -o -e", "setsid": "", "caffeinate": "-t -w", "arch": "", "busybox": "", "xargs": "-n -P -I -L -s -E -d -a",
    "parallel": "-j", "chroot": "", "unbuffer": "",
}
REMOTE = {"ssh": "-i -p -l -o -F -J -L -R -D -b -c -E -e -m -O -Q -S -W -w"}
LAUNCHERS = {"python", "python3", "uv", "uvx", "poetry", "pipenv", "npx", "bunx"}
# Options that only tune the launch, and how many words they take.
LAUNCH_OPTIONS = {"-X": 2, "-W": 2} | dict.fromkeys((
    "run", "exec", "-m", "-B", "-I", "-E", "-s", "-S", "-u", "-O", "-OO", "-q", "--quiet", "--offline", "--frozen", "--no-sync",
    "--no-install", "-y", "--yes"), 1)
# Modules of Python that are the program of the same name.
MODULES = {"pip", "pytest", "unittest", "tox", "nox", "ruff", "mypy", "pyright", "atipspec", "alembic", "twine"}
LOOKS_ONLY = {"--version", "-V", "--help", "--test"}
UNPACKERS = {"tar", "bsdtar", "unzip", "gunzip", "gzip", "bunzip2", "bzip2", "unxz", "xz", "zstd", "unzstd", "7z", "7za",
             "unar", "unrar", "cpio", "ar", "expand-archive"}
COPIES = {"mv", "cp", "ln", "install", "rsync", "ditto"}
# Words that introduce a command inside a compound one.
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "coproc"}
# In the code given to an interpreter: what fetches and what runs a command or more code.
FETCHES = re.compile(r"https?://|urlopen|urlretrieve|requests\.|httpx|fetch\s*\(|Net::HTTP|open-uri|LWP|\bcurl\b|\bwget\b|/dev/(?:tcp|udp)/")
# `model.eval()`, `/x/.exec(text)`, `re.compile` and `require` run nothing.
RUNS = re.compile(
    r"(?<![\w.])(?:(?:globalThis|window|global|__?builtins?(?:__)?|builtins|Kernel|binding|os)\.)?"
    r"(?:exec\w*|eval|system|popen|spawn\w*|Function|instance_eval)\b"
    r"|\b(?:subprocess|Popen|child_process|runpy)\b|\bvm\.|\bvm['\"]")
ONLY_READ = re.compile(r"""\b(?:open|readFile(?:Sync)?)\(\s*(['"])[^'"\n]*\1\s*(?:,\s*(?:encoding\s*=\s*)?(['"])(?:rb?t?|utf-?8)\2\s*)*\)""")
# Commands that answer with what another machine sends.
LISTENERS = {"nc", "ncat", "netcat", "socat", "telnet", "ftp"}
FROM_NETWORK = re.compile(r"/dev/(?:tcp|udp)/")
TRANSFERS = {"scp", "rsync", "sftp"}
ELSEWHERE = re.compile(r"(?:rsync|sftp|scp)://|[\w.@-]+::?(?!//)")
FROM_BUCKET = re.compile(r"\b(?:cp|mv|r?sync)(?: -\S*(?: (?!(?:s3|gs)://)[^-\s]\S*)?){0,9} (?:s3|gs)://")
# Programs that run the code of the folder without naming it, and the files they load.
PROJECT = {"make", "unittest", "npm", "pnpm", "yarn", "pip", "pip3", "pytest", "tox", "nox", "go", "cargo", "mvn", "gradle", "rake", "rspec", "jest",
           "vitest", "gem", "dpkg", "apt", "apt-get", "rpm", "dnf", "yum", "brew", "installer", "easy_install", "msiexec"}
LOADED = re.compile(
    r"\.(?:py|sh|[cm]?[jt]sx?|rb|go|rs|c|h|cpp|mk|gradle(?:\.kts)?)$|^(?:GNU)?[Mm]akefile$|"
    r"^(?:package\.json|pyproject\.toml|setup\.cfg|tox\.ini|pytest\.ini|Cargo\.toml|pom\.xml|Rakefile|\.prettierrc(?:\.\w+)?)$")
HARMLESS_MODULES = {"json.tool", "zipfile", "tarfile", "http.server", "venv"}
FORMATS = re.compile(r"prettier(?: --(?:write|check))?(?: [^-\s]\S*\.(?:json5?|ya?ml|css|html))+")  # it only reads them
# One-letter options of curl and wget that take no value, and so can precede another in the same word.
FLAGS = "#0-9aBbcfgGhIijJkKlLmnNOpqRrsSvVxZ"

UNKNOWN = "\x02"  # in a word, what is not on the line


@dataclass
class Part:
    """One simple command of a line. A substitution stays written in the word that uses it."""

    written: list[str] = field(default_factory=list)  # its words without quotes
    named: list[str] = field(default_factory=list)  # the same and its redirections, with ``UNKNOWN`` for each substitution
    targets: list[str] = field(default_factory=list)  # the files it writes with `>`
    places: list[str] = field(default_factory=list)  # the same, with ``UNKNOWN`` for each substitution
    sources: list[str] = field(default_factory=list)  # the files it reads with `<`
    given: str = ""  # the text on the line that it reads: a document, or what `echo` writes to it
    document: bool = False  # that text was written for it
    piped: bool = False  # it reads what the previous one writes
    inner: list[tuple] = field(default_factory=list)  # its substitutions: ("$", "<" or ">", their text, their commands)
    files: list[tuple[str, str]] = field(default_factory=list)  # what the line wrote before in files that it names
    opaque: bool = False  # nobody knows what it does with the words it is given
    lines: bool = False  # it runs as lines the texts it is given
    alone: bool = False  # it only looks, and what it says goes to nobody who does something else
    stages: bool = False  # it changes what Git keeps for a commit, and no file
    marks: str = ""  # what the line has between the previous command and it: `;`, `|`, `(`…
    listed: tuple[str, ...] = ()  # it takes the names of files that another command lists: the variables of its loops, or "|" by `xargs`

    def __post_init__(self):
        self.named = self.named or list(self.written)
        self.words = launched(self.written)  # what runs in the end
        self.program = name(self.words[0]) if self.words else ""
        self.shell = self.program in SHELLS or self.program in EVALUATORS
        # Whether it runs the text it reads or the file it names.
        self.runs = self.shell or self.program in INTERPRETERS or bool(PYTHON.fullmatch(self.program)) or (
            self.program == "make" and bool(MAKE_READS.search(" ".join(self.words))))
        self.code, self.script = None, self.words[0] if self.words and "/" in self.words[0] else ""
        if self.runs:
            self.code, self.script = _program(self)

    @property
    def reads_code(self):
        """Whether its code is what it reads, and not a file or an option."""
        return self.runs and self.code is None and not self.script

    @property
    def says(self):
        """What it writes, when the line tells."""
        return " ".join([*(w.replace("\\n", "\n").replace("\\t", "\t") for w in self.words[1:]), self.given]) if self.program in ("echo", "printf", "cat", "tee") else ""


def name(word):
    return posixpath.basename(word.rstrip("/")).lower().removesuffix(".exe")


def interprets(word):
    return Part([word]).runs


def unwrap(words, at, valued):
    """Where the command that a wrapper runs starts: after its options, assignments and durations."""
    at += 1
    while at < len(words) and (words[at] in valued or re.match(r"-|\w+=|[\d.]+[smhd]?$", words[at])):
        at += 2 if words[at] in valued else 1
    return at


def _tuned(words, at):
    """The same for an interpreter or package runner, when it starts another program."""
    program, second = name(words[at]), words[at + 1:at + 2]
    if program in ("uv", "poetry", "pipenv") and second != ["run"]:
        return at
    start = at + 1
    while start < len(words) and words[start] in LAUNCH_OPTIONS:
        start += LAUNCH_OPTIONS[words[start]]
    other = start < len(words) and not re.match(r"-|https?://", words[start])
    python = program.startswith("python") and not (other and (words[start].endswith(".py") or words[start] in MODULES))
    return start if other and not python else at


def launched(words):
    """What a command runs in the end, without assignments nor what only starts another one."""
    at = 0
    while at < len(words):
        program, start = name(words[at]), at
        if words[at] in KEYWORDS or re.match(r"\w+\+?=", words[at]):
            start = at + 1
        elif program in WRAPPERS and words[at + 1:at + 2] not in (["-v"], ["-V"]):
            start = unwrap(words, at, WRAPPERS[program].split())
            start = start if start < len(words) else at  # nothing to run: it is the command
        elif program in LAUNCHERS:
            start = _tuned(words, at)
        if start == at:
            break
        at = start
    return words[at:]


def _program(part):
    """What an interpreter runs: (the code in an option, the file). With neither, what it reads."""
    program, words = part.program, part.words
    if program in ("at", "batch", "make"):
        return None, ""  # what follows them is a time, or names what to make
    if program.endswith(".py"):
        return None, words[0]
    if program == "eval" and words[1:]:
        return " ".join(words[1:]), ""
    short = r"-\w*c" if program in SHELLS or program.startswith("py") else r"-\w*[eEpr]|--eval|--print|eval"
    if program in EVALUATORS:
        short = r"(?!)"  # its options give no code
    at = 1
    while at < len(words) and (words[at].startswith("-") and words[at] != "-" or words[at] in ("run", "exec", "x", "eval")):
        option = words[at]
        if option == "--":  # what follows is the file, whatever its name looks like
            at += 1
            break
        if re.fullmatch(short, option) or option.lower() in ("-command", "--command"):
            return next((w for w in words[at + 1:] if not (part.shell and re.fullmatch(r"-\S*", w))), ""), ""
        if option in LOOKS_ONLY:
            return None, option
        if option == "-s" and part.shell:
            return None, ""  # the script is what it reads, whatever follows
        at += 2 if option in ("-W", "-X", "-O", "-o", "--import", "-r", "--require") else 1
    script = words[at] if at < len(words) else ""
    return None, "" if script in ("-", "/dev/stdin", "/dev/fd/0") else script


_TOKEN = re.compile(
    r"(?P<space>[ \t\r]+)|(?P<joined>\\\n|(?<![^\s;|&()])#[^\n]*)|(?P<ansi>\$'(?:[^'\\]|\\.)*')|(?P<single>'[^']*')|(?P<double>\")|"
    r"(?P<number>\$\(\([^()`]*\)\))|(?P<inner>[$<>]\(|`)|(?P<variable>\$(?:\w+|\{\w+\}))|"
    r"(?P<document><<(?!<)-?[ \t]*(?:'[^'\n]+'|\"[^\"\n]+\"|\\?[\w.-]+))|(?P<arrow>\d*(?:&?>{1,2}[|&]?|<>|<{1,3}&?))|"
    r"(?P<separator>[;|&]+|[()\n])|(?P<text>\\.|[^ \t\r\n;|&()<>'\"\\$`]+|[$\\])", re.DOTALL)
_QUOTED = re.compile(
    r"(?P<end>\")|(?P<number>\$\(\([^()`]*\)\))|(?P<inner>\$\(|`)|(?P<variable>\$(?:\w+|\{\w+\}))|"
    r"(?P<text>\\.|[^\"\\$`]+|.)", re.DOTALL)
_MESSAGE = re.compile(r"\s*cat <<-?[ \t]*(['\"])(\w+)\1[ \t]*\n(?:.*\n)?\t*\2\s*", re.DOTALL)
# In a document the quotes are text.
_IN_DOCUMENT = re.compile(r"(?<!\\)\$\((?!\()((?:[^()]|\([^()]*\))*)\)|(?<!\\)`([^`]*)`")
# The options whose value is prose, whatever it says, when one of these words is in the command.
_PROSE = (
    ("git", {"commit", "tag", "merge", "stash", "notes"}, re.compile(r"-[a-zA-Z]*m|--message=?")),
    ("git", {"log", "show", "diff", "rev-list"}, re.compile(r"-[SG]|--grep=?")),
    ("gh", {"pr", "issue", "release", "repo", "label"}, re.compile(r"-[btn]|--(?:body|title|notes)=?")),
)


@dataclass
class _Word:
    text: str
    named: str  # the same, with ``UNKNOWN`` for each substitution
    inner: list[tuple]


TEMPORARY = re.compile(r"\w+\+?=(?:\S*/)?(?:\.atipspec/tmp|(?:/private)?/(?:tmp|var)|\$\{?TMPDIR)(?:\W|$)")


class Reader:
    """Reads lines, and the ones inside them, the way a shell does. It keeps the variables that they set."""

    def __init__(self):
        self.known: dict[str, _Word] = {}
        self.doubt: set[str] = set()  # the variables that perhaps have not the temporary place that a word of the line says
        self.room = 200_000  # how much the variables may add
        self.text, self.at = "", 0
        # A `#` starts a comment for every shell only at the start of a line or after a blank, and outside what is not read here
        # as a shell reads it. Any other is a doubt: a comment as always, or a part of its word when ``literal`` is set.
        self.literal = False
        self.doubted = False  # one of those was found

    def read(self, text):
        """The simple commands of a line, in order. Raises ValueError when it cannot be read whole."""
        outside, self.text, self.at = (self.text, self.at), text, 0
        try:
            return self._commands("")
        finally:
            self.text, self.at = outside

    def _commands(self, close):
        """The commands from here to what closes them."""
        found, words, redirected, waiting = [], [], [], []
        pieces, arrow, before, groups, cases, last, clear = [], "", "", 0, 0, "", True
        # What is open and is not read here as a shell reads it: the `${` that no `}` has ended, without quotes and within a string
        # that a quote inside one ended too early; `((` or a `(` glued to a word, which is a pattern, and what follows `=~`, with the
        # level of the parentheses they opened at.
        braces, quoted, pattern, regular = 0, 0, None, None
        while True:
            token = _TOKEN.match(self.text, self.at)
            kind, value = (token.lastgroup, token[0]) if token else ("end", "")
            prior, following = self.text[self.at - 1:self.at], self.text[self.at + 1:self.at + 2]
            if kind == "joined" and value[0] == "#":
                # ``clear``: nothing comes before it in its line but a blank. A line that goes on is not there for a shell.
                if braces or quoted or regular is not None or pattern is not None or not clear or close and close in value:
                    self.doubted = True
                    kind, value = ("text", "#") if self.literal else (kind, value)
            elif value == "(" and kind == "separator" and pattern is None and (prior == "(" or last not in ("", "space", "separator") and following != ")" and not (
                    prior == "=" and re.fullmatch(r"\w+\+?=", "".join(text for text, _, _ in pieces)))):  # no function, and no list given to a name
                pattern = max(groups - (prior == "("), 0)
            elif kind == "text" and value[0] != "\\":
                # Some shells count the `{` within one too.
                braces = max(braces + value.count("{") * bool(braces or value[0] == "{" and prior == "$" and last == "text") - value.count("}"), 0)
                regular = groups if value == "=~" else None if value == "]]" and regular is not None and groups <= regular else regular
            self.at += len(value)
            last = kind
            clear = clear if value == "\\\n" else kind == "space" and value[-1] in " \t" or value == "\n"
            choice = cases or words and words[0].text == "case"  # its `)` closes nothing
            closes = kind == "end" or value == close and not groups and not choice
            if pieces and (closes or kind in ("space", "document", "arrow", "separator")):
                texts, named, inner = zip(*pieces, strict=True)
                word = _Word("".join(texts), "".join(named), [i for some in inner for i in some])
                if arrow:
                    redirected.append((arrow, word))
                else:
                    words.extend(self._divided(word, not words))
                pieces, arrow = [], ""
            if closes or kind == "separator":
                if words or redirected:
                    self._learn(words)
                    cases += {"case": 1, "esac": -1}.get(words[0].text, 0) if words else 0
                    found.append((before, words, redirected))
                    words, redirected, before = [], [], ""
                before += value
                groups = max(groups + {"(": 1, ")": -1}.get(value, 0), 0)
                pattern = None if value == ")" and pattern is not None and groups <= pattern else pattern
            if closes:
                if kind == "end" and (close or groups or self.at < len(self.text)):
                    raise ValueError("unbalanced shell line")
                return self._parts(found)
            if value == "\n":
                for mark, document in waiting:
                    self._document(mark, document)
                waiting = []
            elif kind == "document":
                redirected.append(("<<", _Word("", "", [])))
                waiting.append((value, redirected[-1][1]))
            elif kind == "arrow":
                arrow = value.lstrip("0123456789")
            elif kind == "double":
                pieces.append(("", "", []))
                quoted = self._quoted(pieces, quoted)
            elif kind not in ("space", "joined", "separator"):
                pieces.append(self._piece(kind, value))

    def _quoted(self, pieces, open_=0):
        """Take a string in double quotes. Returns how many `${` of it no `}` has ended: for a shell a quote inside one does not end
        the string, so what follows is read here in another way until a string ends them."""
        while token := _QUOTED.match(self.text, self.at):
            kind, value, self.at = token.lastgroup, token[0], token.end()
            if kind == "end":
                return open_
            if kind == "text" and value[0] != "\\":
                open_ = max(open_ + value.count("{") * bool(open_ or value[0] == "{" and self.text[token.start() - 1] == "$") - value.count("}"), 0)
            if kind == "text":
                value = value[1:].strip("\n") if value[0] == "\\" and value[1:] in tuple("\\\"$`\n") else value
                pieces.append((value, value, []))
            else:
                pieces.append(self._piece(kind, value, quoted=True))
        raise ValueError("unbalanced quote")

    def _piece(self, kind, value, quoted=False):
        """What a piece of a word becomes: (its text, the same without substitutions, these). Without quotes, what divides
        the value of a variable is a \\x03."""
        if kind == "inner":
            start, close = self.at, "`" if value == "`" else ")"
            parts = self._commands(close)
            code = self.text[start:self.at - 1]
            return value + code + close, UNKNOWN, [("$" if value == "`" else value[0], code, parts)]
        if kind == "variable" and (known := self.known.get(value.strip("${}"))):
            self.room -= len(known.text)
            if self.room < 0:
                raise ValueError("a line that grows without end")
            text = known.text if known.inner or quoted else re.sub(r"\s+", "\x03", known.text)
            return text, known.named if known.inner else text, known.inner
        if kind == "ansi":
            with suppress(UnicodeDecodeError):
                value = codecs.decode(value[2:-1].encode("latin-1", "backslashreplace"), "unicode_escape")
        elif kind == "single":
            value = value[1:-1]
        elif kind == "number":
            value = "0"
        elif kind == "text" and value[0] == "\\":
            value = value[1:]
        return value, value, []

    def _divided(self, word, first):
        """The words that a word becomes when a variable in it has several."""
        texts = [text for text in word.text.split("\x03") if text]
        if len(texts) < 2:
            return [_Word(*(part.replace("\x03", "") for part in (word.text, word.named)), word.inner)]
        line = " ".join(texts)
        inner = [("$", line, self.read(line))] if first else []  # a whole line in a variable
        return [_Word(text, text, inner if text is texts[0] else []) for text in texts]

    def _document(self, mark, document):
        """Take the text of a `<<`, which starts here."""
        delimiter = mark[2:].removeprefix("-").strip()
        name_, tabs = delimiter.strip("'\"\\"), r"\t*" if mark[2] == "-" else ""
        end = re.compile(rf"^{tabs}{re.escape(name_)}[ \t]*(?=$|[`)])", re.MULTILINE).search(self.text, self.at)
        body = self.text[self.at:end.start() if end else None]
        self.at = end.end() if end else len(self.text)
        codes = [a or b for a, b in _IN_DOCUMENT.findall(body)] if name_ == delimiter else []
        document.text, document.inner = body, [("$", code, self.read(code)) for code in codes]

    def _learn(self, words):
        """Note what a command assigns, and the list of a ``for``, which is written ``{a,b}``."""
        # `echo D=/tmp/x` or `D=/tmp/x true` may give no value to D: then what is removed there is not known to be temporary.
        sure = bool(words) and (words[0].text in ("export", "declare", "typeset", "local", "readonly") or all(re.match(r"\w+=", w.text) for w in words))
        self.doubt |= {word.text.partition("=")[0].rstrip("+") for word in words if not sure and TEMPORARY.match(word.text)}
        for word in words:
            if (match := re.match(r"(\w+)=", word.text)) and len(word.text) < 2000:
                self.known[match[1]] = _Word(word.text[match.end():], word.named[match.end():], word.inner)
        if len(words) > 3 and (words[0].text, words[2].text) == ("for", "in"):
            texts = [word.text for word in words[3:19]]
            listed = "{" + ",".join(texts) + "}" if len(texts) > 1 else texts[0]
            self.known[words[1].text] = _Word(listed, listed, [i for word in words[3:] for i in word.inner])

    def _without_prose(self, words):
        """The words of a command without the texts it hands to git or gh, unless they have code that runs: a message
        written as `"$(cat <<'EOF' … EOF)"` has none."""
        runs = launched([word.text for word in words])
        for program, uses, option in _PROSE:
            if runs and name(runs[0]) == program and uses & set(runs):
                kept, before = [], None
                for word in words:
                    given = option.match(word.text)
                    prose = all(_MESSAGE.fullmatch(code) for _, code, _ in word.inner)
                    follows = before and before.end() == len(before.string)
                    if prose and (follows or given and given.end() < len(word.text)):
                        text = "_" if follows else given[0] + "_"
                        word = _Word(text, text, [])
                    kept.append(word)
                    before = None if follows else given
                words = kept
        return words

    def _parts(self, found):
        parts, wrote = [], {}
        for before, words, redirected in found:
            words = self._without_prose(words)
            part = Part([w.text for w in words], [w.named for w in words], piped="|" in before.replace("||", ""), marks=before)
            part.inner = [i for w in [*words, *(w for _, w in redirected)] for i in w.inner]
            given = [parts[-1].says] if part.piped and parts else []
            for arrow, word in redirected:
                if arrow in ("<<", "<<<"):
                    part.document = True
                    given.append(word.text)
                else:
                    (part.targets if ">" in arrow else part.sources).append(word.text)
                    part.named.append(word.named)
                    part.places += [word.named] * (">" in arrow)
            part.given = "\n".join(filter(None, given))
            for file, content in list(wrote.items())[-50:]:
                stem = re.compile(rf"(?<![\w-]){re.escape(file.partition('.')[0])}(?![\w-])|\$")
                if any(stem.search(w) or fnmatchcase(file, name(w)) for w in [*part.words, *part.sources]):
                    part.files.append((file, content))
            parts.append(part)
            for file in [*part.targets, *(part.words[1:] if part.program == "tee" else [])] if part.says else ():
                wrote[posixpath.basename(file)] = part.says
        return parts


def destinations(program, args):
    """Where a download goes: (the files it names, the addresses, whether each address names one)."""
    places, addresses, named = [], [], False
    at = 0
    while at < len(args):
        word = args[at]
        following = args[at + 1] if at + 1 < len(args) else ""
        if match := re.fullmatch(rf"-[{FLAGS}]*{'O' if program == 'wget' else 'o'}(.*)", word):
            places.append(match[1] or following)
            at += not match[1]
        elif match := re.fullmatch(r"--(?:output|output-document|out|download-file)(?:=(.*))?", word):
            places.append(match[1] if match[1] is not None else following)
            at += match[1] is None
        elif word.lower() in ("-outfile", "-o") and program != "wget":
            places.append(following)
            at += 1
        elif re.fullmatch(rf"-[{FLAGS}]*[OJ][{FLAGS}]*|--remote-name(?:-all)?|--download", word) or (
                word == "-d" and program in ("http", "https", "xh")):
            named = True
        elif not word.startswith("-"):
            addresses.append(word)
        at += 1
    return places, addresses, named


class Trail:
    """What a line, and the ones before it, brought from elsewhere. It tells whether a command runs it."""

    def __init__(self, exists=None, earlier=()):
        self.exists = exists  # whether a path was there before the line
        self.earlier = set(earlier)  # names of the files that other lines brought, or their paths; a folder ends in "/"
        self.names: set[str] = set()  # the same, of this line. "*": some whose name it does not say
        self.folders: list[str] = []  # where it unpacked something
        self.over = False  # and that may have replaced what was there
        self.fetches: set[str] = set()  # the commands of the line that bring something
        self.flows = False  # the previous command writes something that was brought

    def brings(self, part):
        """What a command brings: None, or the names of its files and whether it writes something of it."""
        program, args = part.program, part.words[1:]
        if program in DOWNLOADERS:
            places, addresses, named = destinations(program, args)
            names = {_base(place) for place in places} - {"-", "stdout"}
            if named or program in ("wget", "aria2c", "axel") and not places:
                names |= {_base(re.sub(r"[?#].*$", "", a.split("://", 1)[-1])) if "/" in a else "index.html" for a in addresses}
            if any(re.search(r"[$`]", n) for n in names) or names and {"-r", "--recursive", "-i", "-m", "--mirror"} & set(args):
                names.add("*")
            return names, not names or "-" in places
        if program in TRANSFERS and any(ELSEWHERE.match(a) for a in args[:-1]) or (
                program in ("aws", "gsutil") and FROM_BUCKET.search(" ".join(args))):
            several = program in TRANSFERS or re.search(r"sync|-r|-R|\*", " ".join(args))
            return {"*" * bool(several), *(_base(a.rsplit(":", 1)[-1]) for a in args if not a.startswith("-"))}, "-" in args
        if program in REMOTE or program in LISTENERS or program == "gh" and args[:1] in (["api"], ["gist"]) or any(
                map(FROM_NETWORK.match, part.sources)):
            return set(), True
        code = part.code or part.given
        if part.runs and program not in SHELLS and FETCHES.search(code):
            quoted = map(_base, re.findall(r"""['"]([^'"\s]{1,200})['"]""", ONLY_READ.sub("", code)))
            return {q for q in quoted if "." in q and "?" not in q}, True
        return None

    def knows(self, path, folder):
        """Whether a path is one of the files that came from elsewhere."""
        base, whole = _base(path), _whole(folder, path)
        known = self.names | self.earlier
        if not base or {base, whole} & known:
            return bool(base)
        folders = [_whole("", n).rstrip("/") + "/" for n in known if n.endswith("/")]
        return (whole + "/").startswith(tuple(folders)) or bool(re.search(r"[*?\[]", base)) and any(
            fnmatchcase(n, base) for n in known if n != "*")

    def new(self, path, folder):
        """Whether a file may have come out of what the line unpacked: it was not there, or it is where that went."""
        whole = _whole(folder, path)
        return bool(self.folders or "*" in self.names) and (not self.exists or not self.exists(posixpath.normpath(whole)) or any(
            self.over if place == "." else (whole + "/").startswith(place + "/") for place in self.folders))

    def follow(self, part, folder, brought):
        """Whether a command runs something that came from elsewhere, and note what it leaves. ``brought``: the text of
        its substitutions that write something brought."""
        program, words = part.program, part.words
        names, writes = self.brings(part) or (set(), False)
        first = [w for w in words[:1] if "/" in w or w == part.script or w in self.names | self.earlier]  # `ls` is no file of the folder
        named = [w for w in [*first, *words[1:], *part.sources] if self.knows(w, folder)]
        found = self._runs(part, folder, brought, named)
        group = not words or words[0] in ("}", "done", "fi", "esac")  # what comes out of it may be any of its commands
        self.flows = bool(writes or brought or named or part.piped and self.flows or group and self.fetches)
        if self.flows:
            written = [w.removeprefix("of=") for w in words[1:] if w[:1] != "-"] if program in ("tee", "dd", "sponge") or "json.tool" in words else []
            names |= {_base(w) for w in [*part.targets, *written]}
            if program in UNPACKERS or {"zipfile", "tarfile"} & {*words}:
                self._unpack(program, words, folder)
        if named and program in COPIES:
            names |= {_base(w) for w in [*named, words[-1]]}
            place = _whole(folder, words[-1])  # and a folder, with all that is in it
            there = self.exists and self.exists(posixpath.normpath(place))
            names |= {f"{place}/{_base(w)}/" for w in named} if there else {place + "/"}
        self.names |= names - {"", ".", ".."}
        return found

    def _unpack(self, program, words, folder):
        place = next((after for option, after in pairwise(words) if option in ("-d", "-C", "--directory", "--dir")), "")
        place = words[-1] if "zipfile" in words and len(words) > 4 or "tarfile" in words and words[3:4] in (["-e"], ["--extract"]) and len(words) == 6 else place
        self.folders.append("." if "$" in place else _whole(folder, place))
        # `unzip` asks before it replaces a file, and here nobody answers.
        self.over = self.over or program != "unzip" or any(re.match(r"-\w*o", w) for w in words)

    def _loads(self, part, folder):
        """The downloaded files that a program loads although nobody names them."""
        kind = LOADED if not part.runs else re.compile(r"\.py$" if "py" in part.program else r"\.(?:[cm]?[jt]sx?|rb)$")
        here = {_base(n) for n in self.earlier if posixpath.dirname(n) == _whole(folder, "")}
        return [n for n in self.names | here if kind.search(n)]

    def _runs(self, part, folder, brought, named):
        program, words, script = part.program, part.words, part.script
        if any(code in word for code in brought for word in words[:1]):
            return True  # its name is what was brought
        if self.fetches and words and re.match(r"\$\{?\w", words[0]):
            return True  # or what is in a variable that nobody follows
        if program in LAUNCHERS and (named and not ("-m" in words and script in HARMLESS_MODULES - {"venv", "http.server"}) or any(re.match(r"https?://", w) for w in words)):
            return True  # a package
        if part.runs:
            return self._interprets(part, folder, brought, named)
        if program in PROJECT or {"npx", "bunx"} & set(part.written):
            places = ["", "Makefile" if program == "make" else "", *[w for w in words[1:] if not w.startswith("-")][-3:]]
            return bool(named and not FORMATS.fullmatch(" ".join(words))) or self.knows(".", folder) or any(
                self.new(place, folder) or self._loads(part, posixpath.join(folder, place)) for place in places)
        return bool(named and words[0] in named or script and self.new(script, folder))

    def _interprets(self, part, folder, brought, named):
        code, script, program = part.code, part.script, part.program
        if script in LOOKS_ONLY - {"--test"} or "-m" in part.words and script in HARMLESS_MODULES:
            return any(n.partition(".")[0] in sys.stdlib_module_names | {"__init__"} for n in self._loads(part, folder))  # Python looks here first
        own = " ".join(part.words) if program in EVALUATORS else code or script
        if any(text in own for text in brought) or self.fetches and re.match(r"\s*\$\{?\w", code or script):
            return True  # also what is in a variable that nobody follows
        fed = part.piped and bool(self.fetches or self.flows)
        loaded = [] if part.shell else self._loads(part, folder)
        if part.reads_code:
            if part.document:
                return bool(named or RUNS.search(part.given) and self.brings(part))
            network = any(map(FROM_NETWORK.match, part.sources))
            return bool(named or brought or network or fed or self.fetches and not part.sources)
        if code is not None:
            runs = not part.shell and RUNS.search(code) and (fed or self.brings(part))
            return bool(runs) or fed and "xargs" in part.written or any(n.split(".")[0] in code for n in loaded)
        return bool(loaded or script in named or named and program in EVALUATORS or re.match(r"https?://", script)
                    or self.new(script, folder))


def _base(path):
    return posixpath.basename(path.rstrip("/"))


def _whole(folder, path):
    """A path from where the line started, the way the other lines know it."""
    whole = posixpath.normpath(posixpath.join(folder, path))
    return whole if whole in (".", "/") else posixpath.join(".", whole)
