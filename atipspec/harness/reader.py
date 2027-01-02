"""A small lexical reader of source code: tokens, statements and where each one is.

It knows strings, comments and blocks, and nothing else of any language, so that nobody takes a comment
for code, or code for a comment. It runs nothing, never fails on code it does not understand and takes
time in proportion to the size of the text. ``access.py`` looks for access control in what it returns.
"""

from __future__ import annotations

import posixpath
import re
from functools import lru_cache

from ..trust import digest

PYTHON = (".py", ".pyi", ".pyw")
SCRIPT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro")
MARKUP = (".html", ".htm", ".xml", ".svg", ".vue", ".svelte", ".astro", ".mdx")
# Here a single quote holds one character, or opens a Rust lifetime.
CHARACTER = (".go", ".java", ".kt", ".kts", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".swift", ".rs", ".scala")
SLASHES = (*SCRIPT, *CHARACTER, ".php", ".dart", ".groovy", ".gradle", ".proto")
INDENTED = (*PYTHON, ".rb", ".rake", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".env", ".sh", ".bash",
            ".zsh", ".ex", ".exs", ".lua", ".pl", ".pm", ".coffee", ".nim", ".r", ".sql", ".ps1")
DASHES = (".sql", ".lua")

CONDITIONS = {"if", "elif", "else", "elsif", "elseif", "unless", "when", "while", "case", "switch", "match", "guard", "until",
              "catch", "except", "rescue", "default"}
DEFINES = {"def", "function", "func", "fn", "fun", "sub"}
HOLDERS = {"class", "interface", "struct", "trait", "object", "enum", "impl", "namespace", "module", "record", "extension"}
HEADS = {"try", "finally", "for", "do", "begin", "ensure", "with", "async", "loop", "foreach", "static"}
ENDS = {"return", "raise", "throw", "panic", "exit", "die"}  # nothing after it runs
WORDED = {"endif", "endwhile", "endfor", "endforeach", "endswitch"}
DECLARES = {"const", "let", "var", "val"}
NOT_CALLED = {"return", "not", "and", "or", "if", "in", "await", "while", "for", "switch", "case", "new", "is", "yield", "throw",
              "raise", "elif", "unless", "assert", "function", "func", "catch", "typeof", "when", "match", "lambda"}
# A line that ends or starts like this goes on.
OPEN_ENDED = {"=", "&&", "||", "+", "=>", "?", ".", "->", "?.", "and", "or", "not", ":="}
GOES_ON = {".", "?.", "&&", "||", "?", "->", "+"}
IN_CONDITION = {"&&", "||", "==", "!=", "===", "!==", "<", ">", "<=", ">=", "+", "*", ".", "?.", "and", "or", "in", "is"}
STYLES = {"cn", "clsx", "classNames", "classnames", "cx", "twMerge", "cva", "css"}

_WORD = r"[^\W\d][\w$]*|\$[\w$]*|\d[\w.]*"
_OP = r"===|!==|\*\*|==|!=|=>|->|&&|\|\||::|<=|>=|:=|\?\.(?!\d)|\.\.\.|[^\s\w]"
_ATTRIBUTE = re.compile(r"(?<=\s)(?:class|className|style)=(?=[\"'{])")
_REGEX = re.compile(r"/(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*+\])++/[a-z]*")


def _until(quote, *, escapes=True, lines=False):
    stop, other = quote[0], f"|{re.escape(quote[0])}(?!{re.escape(quote[1:])})" if len(quote) > 1 else ""
    plain = rf"[^{re.escape(stop)}{chr(92) * 2 if escapes else ''}{'' if lines else chr(10)}]"
    return re.compile(rf"(?:{plain}{'|' + chr(92) * 2 + '.' if escapes else ''}{other})*+{re.escape(quote)}", re.DOTALL)


