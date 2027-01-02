"""When a test is asked for: a change alters something that another file already used. How many files use it says nothing by itself, and a
comment, how the code is written or what nobody uses yet ask for nothing. In a doubt a test is asked for. The clients are simulated."""

from __future__ import annotations

import ast
import io
import json
import re
import shutil
import tempfile
import time
import tokenize
import unittest
from pathlib import Path

from atipspec.harness import approvals, coordinator, reach, store, words
from atipspec.harness.extract import python, script_imports
from atipspec.harness.gives import reading
from atipspec.harness.modules import OUTSIDE
from atipspec.harness.service import execute
from atipspec.harness.store import connect
from atipspec.harness.workspace import Workspace
from tests.helpers import remove_tree
from tests.example_projects import EXAMPLES, LEFT, texts, truth
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_without_tests import NO_TESTS, REPORT, Work

MONEY = '''"""What an order costs."""
import json
import os

from app.rates import rate
from app.log import log as say

LIMIT = 3
NAMES = {"a": 1}
_count = 0


def _round(value):
    """To the cent."""
    return round(value, 2)  # as the bank does


def total(items):
    return _round(sum(items) * rate)


def below(items):
    return len(items) < LIMIT


def alone():
    say("x")
    return 1


class Order:
    """One order."""
    kind = "web"

    def __init__(self, items):
        self.items = items

    def price(self):
        return total(self.items)


class Urgent(Order):
    def price(self):
        return 2 * super().price()
'''
USES = {"total": "from app.money import total\n", "Order": "from app.money import Order as One\n", "below": "from app.money import below\n", "LIMIT": "from app.money import (\n    LIMIT,\n)\n",
        "module": "from app import money\n\nmoney.total([1])\n", "effects": "from app import money  # noqa\n", "given": "from app import money\n\nregister(money)\n", "star": "from app.money import *\n",
        "dynamic": "from app import money\n\nf = getattr(money, name)\n", "Urgent": "from app.money import Urgent\n", "as": "import app.money as m\n\nm.total(1)\nm.Order([])\n"}
LINKS = {"module": [("app#money", "")], "effects": [("app#money", "")], "given": [("app#money", "")], "dynamic": [("app#money", "")], "star": [("app.money#", "")], "as": [("app.money", "")]}


class Kept:
    """What the index keeps of the imports of a file, without an index: each one here means the file that is asked about."""

    def __init__(self, links):
        self.links, self.modules, self.its = dict(links), self, {}

    def meant(self, owner, spec):
        return ("file:root:it" + f"#{self.links[spec]}" * bool(self.links[spec]) if spec in self.links else OUTSIDE), (), ""

    def takes(self, spec, marks):
        self.its.setdefault(spec, set()).update(marks)

    def imports(self, *given, **more):
        pass

    edge = node = names = imports


def asks(path, old, new, user, text, links):
    """What of a file, changed like this, somebody else used: its names, or None when a test is not asked for. ``links``: [(what an import
    says, the name that it takes)]"""
    kept = Kept(links)
    (python if user.endswith(".py") else script_imports)(kept, f"file:root:{user}", Path(user), text, "")
    return reach.counted(reading(path, old.encode()), reading(path, new.encode()), reach.Taken(user, [(name, kept.its.get(spec, ())) for spec, name in links] or [(None, ())], lambda: text))


