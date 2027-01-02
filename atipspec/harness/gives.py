"""What a source file gives: its names, each one with a mark of its code and the names that it uses.

The mark is another one only when the program is: comments, documentation and formatting are not in it. Python is read by its own grammar.
JavaScript and TypeScript are read by their words and brackets, and what is not understood belongs to the whole file. Nothing is run."""

from __future__ import annotations

import ast
import builtins
import json
import re
import sys
import warnings
from functools import lru_cache

from .reader import SCRIPT, hash_of, tokens

LOADS = ""  # what a file does when it is loaded, and is of none of its names: everybody who loads it has it
STAR = "*"  # before a module: all that it has is given as well. With a space, before a name: who takes all takes it
GIVES = "export "  # before a name: others can take it
TYPE = "~"  # before a mark: it is gone when the program runs
PAGES = (".vue", ".svelte", ".astro")
LARGEST = 1_000_000  # bytes: the index does not look inside of a larger one either
AS_READ = f"2 {sys.version_info[0]}.{sys.version_info[1]} "  # another way to read a file, or another grammar, gives other marks


class _Names:
    """What is read of a file, name by name. A name can be given more than once."""

    def __init__(self):
        self.said, self.uses, self.types, self.acts, self.alone, self.any, self.hands, self.takes = {}, {}, set(), set(), set(), set(), set(), {}

    def put(self, name, said, uses=(), *, only_type=False):
        if name not in self.said and only_type:
            self.types.add(name)
        elif not only_type:
            self.types.discard(name)
        self.said.setdefault(name, []).append(said)
        self.uses.setdefault(name, set()).update(uses)

    def take(self, module, name=None):
        """It imports a name of that module, or all of it."""
        self.takes[module] = None if name is None or self.takes.get(module, ()) is None else [*self.takes.get(module, ()), name]


@lru_cache(maxsize=64)
def reading(path, raw):
    """What a file gives, or None when nothing here can read it: ``names`` {name: mark}, ``uses`` {name: those that it uses}, ``takes`` {what
    it imports: the names that it takes, or None for all}, ``acts``: the names that do something only by being there, ``alone``: those of
    them that nothing else of the file uses, so that if nobody takes them they are there for what they do, ``any``: those that use others by
    a name that is put together while it runs, ``hands``: those that a package imports to give them, and ``hides``: those that take the place
    of one of the language."""
    if raw is None or len(raw) > LARGEST:
        return None
    try:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")
        if path.endswith(".json"):
            found = _Names()
            found.put(LOADS, json.dumps(json.loads(text), sort_keys=True))
        elif path.endswith((".py", *SCRIPT)):
            found = _python(text, path.endswith("__init__.py")) if path.endswith(".py") else _page(path, text) if path.endswith(PAGES) else _script(path, text)
        else:
            return None
    except Exception:  # noqa: BLE001 - whatever somebody writes, what cannot be read is told as that
        return None
    return {"names": {name: TYPE * (name in found.types) + hash_of("\n".join(said))[:16] for name, said in found.said.items()},
            "uses": {name: found.uses[name] for name in found.said}, "takes": found.takes, "acts": found.acts, "alone": sorted(found.alone), "any": found.any,
            "hands": found.hands,
            "hides": found.said.keys() & (OF_PYTHON if path.endswith(".py") else OF_A_SCRIPT)}


# Python

DEFINES = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
TABLES = (ast.Dict, ast.List, ast.Set, ast.DictComp, ast.ListComp, ast.SetComp)
KEEPS_NOTHING = {"getLogger", "get_logger", "TypeVar", "ParamSpec"}  # what these make is no table where something else is put
# What these are put on runs when somebody calls it, and nobody else has it. Any other that is not of the language could keep it.
WRAPS = {*"""atomic attrs cache_control cache_page cached csrf_exempt define frozen inject jit login_required method_decorator never_cache njit permission_required
    require_GET require_POST require_http_methods require_safe retry user_passes_test validate_call""".split()}