class _Style:
    def __init__(self, suffix):
        self.python = suffix in PYTHON
        self.script = suffix in SCRIPT or suffix == ".mdx"
        self.indented = suffix in INDENTED or suffix == ""
        self.bracketed = suffix in (".cs", ".php", ".rs")  # attributes are written [Like(this)]
        self.markup = suffix in MARKUP or suffix in (".jsx", ".tsx", ".js", ".erb", ".php")
        notes = [r"#[^\n]*"] if self.python else [r"(?<!\S)#(?!\[)[^\n]*"] if suffix in (*INDENTED, ".php", "") and suffix != ".sql" else []
        notes += [r"//[^\n]*"] if suffix in SLASHES else []
        notes += [r"--[^\n]*"] if suffix in DASHES else []
        self.blocks = {**({"/*": "*/"} if suffix in SLASHES or suffix == ".sql" else {}),
                       **({"<!--": "-->"} if suffix in MARKUP else {})}
        word = r"[^\W\d]\w*[!?]?(?![=\w])|" + _WORD if suffix in (".rb", ".rake", ".ex", ".exs") else _WORD
        if self.python:
            word = r"(?!(?i:[rbuft]{1,2})['\"])(?:" + word + ")"
        self.scan = re.compile(
            r"(?P<blank>[ \t\r\f\v]+|\\\r?\n)|(?P<line>\n)" + (f"|(?P<note>{'|'.join(notes)})" if notes else "")
            + (f"|(?P<open>{'|'.join(map(re.escape, self.blocks))})" if self.blocks else "")
            + (r"|(?P<prefix>(?i:[rbuft]{1,2})(?=['\"]))" if self.python else "")
            + rf"|(?P<word>{word})|(?P<op>{_OP})")
        long = [q for q in ('"""', "'''") if self.python] or (['"""'] if suffix in CHARACTER and suffix not in (".go", ".rs", ".c", ".h", ".cc", ".cpp", ".hpp") else [])
        self.quotes = [(q, _until(q, lines=True), True) for q in long]
        self.quotes.append(('"', _until('"'), False))
        if suffix in CHARACTER:
            self.quotes.append(("'", re.compile(r"(?:[^'\\\n]|\\[^\n]{1,8}?)'"), False))
        else:
            self.quotes.append(("'", _until("'"), False))
        if self.script or suffix == ".go":
            self.quotes.append(("`", _until("`", escapes=suffix != ".go", lines=True), True))


@lru_cache(maxsize=128)
def _style(suffix):
    return _Style(suffix)


def suffix_of(name):
    base = posixpath.basename(name).lower()
    return ".env" if base.startswith(".env") else posixpath.splitext(base)[1]


def _string(style, text, at, absent):
    """(content, end) of the string that opens here, or None when the quote is only a character."""
    for quote, pattern, long in style.quotes:
        if text.startswith(quote, at) and at >= absent.get(quote, 0):
            if match := pattern.match(text, at + len(quote)):
                return text[at + len(quote):match.end() - len(quote)], match.end()
            end = -1 if long else text.find("\n", at)
            absent[quote] = len(text) if end < 0 else end
    return None


_IN_TEMPLATE = re.compile(r"\\.|`|\$\{", re.DOTALL)
_IN_CODE = re.compile(r"""[`{}]|'(?:[^'\\\n]|\\.)*+'|"(?:[^"\\\n]|\\.)*+"|//[^\n]*+|/\*.*?\*/|(?:(?<=[(,=:!&|?{}\[;])|(?<=[(,=:!&|?{}\[;] ))""" + _REGEX.pattern, re.DOTALL)


def _template(text, at):
    """Where the template that opens before here ends, with the ones that are inside of what it takes from the program. 0 if it does not."""
    while found := _IN_TEMPLATE.search(text, at):
        at, depth = found.end(), found[0] == "${"
        if found[0] == "`":
            return at
        while depth:
            if not (found := _IN_CODE.search(text, at)):
                return 0
            at = found.end()
            depth += (found[0] == "{") - (found[0] == "}")
            if found[0] == "`" and not (at := _template(text, at)):
                return 0
    return 0


# Brackets in a page that only hold what it says of itself: `{/* … */}`.
_EMPTY = re.compile(r"\{(?:\s*+(?:/\*(?:[^*]++|\*(?!/))*+\*/|//[^\n]*+\n))++\s*+\}")


# What is at the left of a script or a page, and the end of an element: no comment has them, but one that hides code or says how it is.
_CODE = re.compile(r"</|\n(?:(?:export|import|const|let|var|function|class|async|type|interface|enum)\b|<)")