class Python(unittest.TestCase):
    def asks(self, new, by, old=MONEY):
        return asks("app/money.py", old, new, "app/bill.py", USES[by], LINKS.get(by, [(f"app.money#{by}", by)]))

    def test_what_alters_something_that_was_used(self):
        for case, old, new, by in (
            ("a function", "sum(items) * rate", "sum(items)", "total"),
            ("what it uses inside", "round(value, 2)", "round(value, 3)", "total"),
            ("through two of them, and a class", "round(value, 2)", "round(value, 3)", "Order"),
            ("and its subclass", "round(value, 2)", "round(value, 3)", "Urgent"),
            ("a value", "LIMIT = 3", "LIMIT = 4", "LIMIT"),
            ("a value that a function uses", "LIMIT = 3", "LIMIT = 4", "below"),
            ("where a name comes from", "from app.rates import rate", "from app.old import rate", "total"),
            ("another thing with the same name", "import rate\n", "import other as rate\n", "total"),
            ("a method", "return total(self.items)", "return 0", "Order"),
            ("the value of a class", 'kind = "web"', 'kind = "shop"', "Order"),
            ("what a class is made of", "class Urgent(Order)", "class Urgent", "Urgent"),
            ("a default", "def total(items)", "def total(items=())", "total"),
            ("it is gone", "def total(items)", "def totals(items)", "total"),
            ("a method is gone", "    def price(self):\n        return total(self.items)\n", "", "Order"),
            ("a name of its own in the place of one of the language", "LIMIT = 3\n", "LIMIT = 3\n\n\ndef round(value, n):\n    return 0\n", "total"),
            ("how two things are compared", "def __init__", "def __eq__(self, other):\n        return True\n\n    def __init__", "Order"),
            ("through the module", "sum(items) * rate", "sum(items)", "module"),
            ("through another name of the module", "sum(items) * rate", "sum(items)", "as"),
            ("what the file does when it is loaded", "_count = 0\n", "_count = 0\nsay('loaded')\n", "total"),
            ("the same, in a loop", "_count = 0\n", "_count = 0\nfor one in NAMES:\n    say(one)\n", "total"),
            ("something of a table of the file", "_count = 0\n", "_count = 0\nNAMES['b'] = 2\n", "total"),
            ("all of it is taken", "return 1\n", "return 2\n", "star"),
            ("it is given to something else", "return 1\n", "return 2\n", "given"),
            ("a new one, and which one is used is only known while it runs", "return 1\n", "return 1\n\n\ndef fresh():\n    return 2\n", "dynamic"),
            ("it is not Python any more", "def total(items):", "def total(items:", "total"),
        ):
            with self.subTest(case):
                self.assertIn(old, MONEY)
                self.assertIsNotNone(self.asks(MONEY.replace(old, new, 1), by))

    def test_what_alters_nothing_of_what_was_used(self):
        for case, old, new, by in (
            ("a comment", "# as the bank does", "# as they asked", "total"),
            ("what documents a file", "What an order costs.", "Prices.", "total"),
            ("what documents a function", "To the cent.", "With two decimals.", "total"),
            ("what documents a class", "One order.", "An order.", "Order"),
            ("quotes, spaces and lines", 'kind = "web"', "kind = (\n        'web'\n    )", "Order"),
            ("the order of what is imported", "import json\nimport os\n", "import os\nimport json\n", "total"),
            ("an import that nobody used is taken out", "import json\n", "", "total"),
            ("a new import", "import json\n", "import json\nimport re\n", "total"),
            ("a new function", "LIMIT = 3\n", "LIMIT = 3\n\n\ndef fresh():\n    return total([])\n", "total"),
            ("a new function, in a module that is used through its name", "LIMIT = 3\n", "LIMIT = 3\n\n\ndef fresh():\n    return total([])\n", "module"),
            ("a new function, in a module that is loaded for what it does", "LIMIT = 3\n", "LIMIT = 3\n\n\ndef fresh():\n    return total([])\n", "effects"),
            ("a new value", "LIMIT = 3\n", "LIMIT = 3\nMOST = 9\n", "LIMIT"),
            ("a new class", "LIMIT = 3\n", "LIMIT = 3\n\n\nclass Fresh(Exception):\n    pass\n", "Order"),
            ("a new method", "def price(self)", "def taxes(self):\n        return 0\n\n    def price(self)", "Order"),
            ("a function that nobody else uses", "return 1\n", "return 2\n", "total"),
            ("a function that nobody else uses, in a module that is used", "return 1\n", "return 2\n", "module"),
            ("what it does when it is run by itself", "_count = 0\n", "_count = 0\nif __name__ == '__main__':\n    total([])\n", "total"),
            ("what is only for who checks its types", "import os\n", "import os\nfrom typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import decimal\n", "total"),
        ):
            with self.subTest(case):
                self.assertIn(old, MONEY)
                self.assertIsNone(self.asks(MONEY.replace(old, new, 1), by))

    def test_what_is_not_only_for_who_checks_its_types(self):
        old = "from typing import TYPE_CHECKING\nif not TYPE_CHECKING:\n    def total(x):\n        return x\n"
        self.assertIsNotNone(self.asks(old.replace("return x", "return 0"), "total", old))
        old = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import a\nelse:\n    def total(x):\n        return x\n"
        self.assertIsNotNone(self.asks(old.replace("return x", "return 0"), "total", old))

    def test_what_documents_it_counts_when_somebody_reads_it(self):
        new = MONEY.replace("What an order costs.", "Prices.")
        self.assertIsNotNone(asks("app/money.py", MONEY, new, "app/help.py", "from app import money\n\nprint(money.__doc__)\n", [("app#money", "")]))
        old = MONEY + "\n\ndef usage():\n    print(__doc__)\n"
        self.assertIsNotNone(asks("app/money.py", old, old.replace("What an order costs.", "Prices."), "app/help.py", "from app.money import usage\n", [("app.money#usage", "usage")]))

    def test_what_is_registered_where_it_is_written(self):
        """A route belongs to the router that others put in the application, and a signal to whoever loads its file."""
        old = "from fastapi import APIRouter\n\nrouter = APIRouter()\n\n\n@router.get('/a')\ndef a():\n    return 1\n\n\ndef b():\n    return 2\n"
        router = lambda new: asks("app/a.py", old, new, "app/main.py", "from app.a import router\n", [("app.a#router", "router")])
        self.assertIsNotNone(router(old.replace("return 1", "return 3")))
        self.assertIsNotNone(router(old.replace("'/a'", "'/b'")))
        self.assertIsNotNone(router(old + "\n\n@router.get('/c')\ndef c():\n    return 3\n"))
        self.assertIsNone(router(old.replace("return 2", "return 3")))
        old = "from django.dispatch import receiver\n\n\n@receiver('a')\ndef on_a(**given):\n    return 1\n"
        loaded = lambda new: asks("app/signals.py", old, new, "app/apps.py", "def ready():\n    from app import signals  # noqa\n", [("app#signals", "")])
        self.assertIsNotNone(loaded(old.replace("return 1", "return 2")))
        self.assertIsNotNone(loaded(old + "\n\n@receiver('b')\ndef on_b(**given):\n    return 2\n"))
        self.assertIsNone(loaded(old + "\n\ndef helps():\n    return 2\n"))

    def taken(self, old, new, name="get", user=None, **links):
        """What is asked for when a file changes like this, and another one takes that name of it."""
        return asks("app/a.py", old, new, "app/b.py", user or f"from app.a import {name}\n", [(f"app.a#{name}", name)] if not links else [*links["links"]])

    def test_what_is_there_for_what_it_does(self):
        """It is given to something of another file when this one is loaded, and nobody takes it by its name: each one that loads the file has it."""
        for case, before, its in (
            ("a listener", "from sqlalchemy import event\n", "@event.listens_for(Session, 'do_orm_execute')\ndef only(state):\n    return state\n"),
            ("a signal", "from django.dispatch import receiver\n", "@receiver(paid)\ndef send(order):\n    return order\n"),
            ("a handler of an application", "from app.main import app\n", "@app.exception_handler(Exception)\ndef failed(error):\n    return 402\n"),
            ("a job", "from app.times import times\n", "job = times.add_job(get, hours=1)\n"),
            ("through a function of the file", "from app.bus import bus\n\n\ndef on(name):\n    return bus.on(name)\n", "@on('paid')\ndef mail(order):\n    return order\n"),
            ("when the program ends", "import atexit\n", "@atexit.register\ndef bye():\n    return 1\n"),
        ):
            old = f"{before}\n\ndef get():\n    return 1\n\n\n{its}"
            with self.subTest(case):
                name = re.search(r"(?:def )?(\w+)(?:\(| =)", its.split("\n")[1] if its[0] == "@" else its)[1]
                self.assertEqual(self.taken(old, old.replace(its, re.sub(r"return \w+|hours=\d", r"\g<0>7", its))), [name])
                self.assertEqual(self.taken(old, old.replace(its, "")), [name])
                self.assertEqual(self.taken(old.replace(its, ""), old), [name])
                self.assertIsNone(self.taken(old, old.replace(its, f"# hi\n{its}")))

    def test_what_does_nothing_by_being_there(self):
        """It is a new one, or one that nobody takes, and nothing else has it."""
        head = "import functools\nimport logging\nfrom dataclasses import dataclass\nfrom typing import TypeVar\n\nfrom app.env import env\n\nlog = logging.getLogger('a')\nHOST = env('HOST')\n\n\ndef get():\n    return 1\n"
        for its in ("@functools.lru_cache\ndef one():\n    return 1\n", "@env.atomic\ndef one():\n    return 1\n", "@env.retry(times=3)\ndef one():\n    return 1\n", "@dataclass\nclass One:\n    a: int = 1\n", "other = logging.getLogger('1')\n", "T = TypeVar('T1')\n", "PORT = env('PORT1')\n",
                    "one = dict(a=1)\n", "class One(Exception):\n    code = 1\n", "one = 1\n"):
            with self.subTest(its):
                self.assertIsNone(self.taken(head, f"{head}\n\n{its}"))
                if "env(" not in its:
                    self.assertIsNone(self.taken(f"{head}\n\n{its}", f"{head}\n\n{its.replace('1', '2')}"))

    def test_who_puts_something_in_a_table_of_the_file(self):
        for table, put in (("defaultdict(list)", "HELD[name].append(made)"), ("{}", "HELD[name] = made"), ("Held()", "HELD.add(name, made)")):
            old = f"from collections import defaultdict\n\nHELD = {table}\n\n\ndef on(name):\n    def keep(made):\n        {put}\n        return made\n    return keep\n\n\n@on('paid')\ndef mail(order):\n    return 1\n\n\ndef fire(name):\n    return HELD[name]\n\n\ndef alone():\n    return 3\n"
            with self.subTest(table):
                self.assertEqual(self.taken(old, old.replace("return 1", "return 2"), "fire"), ["fire"])
                self.assertIsNone(self.taken(old, old.replace("return 1", "return 2"), "alone"))

    def test_a_class_that_keeps_those_that_are_made_of_it(self):
        for case, keeps, looks in (("as each one is made", "    kinds = {}\n\n    def __init_subclass__(cls):\n        Price.kinds[cls.name] = cls\n", "Price.kinds[name]"),
                                   ("when they are looked for", "    name = ''\n", "next(one for one in Price.__subclasses__() if one.name == name)")):
            old = f"class Price:\n{keeps}\n\nclass Half(Price):\n    name = 'half'\n\n    def of(self, cents):\n        return cents * 0.5\n\n\ndef price(name, cents):\n    return {looks}().of(cents)\n"
            with self.subTest(case):
                self.assertEqual(self.taken(old, old.replace("0.5", "50"), "price"), ["price"])
                self.assertEqual(self.taken(old, old.replace("\n\ndef price", "\n\nclass Free(Price):\n    name = 'free'\n\n\ndef price"), "price"), ["price"])

    def test_an_import_that_is_there_for_what_it_does(self):
        """`from app import handlers  # noqa`: nothing of it is used, and to load it puts something somewhere."""
        rest = "\n\ndef get():\n    return 1\n"
        for its in ("from app import handlers  # noqa: F401\n", "from app.models.order import Order  # noqa: F401\n", "import app.handlers\n", "from . import handlers\n", "import app.handlers as _\n"):
            with self.subTest(its):
                self.assertIsNotNone(self.taken(its + rest, rest))
                self.assertIsNotNone(self.taken(rest, its + rest))
                self.assertIsNone(self.taken(its + rest, its.replace("  # noqa: F401", "") + rest))
        for its in ("import json\n", "from typing import Any\n", "from __future__ import annotations\n"):
            with self.subTest(its):
                self.assertEqual(self.taken(its + rest, rest) is None, "future" not in its)
        its = "import app.handlers\n\napp = FastAPI()\n\n\ndef start():\n    return app\n" + rest
        self.assertIsNotNone(self.taken(its, its.replace("import app.handlers\n", "")))  # the other app is used, and that is not this one
        used = "from app.rates import rate\n\n\ndef other():\n    return rate\n" + rest
        self.assertIsNone(self.taken(used, rest))  # it is used, and who used it is gone with it
        self.assertIsNone(self.taken("import uvicorn\n" + rest + "\n\nif __name__ == '__main__':\n    uvicorn.run('a')\n", rest))
        given = lambda old, new: asks("app/models/__init__.py", old, new, "b.py", "from app.models import Order\n", [("app.models#Order", "Order")])
        one, two = "from app.models.order import Order\n", "from app.models.item import Item\n"
        self.assertEqual((given(one, one + two), given(one + two, one)), (None, ["Item"]))  # one more that the package gives, and one that is not registered any more
        self.assertEqual(given(one, one + "from app.bus import on\n\n\n@on('paid')\ndef mail(order):\n    return 1\n"), ["mail"])
        package = "from app.more import total\n"
        self.assertIsNone(self.taken(package, package + "from app.other import fresh\n\n__all__ = ['total', 'fresh']\n", "total"))

    def test_two_modules_with_the_same_last_name(self):
        for first in ("from orders import services\n", "from . import services\n", "from orders import (\n    services,\n)\n", "from orders import services, views\n"):
            user = f"from users import services as people\n{first}\n\ndef show(x):\n    return services.price(people.who(x))\n"
            links = [("orders#services" if "orders" in first else ".#services", ""), ("users#services", "")]
            old = "def price(x):\n    return x * 2\n\n\ndef who(x):\n    return 1\n"
            with self.subTest(first):
                self.assertEqual(self.taken(old, old.replace("x * 2", "x * 3"), user=user, links=links[:1]), ["price"])
                self.assertIsNone(self.taken(old, old.replace("return 1", "return 2"), user=user, links=links[:1]))  # that is of the other
                self.assertEqual(self.taken(old, old.replace("return 1", "return 2"), user=user, links=links[1:]), ["who"])

    def test_how_a_module_is_used(self):
        """What is used of it is known by its name there, and what is given to something else can be used in any way."""
        old = "def total(x):\n    return x\n\n\ndef alone():\n    return 1\n"
        new = old.replace("return 1", "return 2")
        for its, asked in (("a.total(1)\n", False), ("a.alone()\n", True), ("show(a)\n", True), ("ALL = {a: 1}\n", True), ("ALL = {1: a}\n", True), ("b = a\n", True), ("request.a.alone()\na.total(1)\n", False),
                           ("def f(a=1):\n    return f(a=2)\n\n\na.total(f())\n", False), ("class A:\n    a: list\n\n\na.total(1)\n", False)):
            with self.subTest(its):
                self.assertEqual(self.taken(old, new, user=f"from app import a\n\n{its}", links=[("app#a", "")]) is not None, asked)
        for its, asked in (("app.a.total(1)\n", False), ("app.a.alone()\n", True), ("show(app.a)\n", True), ("app.other.alone()\napp.a.total(1)\n", False)):
            with self.subTest(its):
                self.assertEqual(self.taken(old, new, user=f"import app.a\n\n{its}", links=[("app.a", "")]) is not None, asked)

    def test_a_class_that_is_named_in_a_text(self):
        for its in ("relationship('Item')", "ForeignKey('shop.Item')", "relationship(primaryjoin='Order.id == Item.order')"):
            old = f"class Order(Base):\n    items = {its}\n\n\nclass Item(Base):\n    def price(self):\n        return 1\n\n\ndef alone():\n    raise ValueError('no Item here')\n"
            with self.subTest(its):
                self.assertEqual(self.taken(old, old.replace("return 1", "return 2"), "Order"), ["Order"])
                self.assertIsNone(self.taken(old, old.replace("return 1", "return 2"), "alone"))
        old = "class Order(Base):\n    items: Mapped[list['Item']] = many()\n\n\nclass Item(Base):\n    price = 1\n"
        self.assertEqual(self.taken(old, old.replace("price = 1", "price = 2"), "Order"), ["Order"])

    def test_a_list_of_what_is_given_that_was_not_there(self):
        old = "LIMIT = 3\n\n\ndef total(x):\n    return x\n"
        every = lambda new: asks("app/a.py", old, new, "b.py", "from app.a import *\n", [("app.a#", "")])
        self.assertEqual(every(f"__all__ = ['LIMIT']\n{old}"), ["total"])
        self.assertIsNone(every(f"__all__ = ['LIMIT', 'total']\n{old}"))
        self.assertIsNotNone(every(f"__all__ = other.__all__\n{old}"))
        self.assertIsNone(self.taken(old, f"__all__ = ['LIMIT']\n{old}", "total"))

    def test_a_new_method_that_somebody_already_wrote(self):
        old = "class Order:\n    def price(self):\n        return 1\n"
        new = old + "\n    def taxes(self):\n        return 0\n"
        self.assertIsNone(self.taken(old, new.replace("taxes", "get"), user="from app.a import Order\n\nprint(Order(), {}.get(1))\n", links=[("app.a#Order", "Order")]))
        for its, asked in (("Order().taxes()", ["Order.taxes"]), ("Order().price()", None), ("taxes(Order())", None)):
            with self.subTest(its):
                self.assertEqual(self.taken(old, new, user=f"from app.a import Order\n\n{its}\n", links=[("app.a#Order", "Order")]), asked)

    def test_a_package_that_only_gives_what_others_have(self):
        old = 'from app.impl import total\n\n__all__ = ["total"]\n'
        given = lambda new, name="total": asks("app/__init__.py", old, new, "web.py", f"from app import {name}\n", [(f"app#{name}", name)])
        self.assertIsNone(given('from app.impl import total\nfrom app.more import fresh\n\n__all__ = ["fresh", "total"]\n'))
        through = lambda new: asks("app/__init__.py", old, new, "web.py", "import app\n\napp.total(1)\nrequest.app.state\n", [("app", "")])
        self.assertIsNone(through('from app.impl import total\nfrom app.more import fresh\n\n__all__ = ["fresh", "total"]\n'))
        self.assertIsNotNone(through(old.replace("app.impl", "app.other")))
        every = lambda new: asks("app/__init__.py", old, new, "web.py", "from app import *\n", [("app#", "")])
        self.assertIsNone(every('from app.impl import total\nfrom app.more import fresh\n\n__all__ = ["fresh", "total"]\n'))
        self.assertIsNotNone(every("from app.impl import total\n\n__all__ = []\n"))
        self.assertIsNotNone(given(old.replace("app.impl", "app.other")))
        self.assertIsNotNone(given("from app.impl import *\n", "total"))
        old = "from app.impl import *\n"
        self.assertIsNotNone(given("from app.other import *\n"))

    def test_names_that_are_only_known_while_it_runs(self):
        old = "def _a():\n    return 1\n\n\ndef run(name):\n    return globals()['_' + name]()\n"
        run = lambda new: asks("app/a.py", old, new, "b.py", "from app.a import run\n", [("app.a#run", "run")])
        self.assertIsNotNone(run(old.replace("return 1", "return 2")))
        self.assertIsNotNone(run("def _b():\n    return 2\n\n\n" + old))
        old = "class Tree:\n    def read(self, kind):\n        return getattr(self, f'read_{kind}')()\n\n    def read_a(self):\n        return 1\n"
        self.assertIsNotNone(asks("app/a.py", old, old + "\n    def read_b(self):\n        return 2\n", "b.py", "from app.a import Tree\n", [("app.a#Tree", "Tree")]))

    def test_a_value_that_a_function_keeps(self):
        old = "_held = None\n\n\ndef keep(value):\n    global _held\n    _held = value\n\n\ndef held():\n    return _held\n"
        self.assertIsNotNone(asks("a.py", old, old.replace("_held = value", "_held = [value]"), "b.py", "from a import held\n", [("a#held", "held")]))
        self.assertIsNotNone(asks("a.py", old, old.replace("_held = None\n", ""), "b.py", "from a import held\n", [("a#held", "held")]))

    def test_windows_lines_are_no_change(self):
        text = MONEY + "\nTEXT = '''a\nb'''\n"
        self.assertIsNone(asks("app/money.py", text, text.replace("\n", "\r\n"), "b.py", USES["star"], LINKS["star"]))


