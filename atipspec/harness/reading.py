"""One mark of how this installation reads a file: an index that has another one is read again, once.

It comes from the code that reads a file and from what that code uses, so nobody has to remember to raise a number, and
a version that changes messages, the dashboard or the documentation reads nothing again. What is around counts as well:
the grammar of Python and whether YAML can be read. The number of the version does not. In doubt it includes too much (what the
readers say of a file that they cannot read, for one, that is kept with it): a reading too many is slow, and one that is missing
answers from what an older version saw.
"""

from __future__ import annotations

import enum
import importlib
import importlib.util
import os
import pkgutil
import re
import sys
from contextlib import suppress
from functools import cache
from types import CodeType, FunctionType, ModuleType

from ..trust import digest

PACKAGE = __name__.partition(".")[0]
CONSTANTS = (str, bytes, int, float, complex, bool, type(None), type(...), range)
MANY = (tuple, list, set, frozenset, dict)


def _of_this_package(name):
    return str(name).partition(".")[0] == PACKAGE


class _Used:
    """What a set of functions reaches inside this package, each thing once, as text."""

    def __init__(self):
        self.said, self.waiting = {}, []

    def add(self, thing):
        """How ``thing`` is written in the text of who uses it. What it is made of is said apart."""
        if isinstance(thing, enum.Enum):
            return f"{type(thing).__qualname__}.{thing.name}"
        if isinstance(thing, CONSTANTS):
            return repr(thing)
        if isinstance(thing, re.Pattern):
            return f"{thing.pattern!r}/{thing.flags}"
        if isinstance(thing, dict):
            return "{" + ",".join(sorted(f"{self.add(k)}:{self.add(v)}" for k, v in thing.items())) + "}"
        if isinstance(thing, MANY):
            items = [self.add(item) for item in thing]
            return "(" + ",".join(items if isinstance(thing, (tuple, list)) else sorted(items)) + ")"
        thing = getattr(thing, "__wrapped__", getattr(thing, "__func__", getattr(thing, "fget", None) or getattr(thing, "func", None) or thing))
        name = f"{getattr(thing, '__module__', '')}:{getattr(thing, '__qualname__', type(thing).__qualname__)}"
        if isinstance(thing, (FunctionType, type)) and _of_this_package(thing.__module__) and name not in self.said:
            self.said[name] = ""
            self.waiting.append((name, thing))
        return name

    def all(self):
        while self.waiting:
            name, thing = self.waiting.pop()
            if isinstance(thing, type):
                its = {key: value for key, value in vars(thing).items() if not key.startswith("__") or isinstance(value, FunctionType)}
                self.said[name] = self.add(its) + self.add(thing.__bases__)
            else:
                self.said[name] = self.code(thing, thing.__code__) + self.add(thing.__defaults__ or ()) + self.add(thing.__kwdefaults__ or {})
        return self.said

    def code(self, function, code):
        """The steps of a function and the values it names. Not its lines, its file or what documents it."""
        inner = [const for const in code.co_consts if isinstance(const, CodeType)]
        values = [self.add(const) for const in code.co_consts if not isinstance(const, CodeType) and const != function.__doc__]
        found, modules = {}, []
        names = [name for name in code.co_names if name != "__version__"]  # only told to a person: another number reads the same
        for name in names:
            value = function.__globals__.get(name, self)
            value = _sibling(function.__module__, name) if value is self else value
            if isinstance(value, ModuleType):
                modules += [value] if _of_this_package(value.__name__) else []
            elif value is not None:
                found[name] = self.add(value)
        for module in modules:
            found.update({f"{module.__name__}.{name}": self.add(vars(module)[name]) for name in names
                          if name in vars(module) and not isinstance(vars(module)[name], ModuleType)})
        return "|".join((code.co_code.hex(), *code.co_names, *values, self.add(found), *(self.code(function, c) for c in inner)))


@cache
def _modules(package):
    return {module.name for module in pkgutil.iter_modules(sys.modules[package].__path__)}


def _sibling(module, name):
    """The module that a function imports when it runs, or None: `from .policy import FACTORS` names only `policy`."""
    parent = module.rpartition(".")[0]
    for package in (parent, parent.rpartition(".")[0]):
        if _of_this_package(package) and name in _modules(package):
            return importlib.import_module(f"{package}.{name}")
    return None


def _files():
    with suppress(OSError):
        return [(entry.name, entry.stat().st_mtime_ns, entry.stat().st_size) for entry in sorted(
            os.scandir(os.path.dirname(__file__)), key=lambda e: e.name) if entry.name.endswith(".py")]
    return None


STARTED = _files()


def replaced():
    """Whether the program was updated while this process runs, as a server that a client keeps open: what it would read is
    what the version before did, and the two would undo the work of each other."""
    return _files() != STARTED


def reached(*roots):
    """{what: how it is} of all that these functions use in this package."""
    used = _Used()
    for root in roots:
        used.add(root)
    return used.all()


def mark(*roots):
    return digest(repr((sys.version_info[:2], importlib.util.find_spec("yaml") is not None,
                        sorted(reached(*roots).items()))).encode())