OF_PYTHON = {*dir(builtins)}
STANDARD = sys.stdlib_module_names - {"atexit", "signal"}  # to import these, or to be given to them, does nothing for anybody else
BY_NAME = {"getattr", "getmembers", "globals", "vars", "dir", "__dict__"}


# Each one begins with letters that are always there: that is what makes them quick.
NAME, SET, CALLED, DOTTED = (re.compile(said + r"'([^']*)'") for said in (r"Name\(id=", r"Def\(name=", "asname=", "attr="))
STORED = re.compile(r"Name\(id='([^']*)', ctx=(?:Store|Del)\(")
BROUGHT = re.compile(r"alias\(name='([^'.]*)[^']*'\)")
SHARED = re.compile(r"Global\(names=\[([^\]]*)\]")


# A text that is no sentence, as the "Item" or "Item.id == Order.item" of a model, can name what the file has.
QUOTED, SENTENCE, WORD = re.compile(r"""Constant\(value=('(?:[^'\\]|\\.)*+'|"(?:[^"\\]|\\.)*+")"""), re.compile(r"\w\s+\w"), re.compile(r"[^\W\d][\w$]*")


def _words(said, known=()):
    """(the names that a piece of Python uses, those that it gives, the attributes that it names, those that it shares with the file), out of
    the text that tells its tree: a quote never is in a name, and a text that looks like one only adds to them. ``known``: those that count also
    when they are in a text."""
    names, attributes = {*NAME.findall(said)}, {*DOTTED.findall(said)}
    given = {*STORED.findall(said), *SET.findall(said), *CALLED.findall(said), *BROUGHT.findall(said)}
    names.update(word for text in QUOTED.findall(said) if known and not SENTENCE.search(text) for word in WORD.findall(text) if word in known)
    return names | attributes & {"__doc__"}, given, attributes, {name.strip(" '") for its in SHARED.findall(said) for name in its.split(",")}


def _without_what_documents_it(tree):
    """Takes the texts that document it out of a tree, and returns them."""
    found, waiting = [], [tree]
    while waiting:
        node = waiting.pop()
        if isinstance(node, (ast.Module, *DEFINES)) and (said := ast.get_docstring(node, clean=False)) is not None:
            found.append(said)
            node.body = node.body[1:] or [ast.Pass()]
        for part in ("body", "orelse", "finalbody", "handlers", "cases"):
            waiting += its if isinstance(its := getattr(node, part, None), list) else ()
    return found


def _not_for_others(test):
    """Whether what depends on this is only for who checks its types, or for who runs the file by itself."""
    if isinstance(test, ast.Compare):
        return isinstance(test.ops[0], ast.Eq) and {*map(ast.unparse, (test.left, *test.comparators))} == {"__name__", "'__main__'"}
    return getattr(test, "attr", getattr(test, "id", "")) == "TYPE_CHECKING"


def _first(node):
    """The name that something begins with: `app` of `app.on("paid")`."""
    while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        node = getattr(node, "value", getattr(node, "func", None))
    return getattr(node, "id", "")