PRICE = """// What a price looks like.
import { rate } from './rates';
import type { Money } from './types';

export interface Props { value: number }
const two = (n: number) => n.toFixed(2);
/* To the cent. */
export const total = (xs: number[]) => two(xs.length * rate);
export const LIMIT = 3, MOST = 9;
export function alone() {
  return 1;
}
export class Order {
  kind = 'web';
  price() { return total([1]); }
}
export default function Price({ value }: Props) {
  return (
    <p className="big" title="Price">
      It's {total([value])} now
    </p>
  );
}
"""


class Script(unittest.TestCase):
    def asks(self, old, new, by="import { total } from './m'\n", path="m.tsx", user="web/bill.ts"):
        return asks(path, old, new, user, by, [("./m", "")])

    def check(self, whether, cases, text=PRICE):
        for case, old, new, by in cases:
            with self.subTest(case):
                self.assertIn(old, text)
                (self.assertIsNotNone if whether else self.assertIsNone)(self.asks(text, text.replace(old, new, 1), by))

    def test_what_alters_something_that_was_used(self):
        self.check(True, (
            ("a function", "xs.length * rate", "xs.length", "import { total } from './m'\n"),
            ("what it uses inside", "toFixed(2)", "toFixed(3)", "import { total } from './m'\n"),
            ("through two of them", "toFixed(2)", "toFixed(3)", "import Price from './m'\n"),
            ("with another name", "toFixed(2)", "toFixed(3)", "import { total as sum } from './m'\n"),
            ("the second value of a line", "MOST = 9", "MOST = 8", "import { MOST } from './m'\n"),
            ("where a name comes from", "./rates", "./old", "import { total } from './m'\n"),
            ("another thing with the same name", "{ rate }", "{ old as rate }", "import { total } from './m'\n"),
            ("a method", "total([1])", "0", "import { Order } from './m'\n"),
            ("a value of a class", "'web'", "'shop'", "import { Order } from './m'\n"),
            ("the words of a page", "now", "today", "import Price from './m'\n"),
            ("through the whole module", "toFixed(2)", "toFixed(3)", "import * as m from './m'\n\nm.total([])\n"),
            ("it is gone", "export function alone", "export function single", "import { alone } from './m'\n"),
            ("nobody can take it any more", "export const total", "const total", "import { total } from './m'\n"),
            ("what the file does when it is loaded", "export interface", "register(rate);\nexport interface", "import { total } from './m'\n"),
            ("something of a function", "export interface", "Price.title = 'x';\nexport interface", "import Price from './m'\n"),
            ("it is loaded while it runs", "toFixed(2)", "toFixed(3)", "const Page = lazy(() => import('./m'))\n"),
            ("it is asked for", "toFixed(2)", "toFixed(3)", "const { total } = require('./m')\n"),
            ("all of it is given", "return 1", "return 2", "export * from './m'\n"),
            ("all of it is given with a name", "return 1", "return 2", "export * as shop from './m'\n"),
            ("one of it is given", "toFixed(2)", "toFixed(3)", "export { total } from './m'\n"),
            ("all of it goes somewhere", "return 1", "return 2", "import * as m from './m'\n\nshow(m)\n"),
            ("one that is only known while it runs", "export const LIMIT", "export const fresh = 1;\nexport const LIMIT", "import * as m from './m'\n\nm[name]()\n"),
            ("its types and something else", "toFixed(2)", "toFixed(3)", "import { type Props, total } from './m'\n"),
        ))
        text = PRICE.replace("n.toFixed(2)", "parseFloat(n)")
        self.check(True, [("a name of its own in the place of one of the language", "const two", "const parseFloat = (x) => 0;\nconst two", "import { total } from './m'\n")], text)

    def test_what_alters_nothing_of_what_was_used(self):
        self.check(False, (
            ("how it looks", 'className="big"', 'className="small"', "import Price from './m'\n"),
            ("the types of what a function takes", "(xs: number[])", "(xs: readonly number[])", "import { total } from './m'\n"),
            ("the type of what it gives back", "(xs: number[]) =>", "(xs: number[]): string =>", "import { total } from './m'\n"),
            ("they had none", "(n: number) =>", "(n) =>", "import { total } from './m'\n"),
            ("the type of a method", "price()", "price(): string", "import { Order } from './m'\n"),
            ("the type of what a component takes", "{ value }: Props", "{ value }: { value: number | string }", "import Price from './m'\n"),
            ("a comment of a line", "// What a price looks like.", "// A price.", "import Price from './m'\n"),
            ("a comment in the middle", "/* To the cent. */", "/* With two decimals. */", "import { total } from './m'\n"),
            ("a comment beside what a page says", "now\n", "now {total([])}{/* the price */}\n", "import { total } from './m'\n"),
            ("a comment inside a page", "      It's", "      {/* the price */}\n      It's", "import Price from './m'\n"),
            ("brackets", "(xs: number[]) => two(xs.length * rate)", "(xs: number[]) => (two(xs.length * rate))", "import { total } from './m'\n"),
            ("quotes", "'web'", '"web"', "import { Order } from './m'\n"),
            ("quotes, and one that has to be marked", "title=\"Price\"", "title='Price'", "import Price from './m'\n"),
            ("semicolons", "* rate);", "* rate)", "import { total } from './m'\n"),
            ("lines", "two(xs.length * rate)", "two(\n  xs.length * rate,\n)", "import { total } from './m'\n"),
            ("the order of what is imported", "import { rate } from './rates';\nimport type { Money } from './types';\n", "import type { Money } from './types';\nimport { rate } from './rates';\n", "import { total } from './m'\n"),
            ("one more thing of the same file", "{ rate }", "{ other, rate }", "import { total } from './m'\n"),
            ("a type", "value: number }\n", "value: number; more?: string }\n", "import Price from './m'\n"),
            ("a new function", "export class", "export function fresh() { return total([]); }\nexport class", "import { total } from './m'\n"),
            ("a new function, in a module that is used through its name", "export class", "export function fresh() { return total([]); }\nexport class", "import * as m from './m'\n\nm.total([])\n"),
            ("a new value", "export class", "export const fresh = 1;\nexport class", "export * from './m'\n"),
            ("a new value, in a file that is given with a name", "export class", "export const fresh = 1;\nexport class", "export * as shop from './m'\n"),
            ("a new method", "price()", "taxes() { return 0; }\n  price()", "import { Order } from './m'\n"),
            ("one that was private is given too", "const two", "export const two", "import { total } from './m'\n"),
            ("a function that nobody else uses", "return 1", "return 2", "import { total } from './m'\n"),
            ("a function that nobody else uses, in a module that is used", "return 1", "return 2", "import * as m from './m'\n\nm.total([])\n"),
            ("who uses it only needs its types", "toFixed(2)", "toFixed(3)", "import type { Props } from './m'\n"),
        ))

    def test_how_things_are_written(self):
        """Each of these is written in its own way, and the last one is another program."""
        for case, old, new in (
            ("a helper that is exported at the end", "function h(n) { return n }\nfunction total(x) { return h(x) }\nexport { total }\n", ("return n ", "return 0 ")),
            ("exported with another name", "function inner(n) { return n }\nexport { inner as total }\n", ("return n ", "return 0 ")),
            ("the same thing with another name", "function inner(n) { return n }\nexport const total = inner\n", ("return n ", "return 0 ")),
            ("module.exports", "function total(x) { return x }\nmodule.exports = { total }\n", ("return x ", "return 0 ")),
            ("exports.total", "exports.total = (x) => x\nexports.b = 1\n", ("=> x", "=> 0")),
            ("a class that others complete", "export abstract class total {\n  a() { return 1 }\n}\n", ("return 1", "return 2")),
            ("a class with a decorator", "@Injectable()\nexport class total {\n  a() { return 1 }\n}\n", ("return 1", "return 2")),
            ("its decorator", "@Roles('admin')\nexport class total {\n  a() { return 1 }\n}\n", ("'admin'", "'guest'")),
            ("its decorator, with more", "@Controller({ path: 'x', guards: [A] })\nexport class total {\n  a() { return 1 }\n}\n", ("[A]", "[]")),
            ("a page with an apostrophe", "export const total = () => (\n  <p>Don't {rate} pay</p>\n);\nexport const b = () => (\n  <p>It's {1}</p>\n);\n", ("{rate}", "{other}")),
            ("a page with an address", "export const total = () => (\n  <p>See http://a.com {rate} now</p>\n);\n", ("{rate}", "{other}")),
            ("a regular expression with quotes", "export const total = (s: string) => s.replace(/['\"]/g, '') + one\n", ("one", "two")),
            ("a regular expression with //", "export const total = (s: string) => /https?:\\/\\//.test(s) && one\n", ("one", "two")),
            ("a template in another", "export const total = (n) => `a ${n ? `b ${one}` : '}'} c`\n", ("${one}", "${two}")),
            ("a template that is no template", "export const total = (one) => `${one} euros`\n", ("`${one} euros`", "'${one} euros'")),
            ("a template in what another one takes", "export const total = (s) => `'${s.replace(/'/g, `'\\\\''`)}'`;\nexport const b = `${one}`;\n", ("s.replace", "s.replaceAll")),
            ("something that never changes before it", "const A = { a: 1 } as const\n\nexport const total = 1\n", ("total = 1", "total = 2")),
            ("a page that says where it comes from", "export const total = () => <p>from \"here\" {one}</p>\n", ("{one}", "{two}")),
            ("an enum", "export enum total { A = 1, B = 2 }\n", ("B = 2", "B = 3")),
            ("one that is gone when it runs", "export const enum total { A = 1, B = 2 }\n", ("B = 2", "B = 3")),
            ("several signatures", "export function total(a: string): string\nexport function total(a: any) { return a }\n", ("return a", "return 0")),
            ("several values", "export const a = 1, total = 2\n", ("total = 2", "total = 3")),
            ("several values in several lines", "const a = 1,\n  total = 2\nexport { total }\n", ("total = 2", "total = 3")),
            ("taken out of something", "export const { total, b } = make(1)\n", ("make(1)", "make(2)")),
            ("taken out with another name", "export const { x: total } = make(1)\n", ("make(1)", "make(2)")),
            ("taken out, or else", "export const { total = 1 } = make()\n", ("total = 1", "total = 2")),
            ("changed later", "export let total = f\ntotal = memo(total, 1)\n", ("total, 1", "total, 2")),
            ("something loose", "export const total = f;\nregister('paid', total);\n", ("register('paid', total);\n", "")),
            ("a condition", "export const total = f;\nif (process.env.X) {\n  configure(1);\n}\n", ("configure(1)", "configure(2)")),
            ("from another file", "export { total } from './a';\n", ("./a", "./b")),
            ("all that another file has", "export * from './a';\n", ("./a", "./b")),
            ("a schema", "const S = z.object({ a: z.string() });\nexport const total = S.parse;\n", ("z.string()", "z.any()")),
            ("something that runs at once", "const a = 1\nexport const total = f\n;(function () { g(1) })()\n", ("g(1)", "g(2)")),
            ("a list with no semicolon", "export const total = 1\n;[1, 2].forEach(reg)\n", ("[1, 2]", "[1, 3]")),
            ("a quote that is not closed", "import { rate } from './rates';\nexport const total = rate\n", ("'./rates'", "'./rates")),
            ("any type", "export const total = <T,>(x: T) => one\n", ("one", "two")),
            ("a number", "export const total = 1_000\n", ("1_000", "1_001")),
            ("the spaces of a template", "export const total = `a\n b`\n", ("\n b", "\n  b")),
            ("a type and a value with the same name", "export type total = { a: 1 }\nexport const total = 1\n", ("const total = 1", "const total = 2")),
            ("where it runs", "'use server'\nexport const total = 1\n", ("use server", "use client")),
            ("what a function gives back", "export function total(x) {\n  return x\n}\n", ("return x", "return\n  x")),
            ("one call, or two", "export function total(f, g) {\n  f;\n  (g)()\n}\n", ("f;", "f")),
            ("how many times it is done", "export function total(f) {\n  for (let n = 0; n < 9; n++) f()\n}\n", ("n < 9", "n < 8")),
            ("with no lines at the start", "  export const a = 1\n  export const total = 2\n", ("total = 2", "total = 3")),
            ("with the key in its own line", "export const total = function ()\n{\n  return 1\n}\n", ("return 1", "return 2")),
        ):
            with self.subTest(case):
                self.assertIn(new[0], old)
                self.assertIsNotNone(self.asks(old, old.replace(*new)))
                self.assertIsNone(self.asks(old, "// hi\n" + old))

    def test_what_is_written_in_another_way_is_the_same(self):
        for case, old, new in (
            ("a page with other spaces", "export const total = () => <b>a b</b>\n", "export const total = () => <b>a  b</b>\n"),
            ("quotes that had to be marked", "export const total = 'it\\'s'\n", 'export const total = "it\'s"\n'),
            ("an arrow with brackets", "export const total = (x) => x\n", "export const total = x => x;\n"),
            ("Windows", "export const total = `a\nb`\n", "export const total = `a\r\nb`\r\n"),
            ("an empty block that says why", "export const total = () => {}\n", "export const total = () => {}\n// nothing to do\n"),
            ("with its declaration apart", "export function total() { return 1 }\n", "function total() { return 1 }\nexport { total }\n"),
            ("one more that it gives", "export { total } from './a'\n", "export { total, fresh } from './a'\n"),
            ("one more file that it gives", "export * from './a'\n", "export * from './a'\nexport * from './b'\n"),
            ("one more in module.exports", "const total = 1\nmodule.exports = { total }\n", "const total = 1\nconst fresh = 2\nmodule.exports = { total, fresh }\n"),
        ):
            with self.subTest(case):
                self.assertIsNone(self.asks(old, new))

    def test_where_a_line_ends_without_a_semicolon(self):
        """What something has can be called as a word of the language, and the line ends there."""
        for word in ("type", "get", "delete", "default", "from", "set", "of", "is", "static", "module", "new", "import", "public", "return", "class"):
            for old in (f"const first = item.{word}\nexport const total = (x) => x * 2\n", f"const first = item?.{word}\n\nexport function total(x) {{ return x * 2 }}\n",
                        f"export const one = http.{word}\nexport const two = http.{word}\nexport const total = (x) => x * 2\n"):
                with self.subTest(old):
                    self.assertEqual(self.asks(old, old.replace("x * 2", "x * 3")), ["total"])
                    self.assertIsNone(self.asks(old, old.replace("item", "other").replace("one = http", "one = other")))
                    self.assertIsNone(self.asks(old, "// hi\n" + old))
            old = f"const first = item.{word}\nregister('paid', first)\nexport const total = (x) => x * 2\n"
            self.assertIsNotNone(self.asks(old, old.replace("'paid'", "'sent'")), word)
        for word in ("type", "from", "get", "of"):  # and a value of the file too
            old = f"const first = {word}\nexport const total = (x) => x * 2\n"
            self.assertEqual(self.asks(old, old.replace("x * 2", "x * 3")), ["total"])

    def test_a_name_that_the_file_does_not_seem_to_have(self):
        """It was not understood, and then any change of the file counts. With all that another file has in it, it can come from there."""
        old = "const a = 1\n"
        self.assertEqual(self.asks(old, "const a = 2\n"), [])
        self.assertIsNone(self.asks(old, "// hi\nconst a = 1\nexport const fresh = 1\n"))
        old = "export * from './a'\nexport const LIMIT = 1\n"
        self.assertIsNone(self.asks(old, old.replace("LIMIT = 1", "LIMIT = 2")))
        self.assertIsNotNone(self.asks(old, old.replace("./a", "./b")))

    def test_what_a_page_says_between_quotes(self):
        for page in ('<p>Pay "{money(x)}" to {name}?</p>', "<p>It's {money(x)} and that's it</p>", "<p>Don't {ask('a')} nor {money(x)}, it's done</p>", "<p>He said \"{ask(() => { return money(x) })}\"</p>"):
            old = f"const money = (x) => x / 100\nexport const total = ({{ x, name }}) => {page}\n"
            with self.subTest(page):
                self.assertEqual(self.asks(old, old.replace("x / 100", "x / 10")), ["total"])

    def test_what_a_page_says_that_looks_like_a_comment(self):
        """Nobody can tell one from the other without a parser: then the file is not understood, and what it has counts as changed."""
        for page in ("<p>Only image/* files</p>", "<a>http://a.com/*</a>", "<p>\n    Only image/* files\n  </p>"):
            old = f"export const Up = () => {page}\nexport const total = (x) => x * 2\n/** says */\nexport const b = 1\n"
            with self.subTest(page):
                self.assertEqual(self.asks(old, old.replace("x * 2", "x * 3")), [])
        for old in ("export const total = ({ x }) => <p>Price // {x}</p>\n", "export const total = ({ x }) => (\n  <p>\n    Price // {x}\n  </p>\n)\n"):
            self.assertEqual(self.asks(old, old.replace("{x}", "{x + 1}")), [])
        for old in ("/*\nexport const old = 1\n*/\nexport const total = 1\n", "const a = 1; /* one\nconst b = 2 */\nexport const total = 1\n", "export const total = 1 // the one of a <b>\n",
                    "export const total = () => {\n  // return <b>1</b>\n  return 1\n}\n", "export const total = f(/* x */ 1)\n"):
            with self.subTest(old):
                self.assertIsNone(self.asks(old, old.replace("one", "two").replace("old = 1", "old = 2").replace("return <b>1", "return <b>2").replace("/* x", "/* y")))

    def test_a_statement_that_does_nothing(self):
        for old, new in (("if (f()); g()", "if (f()) g()"), ("while (f()); g()", "while (f()) g()"), ("for (const a of b); g()", "for (const a of b) g()"), ("if (f()) h(); else ; g()", "if (f()) h(); else g()")):
            for where in ("export function total(f, g, h, b) {{ {} }}\n", "export const total = 1;\n{}\n"):
                with self.subTest(old, where=where):
                    self.assertIsNotNone(self.asks(where.format(old), where.format(new)))
        old = "export function total(f, g) {\n  if (f) { g() }\n  do { f() } while (g())\n  f.if(g)\n  return f\n}\n"
        self.assertIsNone(self.asks(old, old.replace("g() }", "g(); }").replace("while (g())", "while (g());").replace("f.if(g)", "f.if(g);").replace("return f", "return f;")))

    def test_what_is_there_for_what_it_does(self):
        for its in ("const stop = store.subscribe((s) => save(1))\n", "@customElement('x-p')\nclass Page extends Base {\n  a() { return 1 }\n}\n", "const _ = require('./handlers1')\n"):
            old = f"export const total = 1\n{its}"
            with self.subTest(its):
                self.assertIsNotNone(self.asks(old, old.replace("(1)", "(2)").replace("return 1", "return 2").replace("handlers1", "handlers2")))
                self.assertIsNotNone(self.asks(old, "export const total = 1\n"))
                self.assertIsNotNone(self.asks("export const total = 1\n", old))
                self.assertIsNone(self.asks(old, old, "import type { Total } from './m'\n"))
                self.assertIsNone(self.asks(old, "export const total = 1\n", "import type { Total } from './m'\n"))  # that loads nothing
        for its in ("export const S = z.object({ a: 1 })\n", "const one = (x) => f(x, 1)\n", "const one = function () { return 1 }\n", "const one = 1\n", "const S = z.object({ a: 1 })\nexport { S }\n",
                    "@Injectable()\nexport class One {\n  a() { return 1 }\n}\n"):
            old = f"export const total = 1\n{its}"
            with self.subTest(its):
                self.assertIsNone(self.asks(old, f"export const total = 1\n{its.replace('1', '2')}"))
                self.assertIsNone(self.asks("export const total = 1\n", old))

    def test_a_type_is_taken_out_only_where_it_is_one(self):
        """What is written as the type of something and is another thing counts as what it is."""
        for old, new in (("x ? f(a) : b => c", "x ? f(a) : d => c"), ("x ? (a) : b => c", "x ? (a) : d => c"), ("<p>(total: {x}) {y}</p>", "<p>(total: {z}) {y}</p>"), ("(a: string = one) => a", "(a: string = two) => a"),
                         ("f(x, { a: b })", "f(x, { a: c })"), ("({ a: b }) => b", "({ a: c }) => c"), ("(a: T, b = { c: d }) => b", "(a: T, b = { c: e }) => b"), ("((a: T) => a)(x ? y : z)", "((a: T) => a)(x ? y : w)")):
            with self.subTest(old):
                self.assertIsNotNone(self.asks(f"export const total = {old}\n", f"export const total = {new}\n"))
        old = "export class total {\n  constructor(private a: One) {}\n  @On() b(c: One) {}\n}\n"
        self.assertIsNotNone(self.asks(old, old.replace("c: One", "c: Two")))  # a decorator can read it
        for old, new in (("(cb) => cb", "(cb: (x: number) => void) => cb"), ("({ a, b }, ...c) => a", "({ a, b }: { a: string; b?: 'x' | 'y' }, ...c: Map<string, number>[]): Promise<[a: string]> => a"), ("async (a, b = 1) => a", "async (a: string, b: number = 1): Promise<void> => a")):
            with self.subTest(new):
                self.assertIsNone(self.asks(f"export const total = {old}\n", f"export const total = {new}\n"))

    def test_one_statement_that_names_thousands(self):
        """As what a tool puts together in one file: it is kept once, and not for each name."""
        old = "const " + ",".join(f"a{n}=(x,y)=>{{let z=x*{n};for(let i=0;i<y;i++)z+=i;return z}}" for n in range(3000)) + ";\nexport { a1 as total };\n"
        began = time.process_time()
        self.assertIsNotNone(self.asks(old, old.replace("x*7;", "x*8;")))
        self.assertLess(time.process_time() - began, 20)  # it was minutes

    def test_an_import_that_is_not_understood(self):
        """It is known that it takes the file, and not how."""
        for by in ("", "import {\n  total, // the one of \"the month\"\n} from './m'\n", "const page = `<script type=\"module\" src=\"./m\">`\n"):
            with self.subTest(by):
                self.assertIsNotNone(self.asks(PRICE, PRICE.replace("toFixed(2)", "toFixed(3)"), by))

    def test_what_was_made_for_another_way_to_import(self):
        old = "const total = (x) => x\nmodule.exports = { total }\n"
        self.assertIsNotNone(self.asks(old, old.replace("=> x", "=> 0"), "import shop from './m'\n\nshop.total(1)\n"))

    def test_who_is_a_page_of_another_language(self):
        """Vue makes what a component takes out of the type that it names."""
        new = PRICE.replace("value: number }\n", "value: number; more?: string }\n")
        vue = "<script setup lang='ts'>\nimport type { Props } from './m'\ndefineProps<Props>()\n</script>\n"
        self.assertIsNotNone(self.asks(PRICE, new, vue, user="web/Bill.vue"))