def _of_a_page(text, at, end):
    """Whether what looks like a comment can be what a page says, as in `image/*` or `Price // {total}`."""
    before = text[text.rfind("\n", 0, at) + 1:at].strip()
    return before != "" and before[-1] not in "{;,(" and (_CODE.search(text, at, end) is not None or "{" in text[at:end] and re.fullmatch(r"[\w\s]+", before) is not None)


def tokens(name, text, *, exact=False):
    """(kind, text) of everything a program reads: "word", "text" for a string, "op", and "line" with the
    indentation of the line that follows. Comments and the look of a page are left out. ``exact``: to know whether a script is another
    one. Then a template that takes something from the program is told from a string with the same letters, // inside what a page says, as in
    an address, is no comment, and it is a ValueError when nobody can tell whether something is one."""
    style, found, at, size = _style(suffix_of(name)), [], 0, len(text)
    absent: dict[str, int] = {}
    scan = style.scan.match
    start = re.match(r"[ \t]*", text)
    found.append(("line", len(start[0].expandtabs()) if start else 0))
    while at < size:
        char = text[at]
        if exact and char == "`" and at >= absent.get("${", 0):
            if end := _template(text, at + 1):
                found.append(("text", "`" * ("${" in text[at:end]) + text[at + 1:end - 1]))
                at = end
                continue
            absent["${"] = size
        if char in "\"'`" and (string := _string(style, text, at, absent)):
            found.append(("text", string[0]))
            at = string[1]
            continue
        if char == "/" and style.script and at >= absent.get("/", 0) and not text.startswith(("//", "/*"), at):
            kind, last = found[-1]
            if kind == "line" or last in ("return", "typeof", "case") or (kind == "op" and last not in (")", "]", "}", "<")):
                if match := _REGEX.match(text, at):
                    found.append(("text", match[0]))
                    at = match.end()
                    continue
                end = text.find("\n", at)
                absent["/"] = size if end < 0 else end
        if exact and char == "{" and (found[-1][0] == "line" or found[-1] in (("op", ">"), ("op", "}"))) and (match := _EMPTY.match(text, at)):
            at = match.end()
            continue
        if exact and char == "/" and text.startswith("//", at) and at and not (text[at - 1].isspace() or text[at - 1] in ";,(){}[]"):
            found += [("op", "/")] * 2
            at += 2
            continue
        if style.markup and char in "cs" and (match := _ATTRIBUTE.match(text, at)):
            end = _look(style, text, match.end(), absent)
            if end:
                at = end
                continue
        match = scan(text, at)
        if not match:
            at += 1
            continue
        kind = match.lastgroup
        if kind == "open":
            closer = style.blocks[match[0]]
            end = text.find(closer, match.end()) if at >= absent.get(closer, 0) else -1
            if end >= 0:
                if exact and match[0] == "/*" and _of_a_page(text, at, end):
                    raise ValueError("a comment, or what a page says")
                at = end + len(closer)
                continue
            absent[closer] = size
            found.extend(("op", c) for c in match[0])
        elif kind == "line":
            blank = re.compile(r"[ \t]*").match(text, match.end())
            found.append(("line", len(blank[0].expandtabs()) if blank else 0))
        elif kind in ("word", "op"):
            found.append((kind, match[0]))
        elif exact and kind == "note" and _of_a_page(text, at, match.end()):
            raise ValueError("a comment, or what a page says")
        at = match.end()
    return _unformatted(found) if style.script else found


# How strongly an operator holds what is next to it. Anything else that is not a name holds more than these.
BINDS = {"=": 0, "=>": 0, "?": 0, ":": 0, "...": 0, "yield": 0, "||": 2, "&&": 3}
EDGES = {"return", "throw", "case", "default", "else", "of", "yield", "=", "=>", "(", "[", "{", ",", ";"}
UNARY = {"await": 5, "typeof": 5, "void": 5, "!": 5, "?": 1, ":": 1, "||": 2, "&&": 3}