def _python(text, package):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text)
    found, tables, imported, brought, written, classes, made, read, asked = _Names(), set(), set(), {}, [], [], set(), set(), set()
    for said in _without_what_documents_it(tree):
        found.put("__doc__", said, only_type=True)  # nobody reads it, but who says so
    known = {getattr(one, "asname", None) or one.name for node in tree.body for one in ([node] if isinstance(node, DEFINES) else getattr(node, "names", ())) if not isinstance(one, str)}
    waiting = tree.body[::-1]
    while waiting:
        node = waiting.pop()
        if isinstance(node, ast.If) and _not_for_others(node.test):
            waiting += node.orelse[::-1]
            read.update(*(_words(ast.dump(its), known)[0] for its in node.body))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            module = f"{'.' * node.level}{node.module or ''}#" if isinstance(node, ast.ImportFrom) else ""
            for alias in node.names:
                name, whole = alias.asname or alias.name, alias.name == "*"
                found.take(module + alias.name.replace("*", ""), None if whole or not module else alias.name)
                if whole or module == "__future__#":
                    found.put(STAR + module, "")
                    found.put(LOADS, module + alias.name)
                    continue
                first = name.partition(".")[0]
                found.put(first, module + (first if "." in name else alias.name))
                if "." in name:  # `import a.b` and `import a.c` give the same name
                    found.put(name, "")
                imported.add(first)
                if re.split(r"[.#]", module or alias.name)[0] not in STANDARD:
                    brought[name] = first
        elif isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)) and all(
                isinstance(one, ast.Constant) for one in node.value.elts):
            found.put(f"{STAR} ", "")
            for one in node.value.elts:  # one more is a new one
                found.put(f"{STAR} {one.value}", "")
                read.add(one.value)
        else:
            said, value, defines = ast.dump(node), getattr(node, "value", None), isinstance(node, DEFINES)
            words, given, attributes, shared = _words(said, known)
            asked |= attributes
            if defines:
                if isinstance(node, ast.ClassDef):
                    makes = "__init_subclass__" in given or any(one.arg == "metaclass" and "ABCMeta" not in ast.dump(one.value) for one in node.keywords)
                    classes.append((node.name, {*map(_first, node.bases)}, makes))
                    _class(found, node, words, attributes, known)
                given = {node.name}
                written += [(one, node.name) for one in node.decorator_list]
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else ()
            if not defines and not (targets and all(isinstance(one, (ast.Name, ast.Tuple, ast.List, ast.expr_context)) for its in targets for one in ast.walk(its))):
                given.add(LOADS)  # it is not only to give a name to something
            for name in () if isinstance(node, ast.ClassDef) else given:
                found.put(name, said, words - {name})
            if isinstance(value, TABLES) or isinstance(value, ast.Call) and getattr(value.func, "attr", getattr(value.func, "id", "")) not in KEEPS_NOTHING:
                tables |= given
                made |= given - {LOADS} if isinstance(value, ast.Call) and _first(value) not in OF_PYTHON | {""} | imported - {*brought.values()} else set()
            if getattr(node, "decorator_list", ()) or getattr(node, "bases", ()) or "Call(" in said and not defines:
                found.acts |= given
            if words & {"globals", "eval", "exec"} or "modules" in attributes and "__name__" in words:
                found.any |= given
            for one in shared:
                found.uses.setdefault(one, set()).add(node.name if defines else LOADS)
    for decorator, name in written:
        # `@router.get(…)` gives the function to that router, and `@register(…)` to the table of this file where it puts it: who uses
        # them uses it, and a new one is there from then on. With one of another file, it is given to something that is not here.
        holder, first = decorator.func if isinstance(decorator, ast.Call) else decorator, _first(decorator)
        holders = ({first} - imported if isinstance(holder, ast.Attribute) else found.uses.get(first, set()) & tables) & found.said.keys()
        for one in holders:
            found.put(one, f"{name} {ast.dump(decorator)}", {name})
        if not holders and getattr(holder, "attr", first) not in WRAPS and not {first, *found.uses.get(first, ())}.isdisjoint(brought.values()):
            made.add(name)
    makers = {name for name, _, makes in classes if makes or "__subclasses__" in asked}
    for name, bases, _ in classes:  # a class that keeps those that are made of it
        for one in bases & makers:
            found.put(one, name, {name})
            makers.add(name)
    found.hands = {*brought} if package else set()
    used = read.union(*found.uses.values())
    found.alone = made - used | {name for name, first in brought.items() if first not in used or "." in name and name.rpartition(".")[2] not in asked}
    return found


def _class(found, node, words, attributes, known):
    """A class that is made of no other gives each thing that it has, and a new one alters nobody. In one that is, or that looks for
    things by their name, a new one can take the place of another."""
    plain = not node.keywords and not node.decorator_list and {*map(ast.unparse, node.bases)} <= {"object"} and not (words | attributes) & BY_NAME
    rest = []
    for part in node.body if plain else ():
        target = getattr(part, "target", None) or (getattr(part, "targets", None) or [None])[0]
        name = part.name if isinstance(part, DEFINES) else target.id if isinstance(target, ast.Name) and len(getattr(part, "targets", "1")) == 1 else ""
        if name and not name.startswith("__"):
            found.put(f"{node.name}.{name}", said := ast.dump(part), _words(said, known)[0])
        else:
            rest.append(part)
    node.body = rest if plain else node.body
    said = ast.dump(node)
    found.put(node.name, said, (_words(said, known)[0] if plain else words) - {node.name})