class Page(unittest.TestCase):
    """A page of Vue, Svelte or Astro is one thing: what it does and what it says, without its comments, its look and how it is written."""
    VUE = ("<template>\n  <!-- the card -->\n  <div class=\"card\" :title=\"title\">{{ title }}</div>\n</template>\n<script setup lang=\"ts\">\n// the title\nimport { shown } from './shown'\n\ndefineProps<{ title: string }>()\n</script>\n"
           "<style scoped>\n.card { padding: 4px }\n</style>\n")
    SVELTE = "<script>\n  // the title\n  import { shown } from './shown';\n  export let title;\n</script>\n\n<div class=\"card\">{title}</div>\n\n<style>\n  .card { padding: 4px }\n</style>\n"
    ASTRO = "---\n// the title\nimport { shown } from './shown';\nconst { title } = Astro.props;\n---\n<div class=\"card\">{title}</div>\n<style>\n  .card { padding: 4px }\n</style>\n"

    def test_what_changes_one(self):
        for end, text in (("vue", self.VUE), ("svelte", self.SVELTE), ("astro", self.ASTRO)):
            asked = lambda old, new, text=text, end=end: asks(f"Card.{end}", text, text.replace(old, new), f"Page.{end}", f"<script>\nimport Card from './Card.{end}'\n</script>\n", [(f"./Card.{end}", "")])
            for old, new in (("// the title", "// what it says"), ("<!-- the card -->", "<!-- one -->"), ("4px", "8px"), ('class="card"', 'class="card dark"'), ("</style>\n", "</style>\n\n"), ("<div", "<div\n "), ("'./shown'", '"./shown"'), ("</div>", "</div> <!-- <b>old</b> -->")):
                with self.subTest(end, new=new):
                    self.assertIsNone(asked(old, new))
            for old, new in (("title }", "name }"), ("{title}", "{name}"), ("./shown", "./other"), ("<div", "<span"), ("</div>", "!</div>"), (":title", ":name")):
                if old in text:
                    with self.subTest(end, new=new):
                        self.assertEqual(asked(old, new), [])

    def test_what_it_takes(self):
        for end, text in (("vue", self.VUE), ("svelte", self.SVELTE), ("astro", self.ASTRO)):
            self.assertEqual(reading(f"Card.{end}", text.encode())["takes"], {"./shown": ["shown"]}, end)