def _unformatted(found):
    """JavaScript without the brackets that only its formatter decides: `(x) =>`, `return (…)`, `(a && b) || c`."""
    opened, gone = [], set()
    groups = []  # (where it opens, where it closes, how weakly it holds together, its line ends)
    for at, (kind, text) in enumerate(found):
        if kind == "op" and text in ("(", "[", "{"):
            opened.append([text, at, 6, []])
        elif kind == "op" and text in (")", "]", "}"):
            if opened and opened[-1][0] + text in ("()", "[]", "{}"):
                bracket, start, binds, lines = opened.pop()
                if bracket == "(":
                    groups.append((start, at, binds, lines))
        elif opened and kind == "line":
            opened[-1][3].append(at)
        elif opened and (kind == "op" and text not in (".", "?.", ";") or text in ("await", "typeof", "new", "in", "as", "instanceof", "yield")):
            opened[-1][2] = min(opened[-1][2], -9 if text == "," else BINDS.get(text, 4))
    for start, end, binds, lines in groups:
        inside = [token for token in found[start + 1:min(end, start + 8)] if token[0] != "line"]
        left = next((found[n] for n in range(start - 1, max(-1, start - 9), -1) if found[n][0] != "line"), ("op", ";"))
        after = next((n for n in range(end + 1, min(end + 9, len(found))) if found[n][0] != "line"), None)
        right = found[after] if after is not None else ("op", ";")
        if right == ("op", "=>") and len(inside) == 1 and inside[0][0] == "word" and end - start == 2:
            gone |= {start, end}
            continue
        if not inside or inside[0] in (("op", "{"), ("word", "function"), ("word", "class"), ("word", "async")):
            continue
        if inside[0] == ("op", "<") and found[end - 1 - (found[end - 1][0] == "line")] == ("op", ">"):
            binds = 6  # an element of a page
        before = -1 if left[1] in EDGES and left[0] != "text" else UNARY.get(left[1], 9)
        ends = right[0] == "word" and after != end + 1 or right[0] == "op" and right[1] in (")", "]", "}", ",", ";")
        outer = max(before, -1 if ends else UNARY.get(right[1], 9) if right[1] != "!" else 9)
        if binds > outer or binds == outer in (2, 3):
            gone |= {start, end, *lines}
    return [token for at, token in enumerate(found) if at not in gone] if gone else found


def _look(style, text, at, absent):
    """The end of a class or style attribute, or None when its value may do something."""
    if text[at] != "{":
        string = _string(style, text, at, absent)
        return string[1] if string else None
    match = re.compile(r"\{(?:[^{}]|\{[^{}]*+\})*+\}").match(text, at, at + 4000)
    if match and all(call in STYLES for call in re.findall(r"([\w$]+)\s*\(", match[0])):
        return match.end()
    return None


def _spelled(kind, text):
    return f"'{text}'" if kind == "text" else text


def spell(parts):
    """One spelling for a list of tokens, however the code was formatted or quoted."""
    found = []
    for kind, text in parts:
        if found and text in (")", "]", "}") and kind == "op" and found[-1] == ",":
            found.pop()
        found.append(_spelled(kind, text))
    while found and found[-1] in (",", ";"):
        found.pop()
    return " ".join(found)


class Scope:
    """Where a statement is: the function it belongs to and the conditions it depends on."""

    __slots__ = ("bodies", "call", "chain", "condition", "dead", "last", "owner", "tries", "trying")

    def __init__(self, parent=None, owner=None, condition=None, call=None):
        self.owner = owner if owner is not None else parent.owner if parent else ""
        self.chain = parent.chain if parent else ""
        self.bodies = parent.bodies if parent else ()  # the functions whose text includes this one
        self.call = call or (parent.call if parent else None)
        self.condition = condition  # the statement that decides whether this runs
        self.last = ""  # the latest condition, which an `else` continues
        self.tries = parent.tries if parent else ()  # for each `try` around it, what handles its errors
        self.trying: list = []  # the same for the latest `try` that starts here
        self.dead = parent.dead if parent else False  # after a `return`: it never runs


class Statement:
    __slots__ = ("dead", "defines", "depth", "follows", "guards", "kind", "parts", "passes", "scope", "stops")

    def __init__(self, parts, scope, kind, depth):
        self.parts, self.scope, self.kind, self.depth = parts, scope, kind, depth
        self.stops = None  # for a condition: the first statement that depends on it
        self.passes = []  # for one that handles errors: every statement that depends on it
        self.follows = False  # and whether something comes after it and its `try`
        self.dead = scope.dead
        self.guards = None  # for a decorator: what it is on
        self.defines = None  # the name of the function or type that starts here