# JavaScript and TypeScript, by their words and brackets: what is not understood belongs to the whole file, and counts for everybody.

OF_A_SCRIPT = {*"""Array BigInt Boolean Date Error Event FormData Headers Infinity Intl JSON Map Math NaN Number Object Promise Proxy Reflect RegExp
    Request Response Set String Symbol URL URLSearchParams WeakMap WeakSet alert atob btoa clearInterval clearTimeout confirm console crypto document fetch history isFinite
    isNaN localStorage location navigator parseFloat parseInt process prompt queueMicrotask require sessionStorage setInterval setTimeout structuredClone window""".split()}
VALUES, TYPES, HOLDS, SPACES = {"const", "let", "var", "using"}, {"interface", "type"}, {"function", "class", "enum"}, {"namespace", "module"}
BEFORE = {"async", "abstract", "declare"}
OF_A_CLASS = {"public", "private", "protected", "static", "readonly", "async", "get", "set", "override", "accessor", "declare"}
ENDS = {"return", "break", "continue", "throw", "yield"}
JOINS = {"instanceof", "in", "of", "as", "is", "satisfies", "extends", "implements", "from", "else", "catch", "finally"}
# Something has to come after these. `type`, `get` or `from` can be the name of a value too, and then the line ends there.
WAITS = {*VALUES, *HOLDS, "instanceof", "in", "extends", "implements", "else", "export", "default", "import", "new", "typeof", "await", "keyof", "case", "do", "void", "delete"}
CLOSES = {"(": ")", "[": "]", "{": "}"}
END = ("op", ";")


def _depth(part):
    return 0 if part[0] != "op" else 1 if part[1] in CLOSES else -1 if part[1] in CLOSES.values() else 0


def _word(parts):
    """The word that these end with, when it is of the language and not what an object has: `http.delete`."""
    return parts[-1][1] if parts and parts[-1][0] == "word" and parts[-2:-1] not in ([("op", ".")], [("op", "?.")]) else ""


def _goes_on(now, kind, text):
    """Whether what starts a line is of the statement that is before it, that has no semicolon."""
    return (kind == "op" and text not in "@!~#" or kind == "word" and text in JOINS or _word(now) in WAITS and now[-2:] != [("word", "as"), ("word", "const")]
            or now[-1][0] == "op" and now[-1][1] not in ")]}>!"
            or now[0] == ("op", "@") and now.count(("word", "class")) == 0)


def _statements(parts):
    """The statements of a script, or what a class has, one by one. Only what is inside of brackets keeps its ends of line."""
    found, now, depth, column, line = [], [], 0, 0, None
    for part in parts:
        if part[0] == "line":
            line = part[1]
            if depth:
                now.append(part)
            continue
        if part == END and not depth or now and not depth and line is not None and line <= column and not _goes_on(now, *part):
            found.append(now)
            now = []
        if not now:
            column = column if line is None else line
        line, depth = None, max(0, depth + _depth(part))
        if depth or part != END:
            now.append(part)
    return [its for its in (*found, now) if its]


def _plain(parts):
    """These parts without the ends of line, nor the semicolons and the commas that only a formatter puts."""
    found, opened, apart, asks = [], [], False, False
    for kind, text in parts:
        last = found[-1] if found else END
        if kind == "line" or (kind, text) == END:
            # It says nothing more, it is of a `for`, or it is all that is done `if (…) ;`.
            if _word(found) in ENDS or kind == "op" and (opened and opened[-1][0] == "(" or asks and last[1] == ")" or _word(found) == "else"):
                found.append(END)
            apart = apart or kind == "op"
            continue
        if apart and last != END and (kind == "text" and text[:1] == "`" or kind == "op" and text in "([+-/*"):
            found.append(END)  # without it, this would go on from what is before
        apart = False
        if kind == "op" and text in CLOSES:
            word = _word(found)
            opened.append((text, word in ("if", "for") or word == "while" and found[-2:-1] != [("op", "}")]))  # not the end of a `do`
        elif kind == "op" and text in CLOSES.values():
            asks = opened.pop()[1] if opened else False
            if last == ("op", ","):
                found.pop()
        found.append((kind, text))
    return found