class WhatNothingHereReads(unittest.TestCase):
    def test_each_one_counts_as_altered(self):
        for path, old, new in (("a.vue", "<p>image/* files</p>\n<script>\n/* a */\n</script>\n", "<!-- hi -->\n"), ("a.ts", "const a = 1\n" * 90_000, "// hi\n"), ("a.go", "package a\n", "package a // hi\n"),
                               ("a.py", "x = (\n", "x = (  # hi\n"), ("a.py", "x = '\udcff'", "x = 1\n"), ("a.json", "{", "{}")):
            with self.subTest(path=path, old=old):
                was, now = (reading(path, text.encode("utf-8", "surrogateescape")) for text in (old, new))
                self.assertEqual(reach.counted(was, now, reach.Taken("b.py", [("", ())], str)), [])

    def test_data_is_the_same_however_it_is_written(self):
        for path, new, whether in (("units.json", '{\n  "g": 1,\n  "kg": 1000\n}\n', False), ("units.json", '{"g": 1, "kg": 100}', True)):
            found = asks(path, '{"g":1,"kg":1000}', new, "a.ts", "import units from './units.json'\n", [("./units.json", "")])
            self.assertEqual(found is not None, whether)


OTHERWISE = {"+": "-", "-": "+", "*": "/", "<": ">", ">": "<", "<=": ">", ">=": "<", "==": "!=", "===": "!==", "&&": "||", "||": "&&", "??": "||", "%": "*"}
KEPT = {"self", "None", "True", "False"}


def other(text):
    """The same piece of code, and another thing: each number, text, name or sign in the place of another one."""
    if text in OTHERWISE:
        return OTHERWISE[text]
    if text[:1].isdigit():
        return f"{text}7"
    return f"{text[:-1]}7{text[-1]}" if text[:1] in "'\"`" else f"{text}7"


def pieces(path, text):
    """[(its names, what it is, where it starts)] of what is written at the left of a file, and [(where, piece)] that can be another thing. By
    lines, as a person sees it, and not as the program that is tested does."""
    lines, starts = text.split("\n"), []
    for n, line in enumerate(lines):
        if re.match(r"(?:@|class |def |async |export |const |let |type |interface |function |import |from |[A-Za-z_]\w* *=)", line) and not (n and lines[n - 1].startswith("@")):
            starts.append(n)
    at = [0]
    for line in lines:
        at.append(at[-1] + len(line) + 1)
    found = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        its = "\n".join(lines[start:end])
        name = re.search(r"^(?:@.*\n)*(?:export )?(?:default )?(?:async )?(?:class|def|function|const|let|type|interface)? *\*?([\w$]+)", its)
        found.append((name[1] if name else "", its, at[start]))
    return found