class Body:
    """What a function does, statement by statement."""

    __slots__ = ("first", "name", "parts", "text")

    def __init__(self, name, parts):
        self.name, self.parts, self.text, self.first = name, parts, [], None


def _names(parts, indented, opens=False):
    """(name, is a function) of what a statement defines, or None. ``opens``: a block follows it."""
    parts = parts[:64]
    words = [t if k == "word" else "" for k, t in parts]
    for at, word in enumerate(words):
        if word in DEFINES and (at == 0 or words[at - 1] or parts[at - 1][1] in ("=", ":", "(", ",", "=>")):
            after = at + 1
            if after < len(parts) and parts[after][1] == "*":
                after += 1
            if word == "func" and after < len(parts) and parts[after][1] == "(":  # the receiver of a Go method
                while after < len(parts) and parts[after][1] != ")":
                    after += 1
                after += 1
            if word == "def" and words[after:after + 1] == ["self"]:
                after += 2
            if after < len(parts) and words[after]:
                return words[after], True
            break
        if word in HOLDERS and at + 1 < len(parts) and words[at + 1] and (at == 0 or words[at - 1]):
            return words[at + 1], False
    if indented:
        return None
    if ("op", "=>") in parts or "function" in words:
        for at, (_, text) in enumerate(parts[:-1]):
            if text == "(" and at and words[at - 1]:
                return None  # an argument of a call
            if text in ("=", ":") and at and words[at - 1] and (at < 2 or parts[at - 2][1] not in (".", ")")):
                return words[at - 1], True
        return None
    if not opens or words[0] in (NOT_CALLED | CONDITIONS | HEADS) - {"async", "static"} or ("op", "=") in parts:
        return None
    depth = 0
    for at, (_, text) in enumerate(parts):
        if text == "(" and not depth and at and words[at - 1]:
            return words[at - 1], True
        depth += (text in ("(", "[")) - (text in (")", "]"))
    return None


class _Frame:
    __slots__ = ("call", "current", "groups", "literal", "pending", "scope", "worded")

    def __init__(self, scope, *, literal=False, call=None):
        self.scope, self.current, self.groups = scope, [], []
        self.pending = None  # the scope that a condition without braces gives to the next statement
        self.literal = literal
        self.call = call
        self.worded = False  # it ends with a word: `if (…): … endif;`