def _type(parts, at, ends):
    """Where the type that is written here ends: at one of ``ends``, or None when it is not sure."""
    depth = 0
    for n in range(at, len(parts)):
        text = parts[n][1] if parts[n][0] == "op" else ""
        if not depth and text in ends and not (text == "{" and parts[n - 1][1] in (":", "|", "&")):
            return n
        depth += _depth(parts[n]) + (text == "<") - (text == ">")
        if depth < 0 or text == ";":
            return None
    return None


def _untyped(parts):
    """These parts without the types of what a function takes and gives back, that are gone when the program runs. Only where nothing else can
    be written like that: what declares a function or a method, and what is before an arrow."""
    if ("op", ":") not in parts:
        return parts
    gone, opened, first = set(), [], parts.index(("op", "(")) if ("op", "(") in parts else 0
    declares = ("word", "function") in parts[:min(first, 4)] or first and {kind for kind, _ in parts[:first]} == {"word"} and parts[first - 1] != ("word", "async")
    for n, part in enumerate(parts):
        if _depth(part) > 0:
            opened.append(n)
        elif _depth(part) < 0 and opened and parts[start := opened.pop()] == ("op", "("):
            head, until = declares and start == first, n + 1
            if parts[until:until + 1] == [("op", ":")]:
                until = _type(parts, until + 1, ("{",) if head else ("=>",))
            arrow = until is not None and parts[until:until + 1] == [("op", "=>")] and (not start or parts[start - 1][1] in ("=", "(", ",", ":", "=>", "{", "[", "return", "async", "default"))
            if until is None or not (head or arrow):
                continue
            gone.update(range(n + 1, until))
            at = start + 1
            while at < n:  # each thing that it takes, until its comma
                named = at + (parts[at] == ("op", "..."))
                after = named + 1 if parts[named][0] == "word" else _inner(parts, named)[1] + 1 if _depth(parts[named]) > 0 else n
                colon = after + (parts[after] == ("op", "?"))
                end = _type(parts, colon + 1, ("=", ",", ")")) if parts[colon] == ("op", ":") else after
                if end is None:
                    break
                gone.update(range(after, end))
                while end < n and parts[end] != ("op", ","):  # what it is when nobody gives it
                    end = _inner(parts, end)[1] + 1 if _depth(parts[end]) > 0 else end + 1
                at = end + 1
            if arrow and [kind for m, (kind, _) in enumerate(parts[start + 1:n], start + 1) if m not in gone] == ["word"]:
                gone |= {start, n}  # `(x) =>` is `x =>`
    return [part for n, part in enumerate(parts) if n not in gone] if gone else parts


def _inner(parts, at):
    """What is between the bracket that opens here and the one that closes it, and where that one is."""
    depth = 0
    for n in range(at, len(parts)):
        depth += _depth(parts[n])
        if not depth:
            return parts[at + 1:n], n
    return parts[at + 1:], len(parts)


def _listed(parts):
    """These parts, in the groups that the commas between them make."""
    found, depth = [[]], 0
    for part in parts:
        depth += _depth(part)
        if part == ("op", ",") and not depth:
            found.append([])
        else:
            found[-1].append(part)
    return [its for its in found if its]


def _spelled(parts):
    """One text for a piece of script, whatever quotes it has."""
    return "\0".join(kind[0] + (re.sub(r"(?s)\\(.)", lambda mark: mark[mark[1] in "'\""], text) if kind == "text" else text) for kind, text in parts)