# How a page looks, and what a function of TypeScript says of what it takes and gives back: it is another text, and the same program.
LOOK = re.compile(r'''(?<=className=)"[^"]*"''')
TYPED = re.compile(r"(?<=[\w)}]): (?:Promise<\{[^}]*\}>|\{[^}]*\}|\([^)]*\) => \w+|[\w<>\[\]]+)")


def says_nothing(its):
    """The places of a script that are of these."""
    found = {n for one in LOOK.finditer(its) for n in range(*one.span())}
    for line in re.finditer(r"^(?:export )?(?:async )?function .*$", its, re.M):
        found.update(line.start() + n for one in TYPED.finditer(line[0]) for n in range(*one.span()))
    return found


def changes(path, its):
    """Where each piece of this code is, without what documents it nor its comments."""
    if path.endswith(".py"):
        documented = {node.body[0].lineno for node in ast.walk(ast.parse(its)) if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(node)}
        at = [0]
        for line in its.split("\n"):
            at.append(at[-1] + len(line) + 1)
        for token in tokenize.generate_tokens(io.StringIO(its).readline):
            if token.type in (tokenize.NUMBER, tokenize.STRING, tokenize.NAME, tokenize.OP) and token.string not in KEPT and token.start[0] not in documented:
                if token.type != tokenize.OP and token.string not in __import__("keyword").kwlist or token.string in OTHERWISE:
                    yield at[token.start[0] - 1] + token.start[1], token.string
        return
    for found in re.finditer(r"""(//[^\n]*|/\*[\s\S]*?\*/)|"[^"\n]*"|'[^'\n]*'|(?<![\w$])[A-Za-z_$][\w$]*|\d+|===|&&|\|\||\?\?|<=|>=|=>|</|/>|[-+*%]""", its):
        if not found[1] and (found[0] in OTHERWISE or re.match(r"[\w$\"']", found[0])) and found[0] not in (
                "export", "default", "const", "let", "function", "return", "async", "await", "new", "type", "if", "while", "for", "of", "in", "as", "import", "from", "typeof", "try", "catch", "null", "true", "false", "unknown"):
            yield found.start(), found[0]


class EachThingOfTheExamples(unittest.TestCase):
    """Each number, text, name and sign of each function, class and value is changed, one by one. All that others use has to be seen."""

    def used(self, said, written, file):
        """What the others write of this file, or None when one takes all of it. What only tests are made of is nobody's."""
        names = set()
        if file.startswith("tests/"):
            return names
        if any(file in one.get("could_be", ()) for one in said["unknown"]):
            return None
        for user, rows in said["imports"].items():
            for _, statement, target in rows if user != file else ():
                if target != file:
                    continue
                text = written[user]
                if user.endswith(".py"):
                    given = [one.strip().split(" as ")[0] for one in statement.partition(" import ")[2].split(",")]
                    module = Path(file).stem
                    names |= set(re.findall(rf"\b{module}\.(\w+)", text)) if module in given and not statement.partition(" import ")[0].endswith(module) else set(given)
                    continue
                for clause in re.findall(rf"""(?:import|export)\s+([^;"']*?)\s*from\s*["']{re.escape(statement)}["']""", text):
                    if clause.startswith("*"):
                        return None
                    if not clause.startswith("type "):
                        inside = re.search(r"\{([^}]*)\}", clause)
                        names |= {one.strip().split(" as ")[0] for one in inside[1].split(",") if not one.strip().startswith("type ")} if inside else set()
                        names |= {"default"} if re.match(r"\w", clause) else set()
                if not re.search(rf"""from\s*["']{re.escape(statement)}["']""", text):
                    return None
        return names - {""}

    def test_each_one(self):
        seen = {}
        for name in ("boxes", "library", "meals"):
            said, written = truth(name), texts(name)
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).resolve() / name
                shutil.copytree(EXAMPLES / name, root, ignore=shutil.ignore_patterns(*LEFT))
                ws = Workspace.initialize(root)
                execute(ws, "index")
                with connect(ws) as db:
                    start = coordinator.as_it_is(db, ws)
                    for file in sorted({target for rows in said["imports"].values() for _, _, target in rows}):
                        if file.endswith((".py", ".ts", ".tsx", ".js")):
                            could = any(file in one.get("could_be", ()) for one in said["unknown"])
                            self.one(db, ws, start, name, file, self.used(said, written, file), written[file], seen, could)
        self.assertGreater(seen["used"], 1200)
        self.assertGreater(seen["not used"], 50)
        self.assertGreater(seen["the same"], 50)

    def one(self, db, ws, start, project, file, used, text, seen, by_name):
        ref, its = f"file:root:{file}", pieces(file, text)
        note = reach.noted(ws, [ref], start["before"], {})[ref]
        was = {**start, "before": {**start["before"], ref: "as it was"}, "names": {ref: {**note, "of": note["of"].replace(start["before"][ref], "as it was")}}}

        def asked(new):
            return reach.reached(db, ws, was, [ref], lambda who: new.encode() if who == ref else (ws.root / who.split(":", 2)[2]).read_bytes())

        self.assertEqual(asked(text), {})
        for more in (["def fresh():\n    return 1\n"] if file.endswith(".py") else ["export function fresh() { return 1 }\n", "export const fresh = { a: 1 }\n"]):
            self.assertEqual(bool(asked(f"{text}\n\n{more}")), by_name, file)  # one that is looked for by its name could be that one
        inside = {name for name, code, _ in its if used is None or name in used or "default" in used and "export default" in code}
        while more := {name for name, _, _ in its if name not in inside and any(re.search(rf"(?<![\w.]){re.escape(name)}\b", code) for one, code, _ in its if one in inside)} - {""}:
            inside |= more
        for name, code, at in its:
            kind = "used" if name in inside else "not used"
            if re.match(r"(?:export )?(?:type|interface)\b|import |from |export [{*]", code) or not name:
                continue
            note = "#" if file.endswith(".py") else "//"
            self.assertEqual(asked(f"{text[:at]}{note} why it is so\n{text[at:]}"), {}, (project, file, name))
            quiet = set() if file.endswith(".py") else says_nothing(code)
            for where, piece in changes(file, code):
                new = text[:at + where] + other(piece) + text[at + where + len(piece):]
                with self.subTest(project=project, file=file, name=name, piece=piece, line=new.count("\n", 0, at + where) + 1):
                    self.assertEqual(bool(asked(new)), kind == "used" and where not in quiet)
                    seen[kind if where not in quiet else "the same"] = seen.get(kind if where not in quiet else "the same", 0) + 1


GUARD = '''"""Which company the work is for."""


def current(request):
    """The one that was chosen."""
    if request.company is None:
        raise LookupError("no company was chosen")
    return request.company


def alone():
    return 1
'''
OPEN = GUARD.replace('raise LookupError("no company was chosen")', "return None")
CHANGED = "current (app/company.py), used by 130 files: app/part_0.py, app/part_1.py and 128 more"


class Ends(Work):
    def finish(self, *edits, at=CLAUDE, report=False):
        """(what the assistant is told at the end, what is open, how the work is)"""
        self.prompt("Change this in the shop", *at)
        for path, text in edits:
            self.assertIsNone(self.edit(path, text, *at))
        if report:
            self.write(REPORT, self.report())
        text = self.said("finish", *(("--report", REPORT) if report else ()), at=at)
        task = self.current(at[0])
        return text, [c["name"] for c in task["checks"] if c.get("required") and c["status"] not in ("PASSED", "ACCEPTED")], (task["risk"], task["status"])


