"""Static extraction only. Never import or execute candidate modules."""

from __future__ import annotations

import ast
import re
from bisect import bisect_left, insort
from collections import ChainMap, Counter, defaultdict
from pathlib import Path

from .. import frontmatter
from ..delivery import parse_spec
from ..trust import digest
from . import openapi
from .graph import CODE, TEXT, Graph
from .modules import OUTSIDE
from .reader import SCRIPT
from .takes import of_python, of_script
from .memory import validate
from .workspace import Workspace, decode, require


DEFINITIONS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _written(node):
    """(name, what it is: `module` or `module#name`) for each name an import statement binds."""
    module = "." * node.level + (node.module or "") + "#" if isinstance(node, ast.ImportFrom) else ""
    return [(alias.asname or alias.name, module + alias.name.replace("*", "")) for alias in node.names]


def _running(call):
    """What a call to import_module() imports, with * in the place of what is only known while it runs."""
    def said(node):
        if isinstance(node, ast.JoinedStr):
            return "".join(map(said, node.values))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return said(node.left) + said(node.right)
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" not in node.value else "*"

    text, package = said(call.args[0]), [ast.unparse(node) for node in (*call.args[1:2], *(k.value for k in call.keywords if k.arg == "package"))]
    return text if text and (text[0] != "." or package in (["__package__"], ["__name__"])) else "*"


