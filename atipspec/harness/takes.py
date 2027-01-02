"""What a file takes of each one that it imports, worked out when the index is written: then nobody opens it again to know it.

For each import it is some marks: the names that it takes, ~name for a type, that only the language of a page looks at when it runs, * when
it takes all of it or only loads it, and ? when which of its names it uses is only known while it runs. With no mark nobody knows: it is as *."""

from __future__ import annotations

import ast
import re

ALL, ANY, TYPE = "*", "?", "~"


def of_python(text, tree, written, meant):
    """{import: its marks}. ``written``: [(the name that it gives here, what it says)], and ``meant(said)`` what that is, as Modules tells it."""
    found, bound = {}, {}
    for name, said in written:
        its, (target, could, _) = found.setdefault(said, set()), meant(said)
        if "__doc__" in text:
            its.add("__doc__")
        if could and "getattr" in text:
            its.add(ANY)
        if said.endswith("#"):
            its.add(ALL)
        elif name and target.startswith("file:") and "#" not in target:
            bound.setdefault(name, set()).add(said)
    used, roots, inside = {name: set() for name in bound}, {name.partition(".")[0] for name in bound}, set()
    for node in ast.walk(tree) if bound else ():  # what has another one inside comes before it
        path, its = [], node
        while isinstance(its, ast.Attribute):
            path.append(its.attr)
            its = its.value
        if isinstance(node, ast.Attribute):
            inside.add(id(node.value))
        if not isinstance(its, ast.Name) or its.id not in roots:
            continue
        path = ".".join([its.id, *reversed(path)])
        for name in bound:
            if path.startswith(f"{name}."):
                used[name].add(path[len(name) + 1:].partition(".")[0])
            elif path == name and id(node) not in inside and isinstance(node.ctx, ast.Load):
                used[name].add(ANY)  # it is given to something
    for name, its in bound.items():
        for said in its:
            found[said] |= used[name] or {ALL}
    return found


# What is in quotes, and what an import says, are not where a module is given to something. Three dots before it are no member of anything.
QUIET = re.compile(r""""(?:[^"\\\n]|\\.)*+"|'(?:[^'\\\n]|\\.)*+'|\bimport\b[^'"`;()=]*?\bfrom\b""")
NAMED = r"(?<![\w$])(?<!(?<!\.\.)\.){}(?![\w$])"


def of_script(code, said):
    """The marks of an `import … from` or an `export … from`, that is ``said`` until where it comes from."""
    what, clause = said[:6], re.sub(r"\bfrom\s*$", "", said[6:].rstrip())
    only = re.match(r"\s*type\b(?!\s*(?:,|$))", clause)
    before, _, inside = clause[only.end() if only else 0:].partition("{")
    found = set() if clause.strip() else {ALL}
    for words in filter(None, (one.split() for one in inside.partition("}")[0].split(","))):
        apart = words[0] == "type" and len(words) in (2, 4)
        found.add(TYPE * bool(only or apart) + words[apart])
    for one in filter(None, (one.strip() for one in before.split(","))):
        if one[0] != "*":
            found.add(TYPE * bool(only) + "default")
        elif not only:
            found |= _through(code, one.split()[-1]) if one != "*" and what == "import" else {ALL}
    return found


def _through(code, name):
    """What is used of a module by the name that it has in a script."""
    called = NAMED.format(re.escape(name))
    used = {*re.findall(called + r"\s*(?:\?\.|\.)\s*([^\W\d][\w$]*)", code)}
    return used | {ANY} if re.search(called + r"(?!\s*(?:\?\.|\.|:|=(?!=)))", QUIET.sub(" ", code)) else used or {ALL}