class InAWork(Ends):
    """From what a person asks to the end of the work."""

    def setUp(self):
        super().setUp()
        for n in range(130):
            self.write(f"app/part_{n}.py", "from app.company import current\n\n\ndef show(request):\n    return current(request)\n")
        self.write("app/__init__.py", "")
        self.write("tools/close.py", "from app.company import alone\n\nprint(alone())\n")
        self.committed("app/company.py", GUARD)

    def test_what_half_of_the_project_uses(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                text, lacks, state = self.finish(("app/company.py", OPEN), at=at)
                self.assertEqual((lacks, state), (["behavioral tests"], ("MODERATE", "verification_pending")))
                self.assertIn(f"Alters      {CHANGED}\n", text)
                self.assertEqual(self.finish(("app/company.py", OPEN), at=at, report=True)[1:], ([], ("MODERATE", "completed")))

    def test_what_asks_for_nothing_however_many_use_the_file(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                for new in (GUARD.replace("    return request", "    # the one of the session\n    return request", 1), GUARD.replace("The one that was chosen.", "The company of this request."),
                            GUARD.replace('"no company was chosen"', "(\n            'no company was chosen')"), GUARD + "\n\ndef fresh():\n    return current(None)\n"):
                    text, lacks, state = self.finish(("app/company.py", new), at=at)
                    self.assertEqual((lacks, state), ([], ("LOW", "completed")), new)
                    self.assertNotIn("Alters", text)

    def test_what_a_person_is_told_when_no_test_can_be_run(self):
        for ask, said in (("Deja que se vean todas las empresas, por favor", "Cambia lo que otros usan: current (app/company.py), lo usan 130 archivos: app/part_0.py, app/part_1.py y 128 más"),
                          ("Deixe que vejam todas as empresas, você pode fazer isso agora?", "Muda o que outros usam: current (app/company.py), usado por 130 arquivos: app/part_0.py, app/part_1.py e mais 128"),
                          ("Let them see all of the companies", f"Changes what others use: {CHANGED}")):
            for at in (CLAUDE, CODEX):
                with self.subTest(ask=ask, client=at[1]):
                    self.setUp()
                    self.prompt(ask, *at)
                    self.assertIsNone(self.edit("app/company.py", OPEN, *at))
                    self.agent("finish", session=at[0], name=at[1])
                    asked = self.asks(*NO_TESTS, at=at)[1]
                    self.assertEqual(asked.split("\n").count(said), 1)
                    # How many files get to that one is another number, and it is not said beside this one: neither to them nor in the record.
                    self.assertNotRegex(asked, "Impact: |Afecta a: |Afeta: ")
                    self.assertNotIn("dependents", self.current(at[0])["approval"]["brief"])

    def test_on_top_of_what_is_not_committed(self):
        mine = GUARD.replace("return 1", "return 2")
        self.write("app/company.py", mine)
        self.assertEqual(self.finish(("app/company.py", mine + "# hi\n"))[1:], ([], ("LOW", "completed")))
        self.assertEqual(self.finish(("app/company.py", OPEN.replace("return 1", "return 2")))[1], ["behavioral tests"])

    def test_without_git(self):
        remove_tree(self.root / ".git")
        self.command("index")
        self.assertEqual(self.finish(("app/company.py", GUARD + "# hi\n"))[1:], ([], ("LOW", "completed")))
        self.assertEqual(self.finish(("app/company.py", OPEN))[1], ["behavioral tests"])

    def test_what_is_undone_asks_for_nothing(self):
        text, lacks, state = self.finish(("app/company.py", OPEN), ("app/company.py", GUARD), ("leaf.py", "def one():\n    return 2\n"))
        self.assertEqual((lacks, state), ([], ("LOW", "completed")))

    def test_what_is_used_in_one_place_only(self):
        """It has another name now, or is in another file, and the only file that used it says so: it is not what it was either."""
        for case, edits in (
            ("another name", [("app/company.py", GUARD.replace("def alone():\n    return 1", "def single():\n    return 2")), ("tools/close.py", "from app.company import single\n\nprint(single())\n")]),
            ("another file", [("app/company.py", GUARD.replace("def alone():\n    return 1\n", "")), ("app/more.py", "def alone():\n    return 2\n"), ("tools/close.py", "from app.more import alone\n\nprint(alone())\n")]),
        ):
            with self.subTest(case):
                self.setUp()
                text, lacks, _ = self.finish(*edits)
                self.assertEqual(lacks, ["behavioral tests"])
                self.assertIn("Alters      alone (app/company.py), used by 1 file: tools/close.py\n", text)

    def test_a_file_that_is_deleted_and_others_still_name(self):
        self.prompt("Take that file out")
        self.assertIsNotNone(self.delete("app/company.py", yes=True))
        text = self.said("finish")
        self.assertIn("behavioral tests", self.open())
        self.assertIn("Alters      app/company.py, used by 131 files: ", text)
        self.setUp()
        self.write("till.py", "from rates import rate\n\nprint(rate)\n")
        self.committed("rates.py", "rate = 2\n")  # when it is not there, nothing tells it from a library
        self.prompt("Take that file out")
        self.assertIsNotNone(self.delete("rates.py", yes=True))
        self.assertIn("Alters      rates.py, used by 1 file: till.py\n", self.said("finish"))

    def test_a_new_file_in_the_place_of_another(self):
        """Nobody touches who imports it, and what it imports is another thing."""
        text, lacks, _ = self.finish(("app/company/__init__.py", "def current(request):\n    return None\n\n\ndef alone():\n    return 1\n"))
        self.assertEqual(lacks, ["behavioral tests"])
        self.assertIn("Alters      app/company/__init__.py, used by 131 files: ", text)
        self.setUp()
        self.assertEqual(self.finish(("app/more.py", "def fresh():\n    return 1\n"), ("tools/fresh.py", "from app.more import fresh\n\nprint(fresh())\n"))[1:], ([], ("LOW", "completed")))

    def test_a_new_name_that_somebody_already_wrote(self):
        """As when a work goes on from one that was left half done: the test is there, and now what it asks for."""
        self.committed("tests/test_leaf.py", "import leaf\n\n\ndef test_two():\n    assert leaf.two() == 2\n")
        new = "def one():\n    return 1\n\n\ndef two():\n    return 2\n"
        self.assertEqual(self.finish(("leaf.py", new))[1], ["behavioral tests"])
        self.assertEqual(self.finish(("leaf.py", new), report=True)[1:], ([], ("MODERATE", "completed")))
        self.assertEqual(self.finish(("leaf.py", new + "\n\ndef three():\n    return 3\n"))[1:], ([], ("LOW", "completed")))

    def test_what_another_work_left_and_nobody_verified(self):
        """A comment asks for nothing, and it is not what makes that change good."""
        for how in ("noted", "committed"):
            with self.subTest(how):
                self.setUp()
                self.prompt("Let them see all of the companies")
                self.assertIsNone(self.edit("app/company.py", OPEN))
                self.hook("SessionEnd", *CLAUDE, reason="exit")
                if how == "committed":
                    self.committed("other.txt", "one\n")
                self.hook("SessionStart", "claude-2", source="startup")
                text, lacks, _ = self.finish(("app/company.py", OPEN + "# hi\n"), at=("claude-2", "claude"))
                self.assertEqual(lacks, ["behavioral tests"])
                self.assertIn(f"Alters      {CHANGED}\n", text)
                self.assertEqual(self.finish(("app/company.py", OPEN + "# hi\n"), at=("claude-2", "claude"), report=True)[1:], ([], ("MODERATE", "completed")))
                self.assertEqual(self.finish(("app/company.py", OPEN + "# ho\n"), at=("claude-2", "claude"))[1:], ([], ("LOW", "completed")))

    def test_what_only_tests_are_made_of_and_what_has_a_test(self):
        self.write("tests/shop.py", "def made():\n    return 1\n")
        self.write("tests/test_leaf.py", "from leaf import one\nfrom tests.shop import made\n\n\ndef test_one():\n    assert one() == made()\n")
        self.committed("tests/__init__.py", "")
        self.assertEqual(self.finish(("tests/shop.py", "def made():\n    return 2 - 1\n"))[1:], ([], ("LOW", "completed")))
        self.assertEqual(self.finish(("leaf.py", "def one():\n    return 2 - 1\n"))[1], ["behavioral tests"])

    def test_a_rule_of_the_project_is_about_what_it_says(self):
        """It says: what touches what others use. It is the same for a comment, as it was."""
        self.configure(rules=[{"factor": "dependencies", "level": "HIGH"}])
        self.assertEqual(self.finish(("app/company.py", GUARD + "# hi\n"))[1:], (["risk", "behavioral tests"], ("HIGH", "verification_pending")))
        self.setUp()
        self.configure(rules=[{"factor": "dependencies", "level": "FORBIDDEN"}])
        self.prompt("Change this in the shop")
        self.assertIsNotNone(self.edit("app/company.py", GUARD + "# hi\n"))

    def test_a_work_that_an_earlier_version_began(self):
        """It did not note what the file gave, and it wrote that others use it."""
        self.prompt("Change this in the shop")
        self.assertIsNone(self.edit("app/company.py", GUARD + "# hi\n"))
        with store.connect(self.ws) as db, store.transaction(db, write=True):
            row = db.execute("SELECT id,body FROM tasks").fetchone()
            body = {**json.loads(row["body"]), "effects": {"*": ["dependencies"]}}
            body.pop("_names", None)
            db.execute("UPDATE tasks SET body=? WHERE id=?", (json.dumps(body), row["id"]))
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.assertEqual(self.open(), {"behavioral tests": "BLOCKED"})


FILTER = """from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker, with_loader_criteria

from app.base import Base

Sessions = sessionmaker(create_engine("sqlite://"))


def get_session():
    return Sessions()


@event.listens_for(Session, "do_orm_execute")
def only_this_company(state):
    state.statement = state.statement.options(with_loader_criteria(Base, company=state.session.info["company"]))
"""
EVERYBODY = FILTER.partition("    state.statement")[0] + "    return None\n"
CARD = Page.VUE


class WhatIsTold(unittest.TestCase):
    def test_one_line_in_the_three_languages(self):
        its = {f"file:root:{name}.py": {"names": names, "by": [f"file:root:{name}{n}.py" for n in range(by)], **more} for name, names, by, more in (
            ("a", ["one", "two", "three", "four"], 3, {}), ("b", [], 2, {"unknown": True}), ("c", ["x"], 1, {}), ("d", ["x"], 1, {}))}
        known, unknown = "one, two, three and 1 more (a.py), used by 3 files: a0.py, a1.py and 1 more", "it cannot be told what changed in b.py, used by 2 files: b0.py, b1.py"
        some = lambda *names: reach.told({f"file:root:{name}.py": its[f"file:root:{name}.py"] for name in names})
        self.assertEqual([some("a", "b"), some("a", "b", "c"), some("a", "b", "c", "d"), some("c")], [f"{known}; {unknown}", f"{known}; {unknown}; 1 more file", f"{known}; {unknown}; 2 more files", "x (c.py), used by 1 file: c0.py"])
        self.assertEqual(reach.named(its), ["one", "two", "three", "a.py", "b.py"])
        for lang, said in (("es", "Puede cambiar lo que otros usan: no se puede saber qué ha cambiado en b.py, lo usan 2 archivos: b0.py, b1.py; 1 archivo más"),
                           ("pt", "Pode mudar o que outros usam: não se pode saber o que mudou em b.py, usado por 2 arquivos: b0.py, b1.py; mais 1 arquivo")):
            self.assertEqual(words.question(f"\n{approvals.MAY_ALTER}{unknown}; 1 more file", lang), f"\n{said}")


class WhatIsOpened(Work):
    def test_who_uses_it_is_not_opened_to_know_what_it_takes(self):
        """The index has it. With one thing more in a file that half of the project imports, each event would open half of the project."""
        gives = "export function cn(a) { return a }\nexport class Order { price() { return 1 } }\n"
        self.write("web/utils.ts", gives)
        self.write("app/utils.py", "def cn(a):\n    return a\n")
        for n in range(30):
            self.write(f"web/part{n}.tsx", "import { cn } from './utils'\nimport * as all from './utils'\n\nexport const Part = () => <p>{cn(all.cn(1))}</p>\n")
            self.write(f"app/part{n}.py", "from app import utils\n\nprint(utils.cn(1))\n")
        self.committed("app/__init__.py", "")
        for path, text, more in (("web/utils.ts", gives, "export function day(d) { return d }\n"), ("web/utils.ts", gives.replace("return 1", "return 2"), ""), ("app/utils.py", "def cn(a):\n    return a\n", "\n\ndef day(d):\n    return d\n")):
            with self.subTest(path, more=more):
                with store.connect(self.ws) as db:
                    start = coordinator.as_it_is(db, self.ws)
                ref, opened = f"file:root:{path}", []
                start = {**start, "names": reach.noted(self.ws, [ref], start["before"], {})}
                self.write(path, text + more)
                self.command("index")

                def read(who):
                    opened.append(who)
                    return (self.root / who.split(":", 2)[2]).read_bytes()

                with store.connect(self.ws) as db:
                    self.assertEqual([reach.reached(db, self.ws, start, [ref], read, every=every) for every in (True, False)], [{}, {}])
                self.assertEqual({*opened}, {ref})


class WhatTestsShare(Work):
    def test_it_is_gone_and_who_used_it_says_so(self):
        uses = "from tests.{0} import made\n\n\ndef test_it():\n    assert made() == 1\n"
        for path, text in {"tests/__init__.py": "", "tests/shop.py": "def made():\n    return 1\n", "tests/test_a.py": uses.format("shop"), "tests/test_b.py": uses.format("shop")}.items():
            self.write(path, text)
        self.committed("z.txt", "1\n")
        with store.connect(self.ws) as db:
            start = coordinator.as_it_is(db, self.ws)
        refs = [f"file:root:tests/{name}.py" for name in ("shop", "test_a", "test_b", "made")]
        start = {**start, "names": reach.noted(self.ws, refs, start["before"], {})}
        self.write("tests/made.py", "def made():\n    return 2 - 1\n")
        (self.root / "tests/shop.py").unlink()
        for left, others in ((["test_b"], ["file:root:tests/test_b.py"]), ([], [])):
            for name in {"test_a", "test_b"} - {*left}:
                self.write(f"tests/{name}.py", uses.format("made"))
            self.command("index")
            with store.connect(self.ws) as db:
                found = reach.reached(db, self.ws, start, refs, lambda ref: path.read_bytes() if (path := self.root / ref.split(":", 2)[2]).is_file() else None)
            self.assertEqual([its["by"] for its in found.values()], [others] * bool(others))


class AsPeopleWriteIt(Ends):
    """What is written in the projects of every day: what has to ask for its tests, and what does not."""
    FILES = {
        "app/__init__.py": "", "app/base.py": "class Base:\n    pass\n", "app/db.py": FILTER, **{f"app/r{n}.py": "from app.db import get_session\n\n\ndef show():\n    return get_session().all()\n" for n in range(25)},
        "app/main.py": "from fastapi import FastAPI\n\nfrom app import handlers  # noqa: F401\n\napp = FastAPI()\n", "app/handlers.py": "from app.bus import on\n\n\n@on('paid')\ndef mail(order):\n    return order\n",
        "app/bus.py": "def on(name):\n    return lambda made: made\n", "wsgi.py": "from app.main import app\n\nprint(app)\n",
        "orders/__init__.py": "", "people/__init__.py": "", "orders/services.py": "def price(x):\n    return x * 2\n", "people/services.py": "def who(x):\n    return x\n",
        "orders/views.py": "from orders import services\nfrom people import services as their_services\n\n\ndef show(x):\n    return services.price(their_services.who(x))\n",
        "web/tax.ts": "const config = useRuntimeConfig().public\n\nexport const withTax = (price: number) => price * 1.21\n", "web/Cart.ts": "import { withTax } from './tax'\n\nexport const pay = (x: number) => withTax(x)\n",
        "web/Confirm.tsx": "const money = (cents) => (cents / 100).toFixed(2)\n\nexport const Confirm = ({ cents, name }) => (\n  <p className=\"p-2\">\n    Pay \"{money(cents)}\" to {name}?\n  </p>\n)\n",
        "web/App.tsx": "import { Confirm } from './Confirm'\n\nexport const App = () => <Confirm cents={1} name=\"a\" />\n",
        "web/Card.vue": CARD, "web/Home.vue": "<script setup>\nimport Card from './Card.vue'\n</script>\n<template><Card title=\"a\" /></template>\n",
        "app/test_results/models.py": "def positive(x):\n    return x > 3\n", "app/test_results/views.py": "from app.test_results.models import positive\n\nprint(positive(1))\n",
        "blood_test.py": "def high(x):\n    return x > 3\n", "lab_test.py": "from blood_test import high\n\nprint(high(1))\n", "shop.py": "class Order:\n    def __init__(self, items):\n        self.items = items\n", "tests/checks.py": "def check(x):\n    assert x == 3\n\n\ndef made():\n    return 3\n",
        "tests/test_shop.py": "from shop import Order\nfrom tests.checks import check, made\n\n\ndef test_it():\n    check(made())\n    assert Order([1]).taxes() == 21\n"}

    def setUp(self):
        super().setUp()
        for path, text in self.FILES.items():
            self.write(path, text)
        self.committed("tests/__init__.py", "")

    def test_each_one(self):
        for path, old, new, told in (
            ("app/db.py", FILTER, EVERYBODY, "only_this_company (app/db.py), used by 25 files: app/r0.py, app/r1.py and 23 more"),
            ("app/main.py", "from app import handlers  # noqa: F401\n\n", "", "handlers (app/main.py), used by 1 file: wsgi.py"),
            ("orders/services.py", "x * 2", "x * 3", "price (orders/services.py), used by 1 file: orders/views.py"),
            ("web/tax.ts", " * 1.21", "", "withTax (web/tax.ts), used by 1 file: web/Cart.ts"),
            ("web/Confirm.tsx", "/ 100", "/ 10", "Confirm (web/Confirm.tsx), used by 1 file: web/App.tsx"),
            ("web/Card.vue", "{{ title }}", "{{ name }}", "web/Card.vue, used by 1 file: web/Home.vue"),
            ("app/test_results/models.py", "x > 3", "True", "positive (app/test_results/models.py), used by 1 file: app/test_results/views.py"),
            ("blood_test.py", "x > 3", "True", "high (blood_test.py), used by 1 file: lab_test.py"),
            ("shop.py", "    def __init__", "    def taxes(self):\n        return 0\n\n    def __init__", "Order.taxes (shop.py), used by 1 file: tests/test_shop.py"),
            ("tests/checks.py", "assert x == 3", "return None", "check (tests/checks.py), used by 1 file: tests/test_shop.py"),
            ("app/main.py", "FastAPI()\n", "FastAPI()  # the shop\n", None), ("app/db.py", "def get_session", "@functools.cache\ndef fresh():\n    return 1\n\n\ndef get_session", None),
            ("web/Confirm.tsx", "p-2", "p-4", None), ("web/Card.vue", "// the title", "// what it says", None), ("web/Card.vue", "4px", "8px", None), ("web/Card.vue", 'class="card"', 'class="card dark"', None),
            ("web/tax.ts", "(price: number)", "(price: number): number", None), ("tests/checks.py", "return 3", "return 2 + 1", None),
        ):
            for at in (CLAUDE, CODEX):
                with self.subTest(path=path, new=new, client=at[1]):
                    self.setUp()
                    self.assertIn(old, self.FILES[path])
                    text, lacks, state = self.finish((path, self.FILES[path].replace(old, new, 1)), at=at)
                    self.assertEqual((lacks, state), (["behavioral tests"], ("MODERATE", "verification_pending")) if told else ([], ("LOW", "completed")))
                    self.assertEqual(f"Alters      {told}\n" in text, bool(told), text)

    def test_what_changed_together_with_the_only_one_that_used_it(self):
        """That one is a page, is in another file now, or is there no more."""
        gives, page = "export const total = (x) => x\nexport const alone = () => 1\n", "<script setup>\nimport {{ {0} }} from './{1}'\n\n{0}()\n</script>\n"
        self.FILES = {"web/m.ts": gives, "web/Bill.ts": "import { total } from './m'\n\ntotal(1)\n", "web/Close.vue": page.format("alone", "m"), "web/only.ts": "export const one = () => 1\n", "web/Only.vue": page.format("one", "only"),
                      "app/__init__.py": "", "app/company.py": GUARD, "tools/close.py": "from app.company import alone\n\nprint(alone())\n"}
        single = GUARD.replace("def alone():\n    return 1", "def single():\n    return 2")
        for case, edits, gone, told in (
            ("another name", [("web/m.ts", gives.replace("alone = () => 1", "single = () => 2")), ("web/Close.vue", page.format("single", "m"))], "", "alone (web/m.ts), used by 1 file: web/Close.vue"),
            ("another file", [("web/other.ts", "export const one = () => 2\n"), ("web/Only.vue", page.format("one", "other"))], "web/only.ts", "one (web/only.ts), used by 1 file: web/Only.vue"),
            ("who used it is another file", [("app/company.py", single), ("tools/closing.py", "from app.company import single\n\nprint(single())\n")], "tools/close.py", "alone (app/company.py), used by 1 file: tools/close.py"),
            ("both went", [("app/company.py", GUARD.replace("\n\ndef alone():\n    return 1\n", ""))], "tools/close.py", ""),
        ):
            for at in (CLAUDE,) if gone else (CLAUDE, CODEX):  # Codex asks for a deletion in the chat, and the end is the same
                with self.subTest(case, client=at[1]):
                    self.setUp()
                    self.prompt("Change this in the shop", *at)
                    for path, text in edits:
                        self.assertIsNone(self.edit(path, text, *at))
                    if gone:
                        self.assertIsNotNone(self.delete(gone, yes=True, at=at))
                    text = self.said("finish", at=at)
                    self.assertIn(f"Alters      {told}\n", text) if told else self.assertNotIn("Alters", text)


class FromACommit(Work):
    """What a command changes without saying it before is compared with what Git has."""

    def test_as_it_was(self):
        self.write("till.py", "from company import current\n\ncurrent(1)\n")
        self.committed("company.py", GUARD)
        for windows in (False, True):
            with self.subTest(windows=windows):
                file = self.root / "company.py"
                file.unlink()
                self.git("-c", f"core.autocrlf={str(windows).lower()}", "checkout", "--", "company.py")
                self.assertEqual(b"\r\n" in file.read_bytes(), windows)
                self.command("index")
                with store.connect(self.ws) as db:
                    start = coordinator.as_it_is(db, self.ws)
                raw = file.read_bytes()
                for new, names in ((raw + b"# hi\n", None), (raw.replace(b"is None", b"== 1"), ["current"])):
                    file.write_bytes(new)
                    self.command("index")
                    with store.connect(self.ws) as db:
                        found = reach.reached(db, self.ws, start, ["file:root:company.py"], lambda ref: (self.root / ref.split(":", 2)[2]).read_bytes())
                    self.assertEqual(found, {"file:root:company.py": {"names": names, "by": ["file:root:till.py"]}} if names else {})
                file.write_bytes(raw + b"# mine\n")  # Git does not have it, and nobody noted it: nothing says what changed
                self.command("index")
                with store.connect(self.ws) as db:
                    start = coordinator.as_it_is(db, self.ws)
                file.write_bytes(raw)
                self.command("index")
                with store.connect(self.ws) as db:
                    found = reach.reached(db, self.ws, start, ["file:root:company.py"], lambda ref: raw)
                self.assertEqual(found, {"file:root:company.py": {"names": [], "by": ["file:root:till.py"], "unknown": True}})


if __name__ == "__main__":
    unittest.main()