def _own(meant, scope):
    """The names a scope imports for itself, not those of the functions and classes inside it. A name it also binds
    some other way, or imports from two places, is None: nothing sure. A module's own definitions stay sure."""
    names, bound, pending = {}, set(), list(ast.iter_child_nodes(scope))
    for node in pending:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for name, spec in _written(node):
                target = meant(spec)
                names[name] = target if names.get(name, target) == target else None
        elif isinstance(node, DEFINITIONS):
            bound.add(node.name)
        elif isinstance(node, ast.Lambda):  # what it binds stays inside, and so do a comprehension's variables
            pending += [value for value in (*node.args.defaults, *node.args.kw_defaults) if value]
        else:
            if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                bound.add(node.id)
            elif isinstance(node, (ast.arg, ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
                bound.add(getattr(node, "arg", None) or getattr(node, "name", None) or getattr(node, "rest", None))
            pending += [node.iter, *node.ifs] if isinstance(node, ast.comprehension) else ast.iter_child_nodes(node)
    return {**names, **dict.fromkeys(bound & names.keys() if isinstance(scope, ast.Module) else bound)}


def python(graph: Graph, owner: str, path: Path, text: str, revision: str):
    tree = ast.parse(text, filename=str(path))
    prefix = owner.split(":", 2)[1]
    declared = {n.name for n in tree.body if isinstance(n, DEFINITIONS)}

    def meant(spec):
        target = graph.modules.meant(owner, spec)[0]
        return None if target.startswith(OUTSIDE) else target

    imports = _own(meant, tree)
    found, shared, written, given = {}, set(), [], []
    # An import anywhere uses a file.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            shared.update(node.names)  # rebound from another scope
        specs = ()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            written += (its := _written(node))
            specs = [spec for _, spec in its]
            given += [(name, spec, spec.partition("#")[2] or "*") for name, spec in its if "#" in spec]
        elif isinstance(node, ast.Call) and node.args and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("import_module", "__import__"):
            specs = [_running(node)]
            written += [("", spec) for spec in specs]
        for spec in specs:
            graph.imports(owner, spec, f"ast:{node.lineno}", revision, 0.8)
    if given:  # a name that a module imports can be imported from it
        graph.names(owner, [], given)
    for spec, its in of_python(text, tree, written, lambda spec: graph.modules.meant(owner, spec)).items():
        graph.takes(spec, its)

    imports.update(dict.fromkeys(shared))

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            # What the code here sees, and what a function defined here does: it never sees a class body's names.
            self.names, self.local, self.free = [], ChainMap(), ChainMap()

        def key(self):
            return owner + ("#" + ".".join(self.names) if self.names else "")

        def define(self, node):
            parent, here, free = self.key(), self.local, self.free
            self.names.append(node.name)
            key = self.key()
            found.setdefault(key, (".".join(self.names), []))[1].append(node)
            graph.edge(owner, parent, key, "defines", f"ast:{node.lineno}", revision)
            # What a function binds holds only there; a class body is left in doubt.
            own, klass = _own(meant, node), isinstance(node, ast.ClassDef)
            body = free.new_child(dict.fromkeys(own) if klass else own)
            self.free = free if klass else body
            for child in ast.iter_child_nodes(node):  # decorators and defaults are read outside the body
                self.local = body if isinstance(child, ast.stmt) else here
                self.visit(child)
            self.names.pop()
            self.local, self.free = here, free

        visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = define

        def visit_Lambda(self, node):
            """Its parameters, or the loop variables of a comprehension, hold only inside it."""
            here, parts = self.local, getattr(node, "generators", None) or [node]
            self.local = here.new_child({name: None for part in parts for name in _own(meant, part)})
            self.generic_visit(node)
            self.local = here

        visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_Lambda

        def meant(self, name):
            if name in self.local:
                return self.local[name]
            if name in imports:
                return imports[name]
            return owner + "#" + name if name in declared else None

        def visit_Call(self, node):
            func = node.func
            target = None
            if isinstance(func, ast.Name):
                target = self.meant(func.id)
            elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                name = func.value.id
                imported = self.local.get(name, imports.get(name))
                if imported:
                    target = imported + ("." if "#" in imported else "#") + func.attr
                elif name in ("self", "cls") and len(self.names) > 1:
                    target = owner + "#" + ".".join([*self.names[:-1], func.attr])
            if target:
                graph.edge(owner, self.key(), target, "calls", f"ast:{node.lineno}", revision, 0.7)
                if self.names and self.names[-1].startswith("test_"):
                    graph.edge(owner, target, self.key(), "tested-by", f"ast:{node.lineno}", revision, 0.7)
            self.generic_visit(node)

    Visitor().visit(tree)
    for key, (title, nodes) in found.items():
        # The one that runs is the last; an @overload only declares a signature.
        real = [n for n in nodes if not any(getattr(d, "id", getattr(d, "attr", "")) == "overload" for d in n.decorator_list)]
        node = (real or nodes)[-1]
        kind = "class" if isinstance(node, ast.ClassDef) else "test" if node.name.startswith("test_") else "function"
        graph.node(owner, key, kind, title, body=(ast.get_docstring(node) or "")[:512], scope=f"repo:{prefix}",
                   payload={**_span(node.lineno, node.end_lineno, [n.lineno for n in nodes if n is not node], node.col_offset), "held": digest(ast.dump(node).encode())})


JS_KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "typeof", "new", "await",
               "import", "require", "super", "constructor", "class", "with", "do", "else", "in", "of", "void"}


# What is between quotes or is a regular expression: what looks like a comment or an import inside of it is none.
PATTERN = r"/(?:(?<=[(,=:\[!&|?{;]/)|(?<=[(,=:\[!&|?{;] /)|(?<=return /))(?![*/])(?:[^\\/\[\n]|\\.|\[(?:[^\]\\\n]|\\.){0,200}+\]){1,1000}+/"
COMMENT = re.compile(rf"{TEXT}|{PATTERN}|//[^\n]*+|/\*(?:[^*]++|\*(?!/))*+(?:\*/)?", re.DOTALL)
# `import ... from`, `export ... from` and `import`, or a call, and then what it imports. Three dots before it are no member of anything.
IMPORT = re.compile(
    r"""(?<![\w$])(?<!(?<!\.\.)\.)(?:(?:import|export)\b(?P<clause>(?:[\s{},*]++|(?!(?:import|export)\b)[\w$]++)*+)(?=["'])"""
    r"""|(?:import|require|(?:vi|jest)\.(?:import|require)Actual|(?P<glob>import\.meta\.glob(?:Eager)?|require\.context)(?:<[^'"`;]{0,200}?>(?=\s*+\())?)\s*+(?P<call>\()\s*+)"""
    rf"(?P<said>{TEXT})?+|{TEXT}", re.DOTALL)


# What a script takes from each file, and what it hands on. What one of these begins to read, it reads once, whatever comes after.
TAKES = re.compile(r"""import\s((?:[^;'"\s]++|\s++(?!from\b\s*+['"]))*+)(?:\s++from\s++['"](\.[^'"\n]+|[^'"\s]+)['"])?+""")
REQUIRES = re.compile(r"""(?:const|let|var|import(?:\s+type)?)\s+(\{[^{}]*+\}|[\w$]+)\s*=\s*(?:await\s+)?(?:require|import)\(\s*['"](\.[^'"\n]+|[^'"\s]+)['"]\s*\)(?:\.([\w$]+))?""")
GIVES = re.compile(r"""export\b\s*+(?:type\s*+(?=[{*]))?+(?:\{([^{}]*+)\}|(\*)(?:\s*+as\s++([\w$]++))?+)(?:\s*+from\s*+['"](\.[^'"\n]++|[^'"\s]++)['"])?+""")
DEFINES = re.compile(r"""export\s++(default\s++)?+(?:(?:declare|abstract|async)\s++)*+(?:(?:const\s++enum|const|let|var|class|interface|type|enum|namespace|module|function)\b
                     \s*+\*?\s*+([\w$]++|\{[^{}]*+\}|\[[^\[\]]*+\])|([^\n;{]*+))""", re.VERBOSE)
WHOLE = re.compile(r"""(?:\bexports(?:\.([\w$]++))?+\s*+=\s*+|\.\.\.)require\(\s*+['"](\.[^'"\n]++|[^'"\s]++)""")
# `const ui = { Card }`, `export default memo(Card)` or `Menu.Item = Item`, up to the next line that starts with a letter: what is handed on can
# have inside what comes from another file. A function has nothing inside: what it writes, it uses.
MAKES = re.compile(r"""(?m)^(?:export\s++default\b|(?:export\s++)?+(?:const|let|var)\s++([\w$]++)[^=\n]*+=(?!>)|([\w$]++)(?:\.[\w$]++)++\s*+=(?!=))
                   (?!.*(?:=>|\b(?:function|class)\b))(.*+(?:\n(?![\w$]).*+)*+)""", re.VERBOSE)


def _pieces(said):
    """[(name, what it is called from there on)] of a list between braces: `a`, `a as b`, `type a` or, of a require, `a: b`."""
    found = []
    for piece in said.split(","):
        words = re.findall(r"[\w$]+", piece.partition("=")[0])
        words = words[1:] if words[:1] == ["type"] and words[1:2] not in ([], ["as"]) else words
        found += [("*" if "..." in piece else words[0], words[-1])] if words else []
    return found


def _names(code, specs):
    """([what a script takes: (from where, its name there, its name here)], [what it hands on: (its name for others, from where, its name there)]).
    * is all of it, and *Card something with Card inside. From where is empty for what is of the script itself, and its name for others when nobody
    can tell which ones they are. ``specs``: {where it is written: what is imported}"""
    taken, own, given, read = [], [], [], set()  # own: (its name for others, its name here)
    for found in TAKES.finditer(code):
        clause, spec = found.groups()
        if spec:
            read.add(found.start(2))
            outside, _, inside = re.sub(r"^type\b\s*+(?=[\w$*{])", "", clause).partition("{")
            taken += [(spec, "*" if name[0][0] == "*" else "default", name[-1]) for name in map(str.split, outside.split(",")) if name]
            taken += [(spec, *pair) for pair in _pieces(inside)]
    for found in REQUIRES.finditer(code) if "require(" in code or "import(" in code else ():
        what, spec, member = found.groups()
        read.add(found.start(2))
        taken += [(spec, *pair) for pair in _pieces(what)] if what[0] == "{" else [(spec, member or "*", what)]
    here = {name: (spec, its) for spec, its, name in taken}
    for found in GIVES.finditer(code):
        inside, star, name, spec = found.groups()
        read.add(found.start(4))
        if star or spec:
            given += [(name or "*", spec, "*")] if star else [(other, spec, its) for its, other in _pieces(inside)]
        else:
            own += [(other, its) for its, other in _pieces(inside)]
    for default, name, said in DEFINES.findall(code):
        words = re.findall(r"[\w$]+", name or said)
        if default or said[:1] == "=":  # `memo(Card)` is still what this file calls Card; what it makes of something of another file is another thing
            alone = (name or said).strip("= \t\r")
            own += [("default", word) for word in words if word == alone or word not in here] or [("default", "")]
        elif name:
            own += [(word, word) for word in words]
    makes = {}
    for const, whole, said in MAKES.findall(code) if own and here else ():
        makes.setdefault(const or whole or "default", set()).update(here.keys() & re.findall(r"[\w$]++", said))
    for other, its in own:
        given += [(other, *here.get(its, ("", its))), *((other, here[name][0], "*" + here[name][1].strip("*")) for name in sorted({*makes.get(its, ()), *makes.get(other, ())} - {its}))]
    common = not given and re.search(r"exports\b", code)
    if common:
        given = [("", "", ""), *((found[1] or "*", found[2], "*") for found in WHOLE.finditer(code))]
        read.update(found.start(2) for found in WHOLE.finditer(code))
    taken += dict.fromkeys((spec, "*", "") for at, spec in specs.items() if spec and at not in read)
    return taken, given + [("" if its == "*" else name, spec, its) for spec, its, name in taken if common]


def script_imports(graph: Graph, owner: str, path: Path, text: str, revision: str):
    """Link a script, or the page that has one, to what it imports. Returns its text without comments and regular expressions, with every
    line where it was, and what it takes, as _names() says."""
    def bare(found):
        said = found[0]
        open_ = said[:2] == "/*" and (len(said) < 4 or said[-2:] != "*/")  # one that never ends is no comment
        return said if said[0] != "/" or open_ else re.sub(r"[^\n]", " ", said)

    code = COMMENT.sub(bare, text)
    line, at, specs = 1, 0, {}
    for found in IMPORT.finditer(code):
        clause, glob, called, said = found.group("clause", "glob", "call", "said")
        if said and not called and (clause := clause.rstrip()) and not (clause.endswith("from") and re.match(r"[^\w$]", clause[-5:])):
            continue  # a text of an export, or of a page
        if said:  # with something else after it, as in "./a/" + name, that is only how it starts
            whole = not called or re.compile(r"\s*+[,)]").match(code, found.end())
            spec = re.sub(r"\$\{[^}]*+\}", "*", said[1:-1]) + "*" * (not whole)
        elif not called or not glob and re.compile(r"[^()]*+\)\s*+[:{]").match(code, found.end()):
            continue  # a text that is not what an import says, or a method with that name
        else:
            spec = "*"
        if glob and spec[:1] != ".":  # from the root of the project, or several at once
            spec = "*"
        elif glob == "require.context":  # a folder, with what is in it
            spec = spec.rstrip("/") + "/**/*"
        start = found.start("said") if said else found.start()
        line, at = line + code.count("\n", at, start), start
        if spec and "\n" not in spec and (spec[0] == "." or spec.split() == [spec]):  # with a space it is a text of the page
            graph.imports(owner, spec, f"js-pattern:{line}", revision, 0.65)
            specs[start + 1] = spec if called or clause else ""  # `import './a'` takes nothing
            if not graph.modules.meant(owner, spec)[0].startswith(OUTSIDE):
                graph.takes(spec, "*" if called else of_script(code, found[0][:found.start("said") - found.start()]))
    taken, given = _names(code, specs)
    if specs or given:
        graph.names(owner, taken, given)
    return code, taken


def javascript(graph: Graph, owner: str, path: Path, text: str, revision: str):
    """Approximate JS/TS declarations, imports and the calls they make possible.

    Patterns, not a parser: TypeScript overloads can repeat a name, and a call is recorded only when
    its name is declared in the file or bound by an import. Calls are inferred relations
    (confidence 0.6): never presented as proven dependencies."""
    lines, breaks = text.split("\n"), [found.start() for found in re.finditer("\n", text)]

    def line_of(at):
        return bisect_left(breaks, at) + 1

    symbols = defaultdict(list)
    for match in re.finditer(
        r"(?m)^([ \t]*)(?:export\s+)?(?:default\s+)?(?:async\s+)?"
        r"(class|interface|function|const)\s+([\w$]+)",
        text,
    ):
        symbols[match[3]].append((len(match[1]), line_of(match.start(2)), match[2]))
    ends = _closes(lines, {line for declared in symbols.values() for _, line, _ in declared})
    for name, declared in symbols.items():
        # The outermost one; of several, the last: the implementation after its overloads.
        indent, line, kind = min(reversed(declared), key=lambda found: found[0])
        graph.node(owner, owner + "#" + name, kind, name, scope="repo:" + owner.split(":")[1],
                   payload=_span(line, ends[line], [n for _, n, _ in declared if n != line], indent))
        graph.edge(owner, owner, owner + "#" + name, "defines", "js-pattern", revision, 0.65)

    code, taken = script_imports(graph, owner, path, text, revision)
    named, namespaces = {}, {}
    for spec, its, name in taken:
        target = graph.modules.meant(owner, spec)[0]
        if name and not target.startswith(OUTSIDE):
            if its in ("*", "default"):
                namespaces[name] = target
            else:
                named[name] = target + "#" + its
    # A name that is imported, from anywhere, is not the file's own: a local of that name is another thing.
    imported = {name for clause in re.findall(
        r"""\bimport\s((?:(?!\bimport\s|\sfrom\b)[^;'"])*+)(?=\sfrom\b)|(?:const|let|var)\s+(\{[^{}]*+\}|[\w$]+)\s*=\s*(?:await\s+)?(?:require|import)\(""",
        text) for name in re.findall(r"[\w$]+", " ".join(clause))}
    seen = set()
    for match in re.finditer(r"(?<![\w$.])([A-Za-z_$][\w$]*)(?:\.([A-Za-z_$][\w$]*))?\s*\(", text):
        first, member = match.groups()
        before = text[max(0, match.start() - 12):match.start()]
        if first in JS_KEYWORDS or re.search(r"(?:function|class)\s+$", before):
            continue
        if member:
            target = namespaces[first] + "#" + member if first in namespaces else None
        else:
            target = named.get(first) if first not in symbols else None if first in imported else owner + "#" + first
        if target and target not in seen and target != owner:
            seen.add(target)
            graph.edge(owner, owner, target, "calls", f"js-pattern:{line_of(match.start())}", revision, 0.6)


def _span(line, end, also, indent):
    """Where a definition is. ``inside``: of something else, or of an `if`, so the rest of its file may mean another thing by that name."""
    return {"line": line, "end": end, **({"also": also} if also else {}), **({"inside": True} if indent else {})}


def _closes(lines, starts):
    """The last line of each declaration that starts at these lines, judged by indentation, all in one pass."""
    ticked = max((number for number, line in enumerate(lines, 1) if line.count("`") % 2), default=0)
    ends, opened, waiting = {}, [], []  # declarations still open, and the one inside its own template
    for number, line in enumerate(lines, 1):
        bare = line.strip()
        if waiting and line.count("`") % 2:  # the template ends: from here on indentation counts
            insort(opened, waiting.pop())
        indent, closer = len(line) - len(line.lstrip()), bare.startswith(("}", ")", "]", "`"))
        if bare not in ("", "{") and not (closer and bare.endswith(("{", "(", "["))):
            while opened and opened[-1][0] >= indent:
                ends[opened.pop()[1]] = number if closer else number - 1
        if number in starts:
            # Only a template the first line opens skips indentation: better a range that ends early than hides uses.
            templated = number < ticked and re.match(r"""[^'"/`]*[=(:,+\[>?]\s*[\w$.]*`[^`]*$""", line)
            if bare.endswith(";") and not templated:
                ends[number] = number
            else:
                insort(waiting if templated else opened, (indent, number))
    return {start: ends.get(start, len(lines)) for start in starts}


def openapi_document(graph: Graph, owner: str, path: Path, text: str, revision: str):
    """OpenAPI operations as graph nodes the file provides. Other JSON and YAML files are left alone.
    What could not be read is kept on a document node, so coverage is never overstated."""
    parsed = openapi.read(path.name, text.encode("utf-8"))
    scope = "repo:" + owner.split(":")[1]
    graph.node(owner, owner + "#openapi", "contract-document", path.as_posix(),
               body=f"OpenAPI {parsed['version'] or 'unknown'}" + "".join("\n" + g for g in parsed["gaps"]),
               scope=scope, payload={"version": parsed["version"], "gaps": parsed["gaps"],
                                     "read": parsed["operations"] is not None})
    graph.edge(owner, owner, owner + "#openapi", "defines", "openapi", revision)
    written = {word.rstrip(":," if word[0] == "/" else ":,}]"): number  # each word's first line: read backwards
               for number, row in reversed([*enumerate(text.split("\n"), 1)])
               for word in re.findall(r"""[^\s"']++""", row)}
    for key, signature in (parsed["operations"] or {}).items():
        node = owner + "#op:" + key
        # Where its ID, or else its path, is first written: as a word, or in any other way.
        name = key.partition(" ")[2] if " /" in key else key
        line = written.get(name) or name in text and text.count("\n", 0, text.index(name)) + 1
        graph.node(owner, node, "operation", key, body=signature, scope=scope,
                   payload={"line": line, "end": line} if line else None)
        graph.edge(owner, owner, node, "provides", "openapi", revision, 0.9)


EXTRACTORS = {
    ".py": python,
    **{s: script_imports for s in SCRIPT},  # of a page, only what its script imports
    **{s: javascript for s in CODE if s != ".py"},
    **{s: openapi_document for s in (".json", ".yaml", ".yml")},
}


def knowledge(graph: Graph, ws: Workspace, owner: str, path: Path, text: str, revision: str):
    repo = owner.split(":")[1]
    if path.parts[:2] == (".atipspec", "memory"):
        require(repo == ws.config["knowledge"], "Memory must live in the knowledge repository")
        entity = decode(text)
        validate(entity, ws)
        require(path.name == entity["id"] + ".json", f"Memory filename must match its ID {entity['id']}")
        key = "mem:" + entity["id"]
        graph.node(
            owner,
            key,
            entity["kind"],
            entity["id"],
            state=entity["state"],
            scope=entity["scope"],
            body=entity["text"] + ("\n" + entity["reason"] if "reason" in entity else ""),
            payload=entity,
        )
        for link in entity.get("links", []):
            graph.edge(owner, key, link["to"], link["type"], "declared", revision, 0.9)
        if entity["kind"] == "contract":
            provider = entity["provider"]
            graph.edge(owner, key, "repo:" + provider, "provided-by", "contract", revision, 0.9)
            for consumer in entity["requires"]:
                graph.edge(owner, "repo:" + consumer, key, "uses", "contract", revision, 0.9)
            if "source" in entity:
                graph.edge(
                    owner, key, f"file:{provider}:{entity['source']}", "implementation", "contract", revision, 0.9
                )
        return
    # Keep the guided gate authoritative. A Markdown status alone never authenticates approval.
    meta, body = frontmatter.split(text.removeprefix("\ufeff") if path.parent.name == "decisions" else text)  # as decisions.read
    key = f"legacy:{repo}:{path.parent.name}:{path.stem}"
    state = {"proposed": "proposed", "draft": "proposed", "rejected": "discarded", "superseded": "superseded",
             "retired": "superseded"}.get(
        str(meta.get("status")), "observed"
    )
    kind = {"decisions": "decision", "specs": "specification"}.get(
        path.parent.name, "contract" if path.name == "contract.md" else "product"
    )
    page = kind == "specification"
    if page:
        from .specs import CRITERION, linked, mark_of
    graph.node(owner, key, kind, str(meta.get("title", path.stem)), body=body, state=state, scope="repo:" + repo,
               payload={"asks": mark_of(text, path.as_posix())} if page else None)
    if page:
        spec = parse_spec(text)
        graph.repeated += [key for key, times in Counter(c.id for c in spec.criteria).items() if times > 1]
        for requirement in spec.requirements:
            ref = key + "#" + requirement.id
            graph.node(
                owner,
                ref,
                "requirement",
                requirement.title,
                body="\n".join(requirement.body),
                scope="repo:" + repo,
                state="superseded" if requirement.remove else state,
            )
            graph.edge(owner, key, ref, "defines", "guided-spec", revision)
            for criterion in requirement.criteria:
                for relation, names in (("tested-by", criterion.tests), ("implemented-by", criterion.code)):
                    for name in names:
                        graph.edge(owner, ref, linked(repo, name), relation, CRITERION, revision, 0.9)
    if kind == "decision" and isinstance(meta.get("affects"), list):
        for name in meta["affects"]:
            graph.edge(owner, key, f"legacy:{repo}:specs:{name}", "affects", "guided-decision", revision, 0.85)