def _mentioned(parts):
    """The names that a piece of script uses. What follows a dot is of another thing, and what has a colon after it is only called so. What
    is between two quotes of a page is read as a text, and it can take something from the program: `"{price(one)}"`."""
    found = set()
    for text in (text for kind, text in parts if kind == "text" and (text[:1] == "`" or "{" in text or "}" in text)):
        opens, closes = text.find("{"), text.rfind("}")
        found.update(WORD.findall(text if text[:1] == "`" or closes < opens and closes >= 0 else text[max(opens, 0):closes if closes >= 0 else None]))
    for n, (kind, text) in enumerate(parts):
        before, after = parts[n - 1][1] if n else "", parts[n + 1][1] if n + 1 < len(parts) else ""
        if kind == "word" and before not in (".", "?.") and not (after == ":" and before in ("{", ",", "(")):
            found.add(text)
    return found


def _script(path, text):
    found = _Names()
    for raw in _statements(tokens(path, text, exact=True)):
        if not _between_files(found, _plain(raw)):
            _declared(found, raw)
    found.alone -= {name[len(GIVES):] for name in found.said if name.startswith(GIVES)}.union(*found.uses.values())
    return found


LOOKS = re.compile(r"^[ \t]*<style\b.*?</style>", re.M | re.S | re.I)
SCRIPTS = re.compile(r"<script\b[^>]*>(.*?)</script>|\A\s*---\n(.*?)^---", re.M | re.S | re.I)


def _page(path, text):
    """A page of another language is one thing, without its look and its comments. What its scripts import is read as in any other."""
    found, text = _Names(), LOOKS.sub("", text)
    for its in SCRIPTS.findall(text):
        for raw in _statements(tokens("its.ts", "".join(its), exact=True)):
            _between_files(found, _plain(raw))
    found.said, found.uses = {}, {}
    found.put(LOADS, _spelled(_plain(tokens(path, text, exact=True))))
    return found


def _between_files(found, parts):
    """`import … from "x"`, `export … from "x"` and `export { … }`: whether it is one of these."""
    gives, kinds = parts[0] == ("word", "export"), [kind for kind, _ in parts]
    if parts[0] not in (("word", "import"), ("word", "export")) or len(parts) < 3:
        return False
    only = parts[1] == ("word", "type") and parts[2][1] not in ("from", ",", "=") and ("op", "=") not in parts[:4]
    until = next((n for n in range(len(parts) - 1) if parts[n] == ("word", "from") and kinds[n + 1] == "text"), None)
    source = None if until is None else parts[until + 1][1]
    if kinds[1] == "text" or (gives and parts[1 + only] not in (("op", "{"), ("op", STAR)) if gives or source else True):
        return False
    clause, taken = parts[1 + only:until], []
    if ("op", "{") in clause:
        for its in _listed(_inner(clause, clause.index(("op", "{")))[0]):
            its, apart = (its[1:], True) if its[0][1] == "type" and len(its) > 1 else (its, False)
            taken.append((its[0][1], its[-1][1], only or apart))
        clause = clause[:clause.index(("op", "{"))]
    for its in _listed(clause):  # `a`, `* as a` or `*`
        taken.append((STAR if its[0][1] == STAR else "default", its[-1][1], only))
    for what, name, apart in taken:
        if source is None:
            if what != name:
                found.put(name, what, {what})
        else:
            found.take(source, None if what == STAR else what)
            name = STAR + source if name == STAR else name
            found.put(name, f"{source}#{what}", only_type=apart)
        if gives:
            found.put(GIVES + name, "", only_type=apart)
    return True