class _Reader:
    def __init__(self, name, text):
        self.style = _style(suffix_of(name))
        self.found: list[Statement] = []
        self.bodies: list[Body] = []
        self.frame = _Frame(Scope())
        self.frames: list[_Frame] = []
        self.columns: list[tuple[int, Scope]] = []  # for languages whose blocks are indented
        self.levels = [0]
        self.guards: list[Statement] = []
        self.column = 0
        self.read(tokens(name, text))

    # Statements --------------------------------------------------------------------------------
    def scope(self):
        if self.style.indented:
            while self.columns and self.columns[-1][0] >= self.column:
                self.columns.pop()
            return self.columns[-1][1] if self.columns else self.frame.scope
        return self.frame.pending or self.frame.scope

    def end(self, *, opens=False):
        """The current statement ends. ``opens``: a block of its own follows."""
        frame = self.frame
        parts, frame.current, frame.groups = frame.current, [], []
        while parts and parts[0] == ("op", "}"):
            parts = parts[1:]
        while parts and parts[-1][1] in (";", ",") and parts[-1][0] == "op":
            parts = parts[:-1]
        if not parts:
            return
        scope = self.scope()
        first = parts[0][1] if parts[0][0] == "word" else ""
        if self.style.indented:
            while self.levels[-1] > self.column:
                self.levels.pop()
            if self.levels[-1] < self.column:
                self.levels.append(self.column)
        depth = len(self.levels)
        if self.style.python and all(kind == "text" for kind, _ in parts):
            return  # a docstring
        if self.decorates(parts):
            statement = Statement(parts, scope, "guard", depth)
            self.found.append(statement)
            self.guards.append(statement)
            return
        condition = first in CONDITIONS and not (first == "default" and parts[1:2] != [("op", ":")])
        defined = None if condition else _names(parts, self.style.indented, opens)
        statement = Statement(parts, scope, "condition" if condition else "plain", depth)
        self.found.append(statement)
        if self.guards:
            holder = defined[0] if defined else scope.owner
            for guard in self.guards:
                guard.guards = holder
            self.guards = []
        text = spell(parts)
        for body in scope.bodies:
            body.text.append(f"{first if condition else ''}{len(scope.chain)}:{text}")
            body.first = body.first or statement
        if scope.condition is not None:
            scope.condition.stops = scope.condition.stops or statement
            scope.condition.passes.append(statement)
        if first not in ("catch", "except", "rescue", "finally", "ensure", "else", "end"):
            for handler in scope.trying:
                handler.follows = True
        inner = None
        if first in ENDS and (self.style.python or not {("word", "if"), ("word", "unless")} & set(parts)):
            scope.dead = True
        elif first in ("case", "default", "when"):
            scope.dead = False
        if first in ("try", "begin") or first == "with" and ("word", "suppress") in parts:
            inner = Scope(scope)
            scope.trying = [] if first != "with" else [statement]
            inner.tries = (*scope.tries, scope.trying)
        elif condition:
            if first in ("except", "catch", "rescue"):
                scope.trying.append(statement)
            inner = Scope(scope, condition=statement)
            again = first in ("else", "elif", "elsif", "elseif", "catch", "except", "rescue", "default", "when", "case")
            said = f"{scope.last if again else ''}|{text}"
            scope.last = said if len(said) < 2000 else f"{said[:1000]}{hash_of(said)}"
            chain = f"{scope.chain}>{scope.last}"
            inner.chain = chain if len(chain) < 4000 else hash_of(chain)
        elif defined:
            statement.defines = defined[0]
            inner = Scope(scope, owner=defined[0])
            inner.dead, inner.tries = False, ()
            if defined[1]:
                body = Body(defined[0], parts)
                self.bodies.append(body)
                if not opens and not self.style.indented:
                    body.text.append(text)  # `const f = () => …`: all of it is here
                inner.bodies = (*scope.bodies[-7:], body)
        if self.style.indented:
            if inner:
                self.columns.append((self.column, inner))
        elif condition or opens:
            frame.pending = inner or Scope(scope)
        else:
            frame.pending = None

    def decorates(self, parts):
        if parts[0] == ("op", "@"):
            return True
        return self.style.bracketed and (parts[0] == ("op", "[") or parts[:2] == [("op", "#"), ("op", "[")]) and (
            parts[-1] == ("op", "]"))

    # Blocks ------------------------------------------------------------------------------------
    def enter(self):
        """A brace opens a block of code, or a value inside an expression."""
        frame = self.frame
        current = frame.current
        head = not frame.groups and (
            not current or current[-1] != ("op", "=>") and (
                current[0][1] in CONDITIONS | HEADS or _names(current, False, True) is not None))
        if head:
            self.end(opens=True)
            scope = frame.pending or Scope(frame.scope)
            frame.pending = None
            self.frames.append(frame)
            self.frame = _Frame(scope)
            return
        scope = frame.pending or frame.scope
        owner, code = None, current[-1] in (("op", "=>"), ("op", ")"))
        call = frame.groups[-1][4] if frame.groups else frame.call
        if code:
            named = _names(current, False) if not frame.groups else None
            if named:
                owner = named[0]
            elif frame.groups and frame.groups[-1][0] and frame.groups[-1][1]:
                owner = f"{frame.groups[-1][0]} {frame.groups[-1][1]}"
        inner = Scope(scope, owner=owner, call=call)
        if owner and code and not frame.groups:
            body = Body(owner, current)
            self.bodies.append(body)
            inner.bodies = (*scope.bodies[-7:], body)
        self.frames.append(frame)
        self.frame = _Frame(inner, literal=not code, call=call)

    def close(self):
        self.end()
        if not self.frames:
            return
        self.frame = self.frames.pop()
        if self.frame.current:
            self.frame.current.append(("op", "{}"))

    # Tokens ------------------------------------------------------------------------------------
    def read(self, stream):
        style, broken = self.style, False
        for kind, text in stream:
            frame = self.frame
            if kind == "line":
                if style.indented:
                    if not frame.groups:
                        self.end()
                        self.column = text
                else:
                    broken = True
                continue
            current = frame.current
            if broken:
                broken = False
                if current and not frame.groups and not (kind == "op" and text in GOES_ON) and not (
                        current[-1][1] in OPEN_ENDED and current[-1][0] != "text"):
                    if len(current) > 1 or current[0] != ("op", "@"):
                        if (kind, text) != ("op", "{") or _names(current, False, True) is None:
                            self.end()
                        current = frame.current
            if not style.indented and not frame.groups:
                if (kind, text) == ("op", ":") and current and (
                        current == [("word", "else")] or current[-1] == ("op", ")") and self.asked(current)):
                    if frame.worded and current[0][1] in ("else", "elseif"):  # the block before it ends here
                        frame.current = []
                        self.close()
                        self.frame.current = current
                    self.enter()
                    self.frame.worded = True
                    continue
                if frame.worded and kind == "word" and text in WORDED:
                    self.close()
                    continue
            if current and not frame.groups:
                last = current[-1]
                if current[0] == ("op", "@") and len(current) > 1 and (
                        last == ("op", ")") or last[0] == "word" and text not in (".", "(")):
                    self.end()
                elif style.bracketed and last == ("op", "]") and self.decorates(current):
                    self.end()
                elif not style.indented and current == [("word", "else")] and text not in ("if", "{"):
                    self.end()
                elif not style.indented and last == ("op", ")") and self.asked(current) and text not in IN_CONDITION:
                    self.end()
                current = frame.current
            if kind == "op":
                if text == "{" and not style.indented and not self.lists(current):
                    self.enter()
                    continue
                if text == "}" and not style.indented and not (frame.groups and frame.groups[-1][3] == "{"):
                    self.close()
                    continue
                if text in ("(", "[", "{"):
                    callee = current[-1][1] if text == "(" and current and current[-1][0] == "word" and (
                        current[-1][1] not in NOT_CALLED) else None
                    around = frame.groups[-1][4] if frame.groups else frame.call
                    frame.groups.append([callee, "", len(current), text, callee or around])
                elif text in (")", "]", "}") and frame.groups:
                    frame.groups.pop()
                elif not frame.groups:
                    if text == ";" and not (current and current[0][1] in ("if", "for", "switch") and not self.asked(current)):
                        self.end()
                        continue
                    if text == "," and frame.literal:
                        self.end()
                        continue
                    if text == ":" and self.heads(current):
                        self.end()
                        if style.python:
                            # What follows on the line depends on it.
                            self.column += 1
                        continue
            elif kind == "text" and frame.groups and len(current) == frame.groups[-1][2] + 1:
                frame.groups[-1][1] = text[:80]
            frame.current.append((kind, text))
        while self.frames:
            self.close()
        self.end()

    def heads(self, current):
        """Whether a colon ends the head of a block or of a case."""
        if not current:
            return False
        first = current[0][1] if current[0][0] == "word" else ""
        if self.style.python:
            return first in CONDITIONS | DEFINES | HOLDERS | HEADS
        return not self.style.indented and first in ("case", "default")

    @staticmethod
    def asked(current):
        """Whether these are a condition in brackets, complete: `if (…)`, `} else if (…)`."""
        at = 0
        while at < len(current) and current[at][0] == "word" and current[at][1] in CONDITIONS | {"for"}:
            at += 1
        return bool(at) and at < len(current) and current[at] == ("op", "(")

    @staticmethod
    def lists(current):
        """A brace that only lists names: `import { a }`, `const { a } = …`."""
        if not current or current[0][0] != "word":
            return False
        return current[0][1] == "import" or (current[-1][1] in DECLARES | {"export", "type"} and current[-1][0] == "word")


def hash_of(text):
    return digest(text.encode("utf-8", "surrogatepass"))


def statements(name, text):
    """(statements, bodies of the functions) of a source file."""
    reader = _Reader(name, text)
    return reader.found, reader.bodies


def spelled(name, text):
    """The whole program with one spelling: equal for two texts that only differ in comments, documentation,
    formatting or the look of a page."""
    style = _style(suffix_of(name))
    if style.indented:
        found, _ = statements(name, text)
        return "\n".join(f"{s.depth} {spell(s.parts)}" for s in found)
    parts = []
    for kind, value in tokens(name, text):
        if kind == "line":
            if parts and parts[-1][1] in ("return", "break", "continue", "throw", "yield"):
                parts.append(("op", ";"))
        elif (kind, value) != ("op", ";"):
            parts.append((kind, value))
    return spell(parts)