def _declared(found, raw):
    """What a statement gives a name to. Any other is of the whole file."""
    parts = _untyped(_plain(raw))
    gives = parts[0] == ("word", "export") and parts[1:2] != [("op", "=")]
    default = gives and parts[1:2] == [("word", "default")]
    raw, parts = raw[gives + default:], parts[gives + default:]
    at = next((n for n, part in enumerate(parts) if part == ("word", "class")), 0) if parts[:1] == [("op", "@")] else 0
    while parts[at:at + 1] and parts[at][1] in BEFORE:
        at += 1
    before = parts[:at]
    only = ("word", "declare") in before
    kind, what = parts[at] if parts[at:] else ("", "")
    after = parts[at + 1] if parts[at + 1:] else ("", "")

    def put(name, its, *, taken=True, only_type=False):
        found.put(name, _spelled(its), _mentioned(its) - {name}, only_type=only_type)
        if taken and name != "default":
            found.put(GIVES + name, "", only_type=only_type)

    if kind != "word":
        what = ""
    if only and after[0] != "word":  # `declare module "x"`, `declare global`
        put("declare", parts, taken=False, only_type=True)
    elif what in VALUES and after != ("word", "enum"):
        every = []
        for its in _listed(parts[at + 1:]):
            names = [its[0][1]] if its[0][0] == "word" and (len(its) == 1 or its[1][1] in ("=", ":", "!")) else []
            every += (names := [text for word, text in _inner(its, 0)[0] if word == "word"] if its[0][1] in ("{", "[") else names)
            found.acts |= {*names} if ("op", "(") in its else set()
            found.alone |= {*names} if _runs(its) else set()
        # Some of the commas can be of its types: each name has the whole statement, that is kept once.
        said, whole = _spelled(parts), f"_{what} {every[0]}" if every[1:] else ""
        if whole:
            found.put(whole, said, _mentioned(parts), only_type=only)
            said = hash_of(said)
        for name in every:
            found.put(name, said, {whole} if whole else _mentioned(parts) - {name}, only_type=only)
            if gives:
                found.put(GIVES + name, "", only_type=only)
    elif what in HOLDS | VALUES or what in TYPES | SPACES and after[0] == "word":
        while after in (("word", "enum"), ("op", "*")):
            at += 1
            after = parts[at + 1] if parts[at + 1:] else ("", "")
        name = after[1] if after[0] == "word" and after[1] not in ("extends", "implements") else "default"
        if what == "class":
            parts = _plain(_without_members(raw, lambda part, its: put(f"{name}.{part}", _untyped(_plain(its)), taken=False)))
        put(name, parts, taken=gives and not default, only_type=only or what in TYPES)
        found.alone |= {name} if before[:1] == [("op", "@")] and ("word", "export") not in before else set()
        if default and name != "default":
            found.put("default", name, {name})
    elif default:
        put("default", parts)
    elif not _common(found, parts, put):
        put(LOADS, parts, taken=False)


def _runs(its):
    """Whether what a name is given is what a call gives back, and not a function."""
    depth, calls = 0, False
    for n, part in enumerate(its):
        if not depth and part in (("op", "=>"), ("word", "function")):
            return False
        calls = calls or not depth and part == ("op", "(") and n > 0 and (its[n - 1][0] == "word" or its[n - 1][1] in ")]>")
        depth += _depth(part)
    return calls


def _without_members(raw, put):
    """A class without each thing that it has, that is ``put`` apart, when it is made of no other: see _class()."""
    opens = next((n for n, part in enumerate(raw) if part == ("op", "{")), len(raw))
    if ("word", "extends") in raw[:opens] or ("op", "@") in raw or any(raw[n:n + 2] == [("word", "this"), ("op", "[")] for n in range(len(raw))):
        return raw
    inside, closes = _inner(raw, opens)
    rest = []
    for its in _statements(inside):
        name = next((text for kind, text in its if kind != "op" and text not in OF_A_CLASS), "constructor")
        if name == "constructor" or its[0] == ("op", "[") or its[1:2] == [("op", "{")]:
            rest += its
        else:
            put(name, its)
    return [*raw[:opens + 1], *rest, *raw[closes:]]


def _common(found, parts, put):
    """`exports.a = …` and `module.exports = { a, b: … }`: whether it is one of these."""
    said = [text for _, text in parts[:6]]
    said = said[2:] if said[:2] == ["module", "."] else said
    at = len(parts[:6]) - len(said)
    if said[:2] == ["exports", "."] and said[3:4] == ["="]:
        put(said[2], parts[at + 4:])
        return True
    if said[:3] != ["exports", "=", "{"]:
        return False
    its = _listed(_inner(parts, at + 2)[0])
    if any(one[0][0] == "op" or len(one) > 1 and one[1] != ("op", ":") for one in its):
        return False
    for one in its:
        if one[2:]:
            put(one[0][1], one[2:])
        else:
            found.put(GIVES + one[0][1], "")
    return True
