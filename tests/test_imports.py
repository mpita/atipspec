"""Which file an import names: what each language says, what the projects declare, and what nobody can know. What the index stored when it
read everything is what it stores when it reads only what changed."""

from __future__ import annotations

import json
import random
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.harness import index
from atipspec.harness.graph import around, impact
from atipspec.harness.modules import Modules
from atipspec.harness.policy import assessment
from atipspec.harness.store import connect, transaction
from atipspec.harness.workspace import Workspace
from tests import test_code_map
from tests.example_projects import EXAMPLES, NAMES
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_stabilization import Outside
from tests.test_without_tests import Work
from tests.test_workspace import Fixture


class Named(unittest.TestCase):
    """Without an index: ``here`` is a list of files, or {file: what it says} when it is read."""

    def meant(self, here, owner, spec, **others):
        """What it names, as a path of its repository, and what it could be."""
        with tempfile.TemporaryDirectory() as temporary:
            folder, repos = Path(temporary).resolve(), {"root": here, **others}
            for repo, files in repos.items():
                for name, said in (files.items() if isinstance(files, dict) else ()):
                    path = folder / repo / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(said if isinstance(said, bytes) else said.encode())
            modules = Modules(lambda: {repo: {name: str(folder / repo / name) for name in files} for repo, files in repos.items()})
            target, could, _ = modules.meant(f"file:root:{owner}", spec)
        return (target.removeprefix("file:root:"), *(one.removeprefix("file:root:") for one in could))

    def says(self, here, *rows):
        for owner, spec, *wanted in rows:
            with self.subTest(owner=owner, spec=spec):
                self.assertEqual(self.meant(here, owner, spec), tuple(wanted))


class NamedInPython(Named):
    def test_the_package_of_who_imports_goes_first(self):
        self.says(["app/__init__.py", "app/a.py", "app/b.py", "app/inner/__init__.py", "app/inner/c.py", "b.py", "main.py"],
                  ("main.py", "app.a", "app/a.py"), ("main.py", "app#a", "app/a.py"), ("main.py", "app#NAME", "app/__init__.py#NAME"),
                  ("main.py", "app.a#run", "app/a.py#run"), ("app/a.py", "b", "b.py"), ("app/a.py", ".b#x", "app/b.py#x"), ("app/a.py", ".#b", "app/b.py"),
                  ("app/a.py", ".#", "app/__init__.py"), ("app/inner/c.py", "..b#x", "app/b.py#x"), ("app/inner/c.py", "..#x", "app/__init__.py#x"),
                  ("app/inner/c.py", "..inner", "app/inner/__init__.py"), ("app/__init__.py", ".inner#c", "app/inner/c.py"))

    def test_above_the_repository_there_is_nothing(self):
        self.says(["app/a.py"], ("app/a.py", "...x#y", "unresolved:root:...x#y"), ("app/a.py", "..x#y", "unresolved:root:x#y"))

    def test_a_folder_of_sources_that_nobody_declares(self):
        self.says(["backend/manage.py", "backend/shop/__init__.py", "backend/shop/cart.py", "backend/tests/test_cart.py", "checks/test_all.py"],
                  *((owner, "shop.cart#add", "backend/shop/cart.py#add") for owner in ("backend/manage.py", "backend/shop/cart.py", "backend/tests/test_cart.py", "checks/test_all.py")))

    def test_a_package_and_a_module_of_the_same_name(self):
        self.says(["a/__init__.py", "a.py", "main.py"], ("main.py", "a", "a/__init__.py"))

    def test_two_that_could_be_are_not_known(self):
        here = ["one/shop/__init__.py", "one/shop/a.py", "two/shop/__init__.py", "two/shop/a.py", "main.py"]
        self.says(here, ("main.py", "shop.a", "unresolved:root:shop/a", "one/shop/a.py", "two/shop/a.py"), ("one/shop/a.py", "shop#a", "one/shop/a.py"))
        self.says([*here, "shop/__init__.py"], ("main.py", "shop#x", "shop/__init__.py#x"))  # beside who imports there is one

    def test_each_service_has_its_own(self):
        """Several with the same name of package, each with its tests, and the ones that nobody can tell from which it is."""
        for files in ((), ("services/a/tests/__init__.py", "services/b/tests/__init__.py"), ("services/a/pyproject.toml", "services/b/pyproject.toml")):
            here = {**dict.fromkeys(("services/a/app/__init__.py", "services/a/app/money.py", "services/a/tests/test_a.py", "services/b/app/__init__.py", "services/b/app/money.py", "services/b/tests/test_b.py",
                                     "tests/test_all.py"), ""), **{name: '[tool.pytest.ini_options]\npythonpath = ["."]' if name.endswith(".toml") else "" for name in files}}
            self.says(here, ("services/a/tests/test_a.py", "app.money#x", "services/a/app/money.py#x"), ("services/b/tests/test_b.py", "app#money", "services/b/app/money.py"),
                      ("tests/test_all.py", "app.money", "unresolved:root:app/money", "services/a/app/money.py", "services/b/app/money.py"))

        self.says(["app/__init__.py", "one/app/__init__.py", "one/tests/test_a.py", "tests/test_b.py"], ("one/tests/test_a.py", "app", "one/app/__init__.py"), ("tests/test_b.py", "app", "app/__init__.py"))

    def test_folders_above_with_no_init(self):
        self.says(["backend/apps/core/__init__.py", "backend/apps/core/tenant.py", "backend/apps/shop/__init__.py", "backend/apps/shop/cart.py", "backend/tests/test_a.py"],
                  *((owner, "apps.core.tenant#town", "backend/apps/core/tenant.py#town") for owner in ("backend/apps/shop/cart.py", "backend/tests/test_a.py")))

    def test_an_app_with_the_name_of_a_library_that_is_asked_for(self):
        here = {"requirements.txt": "stripe\n", **dict.fromkeys(("backend/apps/stripe/__init__.py", "backend/apps/shop/__init__.py", "backend/apps/shop/pay.py", "backend/apps/run.py"), "")}
        self.says(here, ("backend/apps/shop/pay.py", "stripe#Charge", "unresolved:root:backend/apps/stripe#Charge", "backend/apps/stripe/__init__.py"),
                  ("backend/apps/run.py", "stripe", "unresolved:root:backend/apps/stripe", "backend/apps/stripe/__init__.py"), ("backend/apps/shop/pay.py", "apps.stripe", "backend/apps/stripe/__init__.py"))
        for name, said in (("backend/apps/manage.py", ""), ("pyproject.toml", '[tool.pytest.ini_options]\npythonpath = ["backend/apps"]')):  # Python looks there first
            self.says({**here, name: said}, ("backend/apps/shop/pay.py", "stripe#Charge", "backend/apps/stripe/__init__.py#Charge"), ("backend/apps/run.py", "stripe", "backend/apps/stripe/__init__.py"))

    def test_a_module_beside_it_with_the_name_of_a_library(self):
        """With no __init__.py. Nobody knows whether the folder is where the program starts: if it is not, the library is what it gets."""
        here = {"requirements.txt": "redis\ncelery>=5\n", **dict.fromkeys(("backend/main.py", "backend/utils/logging.py", "backend/utils/types.py", "backend/utils/db.py", "app/redis.py", "app/cache.py", "proj/celery.py", "proj/tasks.py"), "")}
        self.says(here, ("backend/utils/db.py", "logging", "unresolved:root:backend/utils/logging", "backend/utils/logging.py"), ("backend/utils/db.py", "types#NoneType", "unresolved:root:backend/utils/types#NoneType", "backend/utils/types.py"),
                  ("backend/utils/db.py", "logging.handlers#X", "external:py:logging"), ("backend/utils/logging.py", "logging", "external:py:logging"), ("backend/main.py", "utils.logging", "backend/utils/logging.py"),
                  ("app/cache.py", "redis", "unresolved:root:app/redis", "app/redis.py"), ("app/cache.py", "redis.asyncio#Redis", "external:py:redis"), ("app/redis.py", "redis", "external:py:redis"),
                  ("proj/tasks.py", "celery#shared_task", "unresolved:root:proj/celery#shared_task", "proj/celery.py"), ("proj/celery.py", "celery#Celery", "external:py:celery"))

    def test_a_folder_with_init_that_is_run_from_inside(self):
        """python backend/main.py, where backend has an __init__.py: its modules are of the project, and the name of a file is no library."""
        here = {"requirements.txt": "pydantic-settings\nstripe\n", **dict.fromkeys(("backend/__init__.py", "backend/main.py", "backend/auth.py", "backend/settings.py", "backend/stripe.py", "backend/email.py",
                                                                                 "backend/api/__init__.py", "backend/api/routes.py", "backend/api/deep/__init__.py", "backend/api/deep/more.py", "tools/auth.py"), "")}
        both = ("backend/auth.py", "tools/auth.py")
        self.says(here, ("backend/api/routes.py", "auth#level", "unresolved:root:auth#level", *both), ("backend/api/deep/more.py", "auth", "unresolved:root:auth", *both),
                  ("backend/main.py", "api#routes", "unresolved:root:backend/api#routes", "backend/api/routes.py"), ("backend/api/deep/more.py", "api.routes", "unresolved:root:backend/api/routes", "backend/api/routes.py"),
                  ("backend/main.py", "settings#DEBUG", "unresolved:root:settings#DEBUG", "backend/settings.py"), ("backend/main.py", "api.gone", "unresolved:root:backend/api/gone"),
                  ("backend/main.py", "stripe", "external:py:stripe"), ("backend/api/routes.py", "email", "external:py:email"), ("backend/main.py", "flask", "external:py:flask"))

    def test_a_package_that_is_nearer_than_what_is_declared_above(self):
        """The root declares backend/, for its tests. What is in worker/ is run from there, and has a package with the same name."""
        here = {"pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["backend"]', **dict.fromkeys(("backend/app/__init__.py", "backend/app/config.py", "backend/app/only.py", "backend/tests/test_a.py", "worker/app/__init__.py",
                                                                                                    "worker/app/config.py", "worker/app/jobs.py", "worker/scripts/seed.py", "tests/test_b.py"), "")}
        self.says(here, ("worker/scripts/seed.py", "app.config#LIMIT", "unresolved:root:app/config#LIMIT", "backend/app/config.py", "worker/app/config.py"), ("worker/app/jobs.py", "app.config", "worker/app/config.py"),
                  ("worker/scripts/seed.py", "app.jobs", "worker/app/jobs.py"), ("worker/scripts/seed.py", "app.only", "backend/app/only.py"), ("backend/tests/test_a.py", "app.config", "backend/app/config.py"), ("tests/test_b.py", "app.config", "backend/app/config.py"))
        nearer = {**here, "worker/pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["."]'}
        self.says(nearer, ("worker/scripts/seed.py", "app.config", "worker/app/config.py"))

    def test_a_script_in_another_folder_could_be(self):
        self.says(["tools/settings.py", "tools/run.py", "app/a.py"], ("app/a.py", "settings", "unresolved:root:settings", "tools/settings.py"),
                  ("tools/run.py", "settings", "tools/settings.py"))

    def test_a_file_in_a_package_has_a_longer_name(self):
        self.says(["app/__init__.py", "app/api/__init__.py", "app/api/ninja.py", "app/a.py"], ("app/a.py", "ninja#Router", "external:py:ninja"), ("app/a.py", "other", "external:py:other"))

    def test_a_file_of_a_package_that_imports_the_one_beside_it_as_a_script_does(self):
        """Run as a script it is that one, and as a module of the package it is a library: nobody knows, unless the project asks for a library
        with that name. One that has it as a part of its own (django-ninja) can be another one (pydantic-settings is no `settings`)."""
        here = {**dict.fromkeys(("app/__init__.py", "app/main.py", "app/models.py", "app/redis.py", "app/ninja.py", "app/celery.py"), ""), "requirements.txt": "django-ninja\nCelery[redis]\n"}
        self.says(here, ("app/main.py", "models#User", "unresolved:root:models#User", "app/models.py"), ("app/main.py", "redis", "unresolved:root:redis", "app/redis.py"),
                  ("app/redis.py", "redis", "external:py:redis"), ("app/main.py", "ninja#Router", "unresolved:root:ninja#Router", "app/ninja.py"), ("app/main.py", "celery", "external:py:celery"),
                  ("app/main.py", "ninja.errors#HttpError", "external:py:ninja"))  # that file is no folder, and has no errors in it

    def test_folders_with_no_init_could_be(self):
        self.says(["src/lib/inner/money.py", "src/lib/inner/money_old/money.py", "app.py"], ("app.py", "lib.inner.money#x", "unresolved:root:lib/inner/money#x", "src/lib/inner/money.py"),
                  ("app.py", "lib.inner#money", "unresolved:root:lib/inner#money", "src/lib/inner/money.py"), ("app.py", "lib.other", "external:py:lib"))

    def test_the_standard_library_is_not_a_file_of_another_folder(self):
        here = ["app/__init__.py", "app/a.py", "app/email.py", "tools/calendar.py", "tools/run.py"]
        self.says(here, ("app/a.py", "email", "external:py:email"), ("app/a.py", "calendar#x", "external:py:calendar"), ("app/a.py", ".email#x", "app/email.py#x"),
                  ("tools/run.py", "calendar", "unresolved:root:tools/calendar", "tools/calendar.py"), ("app/a.py", "os.path#join", "external:py:os"))

    def test_where_the_project_says_that_it_looks(self):
        def said(text):
            return {"pyproject.toml": text, "deep/er/lib/a.py": "", "tests/test_a.py": ""}

        for text in ('[tool.pytest.ini_options]\npythonpath = "deep/er"', '[tool.pytest.ini_options]\npythonpath = [".", "deep/er"]',
                     '[tool.setuptools.packages.find]\nwhere = ["deep/er"]', '[tool.setuptools.package-dir]\n"" = "deep/er"',
                     "[tool.pytest.ini_options]\npythonpath = ['deep\\er']", '\ufeff[tool.pytest.ini_options]\r\npythonpath = "./deep/er/"\r\n'):
            with self.subTest(text):
                self.assertEqual(self.meant(said(text), "tests/test_a.py", "lib.a"), ("deep/er/lib/a.py",))
        for text in ("", "not toml =", "tool = 3", "[tool]\npytest = []\nsetuptools = 'x'", "[tool.setuptools]\npackages = ['lib']\npackage-dir = 'x'"):
            with self.subTest(text):
                self.assertEqual(self.meant(said(text), "tests/test_a.py", "lib.a"), ("unresolved:root:lib/a", "deep/er/lib/a.py"))

    def test_a_library_that_is_asked_for_is_not_a_script_with_its_name(self):
        def here(name, text):
            return {name: text, "tools/my_lib.py": "", "other/my_lib/__init__.py": "", "app/a.py": ""}

        for name, text in (("pyproject.toml", '[project]\ndependencies = ["My.Lib[fast]>=2; python_version > \'3\'"]'),
                           ("pyproject.toml", '[project.optional-dependencies]\nextra = ["my-lib"]'), ("pyproject.toml", '[dependency-groups]\ndev = [{include-group = "x"}, "my_lib"]'),
                           ("pyproject.toml", '[tool.poetry.dependencies]\nmy-lib = "^2"'), ("pyproject.toml", '[tool.poetry.group.dev.dependencies]\nmy-lib = "^2"'),
                           ("requirements.txt", "# comment\n-r other.txt\nmy-lib==2  # why\n"), ("requirements-dev.txt", "my_lib\n"), ("requirements/base.txt", "MY_LIB\n")):
            with self.subTest(text):
                self.assertEqual(self.meant(here(name, text), "app/a.py", "my_lib"), ("external:py:my_lib",))
        own = '[project]\nname = "my-lib"\ndependencies = ["my-lib"]'  # it is this one
        self.assertEqual(self.meant(here("other/pyproject.toml", own), "app/a.py", "my_lib"), ("other/my_lib/__init__.py",))

    def test_one_that_is_gone_is_told_by_where_it_would_be(self):
        self.says(["backend/shop/__init__.py", "backend/shop/a.py", "main.py"], ("backend/shop/a.py", "shop.gone#x", "unresolved:root:backend/shop/gone#x"),
                  ("main.py", "shop.gone", "unresolved:root:backend/shop/gone"), ("backend/shop/a.py", ".gone#x", "unresolved:root:backend/shop/gone#x"),
                  ("backend/shop/a.py", "..shop.gone", "unresolved:root:backend/shop/gone"))

    def test_a_name_that_is_put_together_while_it_runs(self):
        self.says(["app/__init__.py", "app/plugins/__init__.py", "app/plugins/a.py", "app/plugins/b/__init__.py", "app/plugins/b/deep.py", "main.py"],
                  ("main.py", "app.plugins.*", "unresolved:root:app/plugins/*", "app/plugins/a.py", "app/plugins/b/__init__.py"),
                  ("main.py", "app.plugins.b*", "unresolved:root:app/plugins/b*", "app/plugins/b/__init__.py"), ("main.py", "*", "unresolved:root:*"), ("main.py", "*.plugins", "unresolved:root:*"))


class NamedInScripts(Named):
    def test_the_ways_to_write_a_file(self):
        self.says(["src/a.ts", "src/b.tsx", "src/c/index.ts", "src/d.js", "src/e.d.ts", "src/f.css", "src/g.json", "src/h.service.ts", "src/i.mts", "src/j.vue", "src/index.ts"],
                  *(("src/main.ts", spec, wanted) for spec, wanted in {
                      "./a": "src/a.ts", "./a.js": "src/a.ts", "./a.ts": "src/a.ts", "./b": "src/b.tsx", "./b.js": "src/b.tsx", "./b.jsx": "src/b.tsx", "./c": "src/c/index.ts",
                      "./c/": "src/c/index.ts", "./c/index": "src/c/index.ts", "./c/index.js": "src/c/index.ts", "./d": "src/d.js", "./d.js": "src/d.js", "./e": "src/e.d.ts",
                      "./e.js": "src/e.d.ts", "./f.css": "src/f.css", "./f.css?inline": "src/f.css", "./g.json": "src/g.json", "./g": "src/g.json", "./h.service": "src/h.service.ts",
                      "./i.mjs": "src/i.mts", "./j.vue": "src/j.vue", ".": "src/index.ts", "./": "src/index.ts", "../src": "src/index.ts", "./c/..": "src/index.ts",
                      "./gone.js": "unresolved:root:src/gone", "./gone/index": "unresolved:root:src/gone", "../../a": "unresolved:root:../a"}.items()))

    def test_a_folder_is_not_the_file_beside_it(self):
        self.says(["a.ts", "a/index.ts", "a/b.ts", "index.ts"], ("main.ts", "./a", "a.ts"), ("main.ts", "./a/", "a/index.ts"), ("a/b.ts", ".", "a/index.ts"),
                  ("a/b.ts", "..", "index.ts"), ("main.ts", ".", "index.ts"))

    def test_two_that_could_be_are_not_known(self):
        self.says(["a.ts", "a.js", "b.ts", "b.d.ts"], ("main.ts", "./a", "unresolved:root:a", "a.js", "a.ts"), ("main.ts", "./a.js", "unresolved:root:a", "a.js", "a.ts"),
                  ("main.ts", "./a.ts", "a.ts"), ("main.ts", "./b", "b.ts"))  # a .d.ts only says the types of the other

    def test_the_code_goes_before_its_data_and_its_page(self):
        self.says(["src/config.js", "src/config.json", "src/theme/index.ts", "src/theme/index.json", "src/Login.ts", "src/Login.vue", "src/only.vue", "src/only.json", "src/types.d.ts", "src/types.json"],
                  ("src/a.js", "./config", "src/config.js"), ("src/a.js", "./config.json", "src/config.json"), ("src/a.ts", "./theme", "src/theme/index.ts"), ("src/a.js", "./Login", "src/Login.ts"), ("src/a.js", "./Login.vue", "src/Login.vue"),
                  ("src/a.js", "./only", "src/only.vue"), ("src/a.js", "./types", "src/types.json"))

    def test_a_page_that_is_written_without_its_extension(self):
        here = {"jsconfig.json": '{"compilerOptions": {"baseUrl": "./", "paths": {"@/*": ["src/*"]}}}', **dict.fromkeys(("src/router.js", "src/views/Login.vue", "src/views/home/index.vue"), "")}
        for files in (here, [name for name in here if name != "jsconfig.json"]):
            self.says(files, ("src/router.js", "@/views/Login", "src/views/Login.vue"), ("src/router.js", "./views/Login", "src/views/Login.vue"), ("src/router.js", "./views/home", "src/views/home/index.vue"),
                      ("src/router.js", "./views/Gone.vue", "unresolved:root:src/views/Gone"), ("src/router.js", "#views/Login", "unresolved:root:%23views/Login", "src/views/Login.vue"))

    def test_a_folder_whose_package_json_says_what_it_is(self):
        def here(said, *more):
            return {"widget/package.json": said, **dict.fromkeys(("widget/lib/w.js", "widget/test/a.js", "a.js", *more), "")}

        for said, *more in (('{"main": "lib/w.js"}',), ('{"main": "./lib/w"}', "widget/index.js"), ('{"main": "dist/w.js"}', "widget/src/w.js")):
            wanted = "widget/src/w.js" if more[:1] == ["widget/src/w.js"] else "widget/lib/w.js"
            self.says(here(said, *more), ("a.js", "./widget", wanted), ("a.js", "./widget/", wanted), ("widget/test/a.js", "..", wanted), ("widget/test/a.js", "../", wanted))
        self.says(here('{"main": "lib/w.js"}', "widget.js"), ("a.js", "./widget", "widget.js"), ("a.js", "./widget/", "widget/lib/w.js"))
        for said in ('{"main": "gone.js"}', "{}", '{"main": "."}', '{"main": "../widget"}', "[]", '{"main": 3}'):
            self.says(here(said), ("a.js", "./widget", "unresolved:root:widget"))
            self.says(here(said, "widget/index.js"), ("a.js", "./widget", "widget/index.js"))
        self.says({"package.json": '{"name": "kit", "main": "lib/kit.js"}', "lib/kit.js": "", "test/a.js": ""}, ("test/a.js", "..", "lib/kit.js"), ("test/a.js", "../", "lib/kit.js"))

    def test_without_any_settings(self):
        self.says(["src/a.ts", "src/lib/x.ts", "src/path.ts"], ("src/a.ts", "react", "external:js:react"), ("src/a.ts", "@scope/pkg/inner", "external:js:@scope/pkg"),
                  ("src/a.ts", "lodash/fp", "external:js:lodash"), ("src/a.ts", "path", "external:js:node:path"), ("src/a.ts", "node:fs/promises", "external:js:node:fs"),
                  ("src/a.ts", "https://x.test/y.js?token=1", "external:js:https://x.test/y.js"), ("src/a.ts", "data:text/javascript,x", "external:js:data:"), ("src/a.ts", "virtual:pages", "unresolved:root:virtual:pages"),
                  ("src/a.ts", "@lib/x", "unresolved:root:@lib/x", "src/lib/x.ts"), ("src/a.ts", "~lib/x.js", "unresolved:root:~lib/x", "src/lib/x.ts"),
                  ("src/a.ts", "$lib/x", "unresolved:root:$lib/x", "src/lib/x.ts"), ("src/a.ts", "/src/a", "unresolved:root:/src/a", "src/a.ts"),
                  ("src/a.ts", "lib/x", "unresolved:root:lib/x", "src/lib/x.ts"), ("src/a.ts", "#gone", "unresolved:root:%23gone"), ("src/a.ts", "#db/x", "unresolved:root:%23db/x", "src/lib/x.ts"))

    def test_where_the_sources_are_when_only_the_tool_that_builds_it_says_so(self):
        here = dict.fromkeys(("web/package.json", "web/src/a.js", "web/src/lib/x.js", "web/src/y.js", "web/y.js", "web/pages/z.vue", "src/lib/x.js", "src/lib/only.js"), "")
        self.says(here, ("web/src/a.js", "@/lib/x", "web/src/lib/x.js"), ("web/src/a.js", "~/lib/x.js", "web/src/lib/x.js"), ("web/src/a.js", "@/pages/z.vue", "web/pages/z.vue"),
                  ("web/src/a.js", "@/y", "unresolved:root:@/y", "web/src/y.js", "web/y.js"), ("web/src/a.js", "@/lib/only", "unresolved:root:@/lib/only", "src/lib/only.js"),
                  ("src/lib/only.js", "@/lib/x", "src/lib/x.js"))

    def test_the_names_that_tsconfig_gives(self):
        def here(said, **more):
            return {"web/tsconfig.json": said if isinstance(said, (str, bytes)) else json.dumps(said), "web/src/a.ts": "", "web/src/lib/x.ts": "", "src/a.ts": "", **more}

        for said in ({"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}, {"compilerOptions": {"baseUrl": "src", "paths": {"@/*": ["*"]}}},
                     {"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["gone/*", "src/*"]}}}, {"compilerOptions": {"paths": {"@/*": ["../other/*"], "@/lib/*": ["src/lib/*"]}}},
                     {"compilerOptions": {"paths": {"@/lib/x": ["src/lib/x.ts"]}}}, {"compilerOptions": {"paths": {"@/*": ["src\\*"]}}},
                     '{\n  // what "@/" is\n  "compilerOptions": {"paths": {"@/*": ["src/*"],}, /* and */ },\n}',
                     '\ufeff{\r\n  "compilerOptions": {"paths": {"@/*": ["src/*"]}}\r\n}\r\n'):
            with self.subTest(said):
                self.assertEqual(self.meant(here(said), "web/src/a.ts", "@/lib/x"), ("web/src/lib/x.ts",))
        for said in ("", "{", "[]", '{"compilerOptions": []}', {"compilerOptions": {"paths": []}}, {"compilerOptions": {"paths": {"@/*": 3}}}, {"extends": "./tsconfig.json"}):
            with self.subTest(said):
                self.assertEqual(self.meant(here(said), "web/src/a.ts", "@/lib/x")[0].partition(":")[0], "unresolved")
        based = here({"compilerOptions": {"baseUrl": "src"}})
        self.assertEqual(self.meant(based, "web/src/a.ts", "lib/x"), ("web/src/lib/x.ts",))
        self.assertEqual(self.meant(based, "web/src/a.ts", "react"), ("external:js:react",))
        self.assertEqual(self.meant(based, "src/a.ts", "@/lib/x"), ("unresolved:root:@/lib/x", "web/src/lib/x.ts"))  # of another folder

    def test_a_file_of_data_that_a_library_has_the_name_of(self):
        """`firebase` and firebase.json, with a baseUrl that is the root: TypeScript adds no .json to what is written without it."""
        here = {"tsconfig.json": '{"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"]}}}', "package.json": '{"dependencies": {"firebase": "8"}}', "firebase.json": "{}", "firebase.mjs": "", "src/a.ts": "", "src/towns.json": "[]", "src/more.mjs": "", "eslint.json": "{}"}
        self.says(here, ("src/a.ts", "firebase", "external:js:firebase"), ("src/a.ts", "eslint", "external:js:eslint"), ("src/a.ts", "./towns", "src/towns.json"), ("src/a.ts", "@/towns.json", "src/towns.json"), ("src/a.ts", "firebase.json", "firebase.json"),
                  ("src/a.ts", "@/more", "src/more.mjs"), ("src/a.ts", "src/more", "unresolved:root:src/more", "src/more.mjs"), ("src/a.ts", "@/towns", "unresolved:root:src/towns", "src/towns.json"),
                  ("src/a.ts", "src/towns", "unresolved:root:src/towns", "src/towns.json"))  # some tools that build find it
        self.says({**here, "firebase.js": ""}, ("src/a.ts", "firebase", "firebase.js"))

    def test_one_that_an_alias_says_and_is_gone(self):
        here = {"tsconfig.json": '{"compilerOptions": {"paths": {"@/*": ["src/*"], "@app/*": ["src/*"]}}}', "package.json": '{"dependencies": {"@app/kit": "1"}}', "src/a.tsx": ""}
        self.says(here, ("src/a.tsx", "@/gone.js", "unresolved:root:src/gone"), ("src/a.tsx", "@app/gone", "unresolved:root:src/gone"), ("src/a.tsx", "@app/kit/x", "external:js:@app/kit"))

    def test_what_tsconfig_extends(self):
        def here(**said):
            return {**{f"{name.replace('_', '/')}.json": json.dumps(text) for name, text in said.items()}, "web/src/x.ts": "", "src/x.ts": "", "web/src/a.ts": ""}

        paths = {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}
        self.assertEqual(self.meant(here(web_tsconfig={"extends": "./tsconfig.base.json"}) | {"web/tsconfig.base.json": json.dumps(paths)}, "web/src/a.ts", "@/x"), ("web/src/x.ts",))
        # It is from the folder of who says it, and what is said again counts. With a baseUrl, from there, whoever says it.
        self.assertEqual(self.meant(here(web_tsconfig={"extends": "../tsconfig.base"}) | {"tsconfig.base.json": json.dumps(paths)}, "web/src/a.ts", "@/x"), ("src/x.ts",))
        self.assertEqual(self.meant(here(web_tsconfig={"extends": ["../tsconfig.base", "@scope/none"], **paths}) | {"tsconfig.base.json": json.dumps(paths)}, "web/src/a.ts", "@/x"), ("web/src/x.ts",))
        self.assertEqual(self.meant(here(web_tsconfig={"extends": "../tsconfig.base", "compilerOptions": {"baseUrl": "."}}) | {"tsconfig.base.json": json.dumps(paths)}, "web/src/a.ts", "@/x"), ("web/src/x.ts",))
        circle = here(web_tsconfig={"extends": "./tsconfig.other.json"}) | {"web/tsconfig.other.json": json.dumps({"extends": "./tsconfig.json", **paths})}
        self.assertEqual(self.meant(circle, "web/src/a.ts", "@/x"), ("web/src/x.ts",))

    def test_two_settings_in_a_folder_that_say_different_things(self):
        here = {"tsconfig.json": '{"references": []}', "tsconfig.app.json": '{"compilerOptions": {"paths": {"@/*": ["src/*"]}}}', "src/x.ts": "", "src/a.ts": "", "test/x.ts": ""}
        self.assertEqual(self.meant(here, "src/a.ts", "@/x"), ("src/x.ts",))
        here["tsconfig.test.json"] = '{"compilerOptions": {"paths": {"@/*": ["test/*"]}}}'
        self.assertEqual(self.meant(here, "src/a.ts", "@/x"), ("unresolved:root:src/x", "src/x.ts", "test/x.ts"))

    def test_what_a_package_of_the_repository_exports(self):
        def here(said, config=None, *more):
            return {"libs/kit/package.json": json.dumps({"name": "@own/kit", **said}), **({"libs/kit/tsconfig.json": json.dumps({"compilerOptions": config})} if config else {}),
                    **dict.fromkeys(("libs/kit/src/index.ts", "libs/kit/src/vat.ts", "libs/kit/lib/vat.ts", "app/a.ts", *more), "")}

        both = {"types": "./dist/index.d.ts", "import": "./dist/index.js", "require": "./dist/index.cjs"}
        out = {"outDir": "dist", "rootDir": "src"}
        for said, config, spec, wanted in (
            ({"main": "dist/index.js"}, out, "@own/kit", "src/index.ts"), ({"main": "dist/index.js"}, None, "@own/kit", "src/index.ts"),
            ({"main": "dist/index.js"}, {"outDir": "./dist"}, "@own/kit", "src/index.ts"), ({"main": "./src/index.ts"}, None, "@own/kit", "src/index.ts"),
            ({"types": "dist/index.d.ts", "module": "dist/index.mjs", "main": "dist/index.js"}, out, "@own/kit", "src/index.ts"),
            ({"exports": "./dist/index.js"}, out, "@own/kit", "src/index.ts"), ({"exports": both}, out, "@own/kit", "src/index.ts"), ({"exports": {".": both}}, out, "@own/kit", "src/index.ts"),
            ({"exports": {".": both, "./vat": "./dist/vat.js"}}, out, "@own/kit/vat", "src/vat.ts"), ({"exports": {"./*": {"default": "./dist/*.js"}}}, out, "@own/kit/vat", "src/vat.ts"),
            ({"exports": {"./x/*": "./lib/*.ts", "./*": "./dist/*.js"}}, out, "@own/kit/x/vat", "lib/vat.ts"), ({"main": "dist/index.js"}, {"outDir": "dist", "rootDir": "lib"}, "@own/kit/dist/vat", "lib/vat.ts"),
            ({}, None, "@own/kit/src/vat", "src/vat.ts"), ({"exports": {".": {"import": "./dist/index.mjs", "require": "./dist/index.cjs"}}}, None, "@own/kit", "src/index.ts"),
            ({"exports": {"./*": {"import": "./dist/*.mjs"}}}, None, "@own/kit/vat", "src/vat.ts"), ({"main": "dist/cjs/index.js", "module": "dist/esm/index.js"}, None, "@own/kit", "src/index.ts"),
            ({"exports": {"./vat": {"types": "./dist/types/vat.d.ts", "default": "./dist/esm/vat.js"}}}, None, "@own/kit/vat", "src/vat.ts"),
        ):
            with self.subTest(said=said, config=config, spec=spec):
                self.assertEqual(self.meant(here(said, config), "app/a.ts", spec), ("libs/kit/" + wanted,))
        for said, spec in (({}, "@own/kit"), ({"exports": {".": None}}, "@own/kit"), ({"exports": {"./vat": "./dist/vat.js"}}, "@own/kit/other"), ({"exports": {"./vat": True}}, "@own/kit/vat"),
                           ({"exports": "./dist/index.js"}, "@own/kit/vat")):
            with self.subTest(said=said, spec=spec):  # it is of the project, and never a library
                self.assertEqual(self.meant(here(said, out), "app/a.ts", spec)[0].partition(":")[0], "unresolved")
        for said, place in (({"main": "dist/gone.js"}, "libs/kit/src/gone"), ({"module": "./dist/kit.js", "main": "./dist/kit.umd.cjs"}, "libs/kit/src/kit"), ({}, "libs/kit")):  # the one in src/ is only what it could be
            self.assertEqual(self.meant(here(said, out), "app/a.ts", "@own/kit"), (f"unresolved:root:{place}", "libs/kit/src/index.ts"))

    def test_two_packages_with_the_same_name(self):
        here = {"a/package.json": '{"name": "kit", "main": "x.js"}', "a/x.js": "", "b/package.json": '{"name": "kit", "main": "x.js"}', "b/x.js": "", "c/y.js": ""}
        self.assertEqual(self.meant(here, "c/y.js", "kit"), ("unresolved:root:a/x", "a/x.js", "b/x.js"))

    def test_a_library_that_is_asked_for_is_not_a_file_that_ends_like_it(self):
        here = {"package.json": '{"devDependencies": {"ui/kit": "1", "ui": "1", "@types/forms": "1"}}', "src/ui/kit.ts": "", "src/forms/x.ts": "", "src/a.ts": ""}
        self.says(here, ("src/a.ts", "ui/kit", "external:js:ui"), ("src/a.ts", "forms/x", "external:js:forms"), ("src/a.ts", "other/x", "external:js:other"))

    def test_a_name_that_is_put_together_while_it_runs(self):
        self.says(["src/words/en.ts", "src/words/es.ts", "src/words/deep/fr.ts", "src/words/note.css", "src/a.ts"],
                  ("src/a.ts", "./words/*.ts", "unresolved:root:src/words/*", "src/words/en.ts", "src/words/es.ts"), ("src/a.ts", "./words/*.js", "unresolved:root:src/words/*", "src/words/en.ts", "src/words/es.ts"),
                  ("src/a.ts", "./words/e*", "unresolved:root:src/words/e*", "src/words/en.ts", "src/words/es.ts"), ("src/a.ts", "*", "unresolved:root:*"),
                  ("src/a.ts", "./words/**/*.ts", "unresolved:root:src/words/**/*", "src/words/deep/fr.ts", "src/words/en.ts", "src/words/es.ts"), ("src/a.ts", "./*/en.ts", "unresolved:root:src/*/en", "src/words/en.ts"),
                  ("src/words/en.ts", "../*", "unresolved:root:src/*", "src/a.ts"))


class WhatAChangeCanBeAbout(unittest.TestCase):
    """Of the imports of a project, those that are looked at again when a file comes or goes. That these are enough is in ReadingWhatChanged."""

    def test_only_an_import_that_can_be_about_it(self):
        scripts = ["./words/*.json", "../icons/*.svg", "@/other", "../v1/View", "..", "*", "react"]
        python = ["json", "app.part1#money", "app.part1.money", "tools", ".#dates", "*", "extra.tax"]
        files = ["app/part0/__init__.py", "app/part0/money.py", "app/part1/__init__.py", "app/part1/money.py", "app/part1/sub/__init__.py", "app/part1/sub/deep.py", "views/v1/View.ts", "main.py"]
        for path, wanted in (
            ("other/o1/new.ts", set()), ("views/v1/words/en.json", {"./words/*.json"}), ("views/icons/house.svg", {"../icons/*.svg"}), ("lib/other/index.ts", {"@/other", ".."}), ("app/part1/new.py", set()),
            ("tools/first.py", {"tools"}), ("extra/more/first.py", {"extra.tax"}), ("app/fresh/__init__.py", set()), ("app/part1/dates.py", {".#dates"}), ("app/part1/__init__.py", {"app.part1#money", "app.part1.money"}),
            ("app/__init__.py", {"app.part1#money", "app.part1.money"}),
        ):
            with self.subTest(path):
                _, _, fits = Modules(lambda: {"root": dict.fromkeys([*files, path], "")}).about([f"file:root:{path}"])
                self.assertEqual({spec for owner, specs in (("views/v0/View.ts", scripts), ("tests/test_a.py", python)) for spec in specs if fits(f"file:root:{owner}", spec)}, wanted)
                # It can start in another folder, and then everything is looked for from there.
                self.assertEqual(fits("file:root:app/part1/money.py", "json"), path in ("app/part1/__init__.py", "app/__init__.py"))
                # From here, or by an alias: nothing says in which folder it is.
                self.assertTrue(all(fits(f"file:root:{owner}", spec) for owner, spec in (("a.ts", "./*.css"), ("a.ts", "@lib/*"), ("a.ts", "./*/index.ts"), ("a.py", ".plugins.*"))))

    def test_what_a_package_or_an_alias_names_in_another_way(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary).resolve()
            said = {"libs/kit/package.json": {"name": "@own/kit", "exports": {".": "./dist/main.js", "./vat": "./dist/tax.js"}}, "libs/plain/package.json": {"name": "plain"},
                    "tsconfig.json": {"compilerOptions": {"paths": {"@config": ["./src/settings/all.ts"], "@parts": ["./src/parts"]}}}}
            for name, text in said.items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(json.dumps(text), encoding="utf-8")
            for path, wanted in (("libs/kit/src/main.ts", {"@own/kit", "@own/kit/vat", "../kit", ".."}), ("libs/kit/src/tax.ts", {"@own/kit", "@own/kit/vat", "../kit", ".."}), ("libs/kit/src/other.ts", set()), ("libs/plain/src/index.ts", {"plain", ".."}),
                                 ("libs/plain/src/deep/index.ts", {".."}), ("src/settings/all.ts", {"@config"}), ("src/parts/index.ts", {"@parts", ".."}), ("src/parts/one.ts", set())):
                with self.subTest(path):
                    _, _, fits = Modules(lambda: {"root": {name: str(folder / name) for name in (*said, path)}}).about([f"file:root:{path}"])
                    self.assertEqual({spec for spec in ("@own/kit", "@own/kit/vat", "../kit", "plain", "@config", "@parts", "..", "react") if fits("file:root:libs/a.ts", spec)}, wanted)


class NamedInAnotherRepository(Named):
    def test_python(self):
        for theirs, spec, wanted in (
            (["shared/__init__.py", "shared/money.py"], "shared.money#add", ("file:web:shared/money.py#add",)), (["src/shared/__init__.py"], "shared", ("file:web:src/shared/__init__.py",)),
            (["shared/money.py"], "shared#money", ("file:web:shared/money.py",)), (["money.py"], "money", ("unresolved:root:money", "file:web:money.py")),
            (["email.py"], "email", ("external:py:email",)), (["other.py"], "money", ("external:py:money",)),
        ):
            with self.subTest(theirs):
                self.assertEqual(self.meant(["api/a.py"], "api/a.py", spec, web=theirs), wanted)
        two = self.meant(["a.py"], "a.py", "shared.x", web=["shared/x.py"], app=["shared/x.py"])
        self.assertEqual(two, ("unresolved:root:shared", "file:app:shared/x.py", "file:web:shared/x.py"))
        self.assertEqual(self.meant(["shared/x.py", "a.py"], "a.py", "shared.x", web=["shared/x.py"]), ("shared/x.py",))  # its own goes first
        self.assertEqual(self.meant(["shared/y.py", "a.py"], "a.py", "shared.x", web=["shared/x.py"]), ("unresolved:root:shared/x",))  # it has that folder
        asked = {"pyproject.toml": '[project]\ndependencies = ["shared"]', "a.py": ""}
        self.assertEqual(self.meant(asked, "a.py", "shared", web=["shared/__init__.py"]), ("external:py:shared",))
        theirs = {"pyproject.toml": '[project]\nname = "shared"', "shared/__init__.py": ""}
        self.assertEqual(self.meant(asked, "a.py", "shared", web=theirs), ("file:web:shared/__init__.py",))

    def test_scripts(self):
        ui = {"package.json": '{"name": "@own/ui", "exports": {"./button": "./src/button.ts"}}', "src/button.ts": ""}
        asks = {"package.json": '{"dependencies": {"@own/ui": "2"}}', "a.ts": ""}
        self.assertEqual(self.meant(asks, "a.ts", "@own/ui/button", ui=ui), ("file:ui:src/button.ts",))
        self.assertEqual(self.meant(asks, "a.ts", "@own/ui/other", ui=ui), ("external:js:@own/ui",))
        self.assertEqual(self.meant(["a.ts"], "a.ts", "./src/button", ui=ui), ("unresolved:root:src/button",))


class WhatAFileImports(Outside, Fixture):
    def imported(self, name, text):
        """{line: what it imports}"""
        self.write(name, text)
        self.command("index")
        with connect(self.ws) as db:
            rows = db.execute("SELECT provenance,target FROM edges WHERE owner=? AND type='imports'", (f"file:root:{name}",)).fetchall()
        return {(int(origin.rpartition(":")[2]), target.removeprefix("file:root:")) for origin, target in rows}

    def test_scripts(self):
        for name in ("a", "b", "c", "d", "e", "f", "g"):
            self.write(f"{name}.ts", "")
        self.assertEqual(self.imported("main.ts", "\n".join((
            'import "./a"', "import { x,", "  y } from './b'  // as './c'", "// import z from './c'", "/* import z from './c'", " import z from './c' */", "export * from './d'",
            "const e = require('./e'), f = await import(/* webpackChunkName: 'c' */ './f')", "const text = \"import z from './c'\", more = `import z from './c'`, url = 'http://x'; import './g'",
            "db.from('./c'); Array.from('./c'); load.import('./c')", "const page = <p>taken from 'the stock'</p>"))),
            {(1, "a.ts"), (3, "b.ts"), (7, "d.ts"), (8, "e.ts"), (8, "f.ts"), (9, "g.ts")})

    def test_scripts_written_in_other_ways(self):
        for name in ("a.ts", "b.ts", "c.ts", "my page.ts", "Group 12.svg"):
            self.write(name, "")
        for said, wanted in (
            ("module.exports = { ...require('./a'), ...require( './b') }", {"a.ts", "b.ts"}), ("const all = [...(await import('./a')).list, ...await import('./b')]", {"a.ts", "b.ts"}), ("x.require('./a'); x?.import('./b')", set()),
            ("import{a}from'./a';export*from\"./b\";export{c as d}from'./c'", {"a.ts", "b.ts", "c.ts"}), ("export default './a'; export const x = './b'; import type { C } from './c'", {"c.ts"}),
            # A regular expression is no comment and no text.
            ("const cut = (u) => u.replace(/\\/*$/, ''); const b = require('./b')", {"b.ts"}), ("const q = /['\"]/; import './b'", {"b.ts"}), ("if (/[/*]/.test(x)) import('./b') /* import('./a') */", {"b.ts"}),
            ("return /`/.test(x) ? import('./b') : 4 / 2 / 1", {"b.ts"}), ("/* it never ends; import './b'", {"b.ts"}), ("import './my page'; import logo from './Group 12.svg'", {"my page.ts", "Group 12.svg"}),
            # The words of a page.
            ("const page = <p>Translated from \"Spanish\" and 'a b'</p>; import './a'", {"a.ts"}),
        ):
            with self.subTest(said):
                self.assertEqual(self.imported("main.tsx", said), {(1, one) for one in wanted})

    def test_what_import_meta_glob_takes(self):
        for name in ("pages/Home.tsx", "pages/deep/More.tsx", "pages/note.css"):
            self.write(name, "")
        for said, wanted in (("import.meta.glob('./pages/*.tsx')", "pages/*"), ("import.meta.glob<Page>(\"./pages/**/*.tsx\", { eager: true })", "pages/**/*"), ("import.meta.globEager('./pages/*.tsx')", "pages/*"),
                             ("import.meta.glob(['./pages/*.tsx', '!./pages/Home.tsx'])", "*"), ("import.meta.glob('/pages/*.tsx')", "*"), ("import.meta.env('./pages/Home')", None)):
            with self.subTest(said):
                self.assertEqual(self.imported("main.ts", said), {(1, "unresolved:root:" + wanted)} if wanted else set())
                with connect(self.ws) as db:
                    could = {row[0] for row in db.execute("SELECT target FROM edges WHERE type='could-import'")}
                self.assertEqual(could, {f"file:root:pages/{one}.tsx" for one in ("Home", "deep/More")[:wanted.count("*")]} if wanted not in (None, "*") else set())

    def test_scripts_that_put_a_name_together(self):
        for name in ("words/en.ts", "words/es.ts", "words/index.ts"):
            self.write(name, "")
        for said, wanted in (("import(`./words/${lang}.ts`)", "words/*"), ("require('./words/' + lang)", "words/*"), ("import(`./words/en`)", "words/en.ts"), ("import(name)", "*"),
                             ("require(\n  path.join(a, b))", "*")):
            with self.subTest(said):
                self.assertEqual(self.imported("main.ts", said), {(2 if said == "" else 1, wanted if wanted.endswith(".ts") else "unresolved:root:" + wanted)})
        for said in ("class A { import(file: File) { return file } }", "const a = { async import(file) {} }", "type T = { import(file: File): void }", "x.import(name)"):
            with self.subTest(said):
                self.assertEqual(self.imported("main.ts", said), set())

    def test_the_script_of_a_page(self):
        self.write("money.ts", "export const add = 1\n")
        for name in ("page.vue", "page.svelte", "page.astro"):
            with self.subTest(name):
                self.assertEqual(self.imported(name, "<p>Don't</p>\n<script>\nimport { add } from './money'\n</script>\n"), {(3, "money.ts")})

    def test_python(self):
        for name in ("plugins/__init__.py", "plugins/a.py", "plugins/b.py", "other.py"):
            self.write(name, "")
        for said, wanted in (("import_module('plugins.a')", "plugins/a.py"), ("importlib.import_module(f'plugins.{x}')", "unresolved:root:plugins/*"), ("__import__('plugins.' + x)", "unresolved:root:plugins/*"),
                             ("import_module(x)", "unresolved:root:*"), ("import_module('plugins.%s' % x)", "unresolved:root:*"), ("import_module('.a', 'plugins')", "unresolved:root:*"),
                             ("import_module('.other', package=__package__)", "other.py"), ("import_module('json')", "external:py:json")):
            with self.subTest(said):
                self.assertEqual(self.imported("main.py", said + "\n"), {(1, wanted)})
        self.assertEqual(self.imported("plugins/__init__.py", "from . import a, here\nfrom .b import *\n"), {(1, "plugins/a.py"), (2, "plugins/b.py")})  # not itself

    def test_a_large_file_is_read_in_linear_time(self):
        import time

        def seconds(text):
            self.write("big.ts", text)
            start = time.process_time()
            self.command("index")
            return time.process_time() - start

        for unit in ("'", '"', "`", "/*", "import(", "import x ", "from '", "`${", "/* * ", "\\", "(/", "(/[", "return /x", "import {", "import.meta.glob<", "...require("):
            with self.subTest(unit):
                self.assertLess(seconds(unit * (200_000 // len(unit))), 6)


class WhatIsAnswered(Outside, Fixture):
    run_cli = test_code_map.CodeMap.run_cli

    def asked(self, path):
        with connect(self.ws) as db:
            return impact(db, self.ws, f"file:root:{path}")

    def affected(self, path):
        """Who uses a file, as the risk of changing it says."""
        self.command("index")
        with connect(self.ws) as db:
            return assessment(db, self.ws, {"goal": "Change it", "action": "edit", "files": [f"file:root:{path}"], "factors": []})["affected"]

    def test_nobody_uses_it_is_said_when_it_was_looked_for(self):
        self.write("alone.py", "def alone():\n    return 1\n")
        self.assertIn("Used by: no mention in the indexed files", self.run_cli("impact", "alone.py"))
        self.write("run.py", "import importlib\n\nimportlib.import_module(name)\n")
        self.write("run.ts", "import(name)\n")
        text = self.run_cli("impact", "alone.py")
        self.assertIn("Used by: not known\nCould use it, by what they import:\n  run.py:3  (a name that is known only while it runs)\n", text)
        self.assertNotIn("run.ts", text)
        self.assertIn("used by: not known\n  Could use it, by what they import:\n    run.py:3", self.run_cli("search", "alone"))
        self.write("user.py", "from alone import alone\n")
        self.assertNotIn("Could use it", self.run_cli("impact", "alone.py"))

    def test_nobody_uses_it_is_not_said_when_its_name_is_written(self):
        """The settings of a program name its modules by their folders, and no import says so."""
        for name in ("apps/__init__.py", "apps/users/__init__.py", "apps/users/urls.py", "apps/users/jobs.py", "apps/users/more.py", "config/settings.py"):
            self.write(name, "def run_it():\n    return 1\n" if "jobs" in name else "items = []\n")
        self.write("config/urls.py", "from django.urls import include\n\n# include('apps.users.more')\nitems = [include('apps.users.urls')]\nother = 'their.apps.users.more'\n")
        self.write("run.py", "import os\n\nos.environ['SETTINGS'] = 'settings'\nJOBS = ['apps.users.jobs:run']\n")
        self.write("web.py", "app = 1\n")
        self.write("Procfile", "web: serve web:app\n")
        for path, said in (("apps/users/urls.py", "config/urls.py:4  apps.users.urls"), ("apps/users/jobs.py", "run.py:4  apps.users.jobs"), ("config/settings.py", "run.py:3  settings"), ("web.py", "Procfile:1  web")):
            with self.subTest(path):
                self.assertIn(f"Used by (1 files, 1 only by name):\n  {said}  (by name)\n", self.run_cli("impact", path))
        self.assertIn("Used by: no mention in the indexed files\n", self.run_cli("impact", "apps/users/more.py"))
        self.write("Makefile", "load:\n\tpython3 tools/load.py\n\tpython3 tools/first/apps.py\n")
        for name in ("tools/load.py", "tools/first/apps.py", "tools/second/apps.py"):
            self.write(name, "def run_this():\n    return 1\n\n\nrun_this()\n")
        for path, said in (("tools/load.py", "Makefile:2  load.py"), ("tools/first/apps.py", "Makefile:3  first/apps.py")):
            self.assertIn(f"  {said}  (by name)\n", self.run_cli("impact", path))
        self.assertNotIn("Makefile", self.run_cli("impact", "tools/second/apps.py"))  # several have that name

    def test_an_import_has_its_link_and_is_no_mention(self):
        """Two services with the same names: who imports the one of its own does not write the name of the other. Nor does who asks an object
        for something that is called as the file."""
        for one in "ab":
            self.write(f"{one}/app/__init__.py", "")
            self.write(f"{one}/app/config.py", "LIMIT = 1\n")
        self.write("a/app/main.py", "from app.config import LIMIT\n\nprint(app.config['DEBUG'], f'{app.config}')\n")
        self.assertIn("Used by (1 files, 0 only by name):\n  a/app/main.py:1", self.run_cli("impact", "a/app/config.py"))
        self.assertIn("Used by: no mention in the indexed files\n", self.run_cli("impact", "b/app/config.py"))

    def test_an_import_with_no_name_is_offered_for_what_it_can_load(self):
        self.write("load.js", "const name = process.argv[2]\nconst found = require(name)\n")
        for name in ("main.go", "db/schema.sql", "docs/a.md", "Dockerfile", "a.css", "a.py", "b.js", "b.json", "b.vue"):
            self.write(name, "x\n" if not name.endswith(".json") else "{}\n")
        for name in ("b.js", "b.json", "b.vue"):
            self.assertEqual([one["path"] for one in self.asked_after_index(name)["could_use"]], ["load.js"], name)
        for name in ("main.go", "db/schema.sql", "docs/a.md", "Dockerfile", "a.css", "a.py"):
            self.assertEqual(self.asked_after_index(name)["could_use"], [], name)
        self.assertIn("the imports of .go files are not read", self.run_cli("impact", "main.go"))

    def test_an_alias_is_told_as_it_is_written(self):
        self.write("src/a.ts", "import { q } from '#db/query'\n")
        self.write("src/db/query.ts", "const q = 1\n")
        self.assertIn("  src/a.ts:1  (#db/query)\n", self.run_cli("impact", "src/db/query.ts"))
        self.assertEqual(self.command("graph", start="file:root:src/a.ts")["unresolved"], ["unresolved:root:%23db/query"])

    def test_why_it_is_not_known(self):
        self.write("main.go", "package main\n")
        self.write("notes.md", "# Notes\n")
        self.write("src/a.py", "x = 1\n")
        self.write("src/b.py", "import a\n")
        for path, said in (("main.go", "no file writes its name. Who uses it is not known: the imports of .go files are not read"), ("notes.md", "nothing is linked to it. Who names a document is not looked for"),
                           ("src", "no file outside of it imports it"), ("nowhere/", "not known, as it is not in the index"), ("gone.py", "not known, as it is not in the index")):
            with self.subTest(path):
                self.assertRegex(self.run_cli("impact", path), rf"Used (?:from outside )?by: {re.escape(said)}\n")
        self.assertIn("Used by: nothing with that relation\n", self.run_cli("impact", "src/a.py", "--relation", "calls"))
        self.assertIn("Used by (1 files, 0 only by name):\n  src/b.py:1", self.run_cli("impact", "src/a.py"))

    def test_one_of_two_is_told_as_that(self):
        for name in ("one", "two"):
            self.write(f"{name}/settings.py", "LIMIT = 1\n")
        self.write("app/a.py", "import settings\n")
        for name in ("one", "two"):
            found = self.asked_after_index(f"{name}/settings.py")
            self.assertEqual((found["users"], found["could_use"]), ([], [{"path": "app/a.py", "line": 1, "imports": "settings"}]))
        self.write("one/settings.py", "from app import a\n")
        edges = self.command("graph", start="file:root:app/a.py", depth=3)
        self.assertEqual(edges["cycles"], [])  # it could be one, and nobody knows
        edges = self.command("graph", start="file:root:app/a.py")
        self.assertEqual({(e["target"], e["type"], e["evidence"]) for e in edges["edges"]},
                         {("unresolved:root:settings", "imports", "unknown"), ("file:root:one/settings.py", "could-import", "unknown"), ("file:root:two/settings.py", "could-import", "unknown")})

    def test_what_ties_no_two_files(self):
        """A library, or a name that is known only while it runs."""
        self.write("a.py", "import json\nimport_module(x)\n")
        self.write("b.py", "import json\nimport_module(y)\n")
        found = self.command("graph", start="file:root:a.py", direction="both", depth=3, relation="depends_on")
        self.assertNotIn("file:root:b.py", {node["id"] for node in found["nodes"]})
        with connect(self.ws) as db:
            drawn = around(db, "file:root:a.py", depth=3)
            self.assertEqual({node["id"]: node["kind"] for node in drawn["nodes"]},
                             {"file:root:a.py": "file", "external:py:json": "library", "unresolved:root:*": "missing"})
            self.assertEqual({node["title"] for node in around(db, "external:py:json", direction="in")["nodes"]}, {"json", "a.py", "b.py"})

    def test_a_deleted_file_has_the_links_of_who_imports_it(self):
        self.write("a.ts", "import './gone.js'\n")
        found = self.command("graph", start="file:root:gone.ts", direction="in")
        self.assertEqual([(e["source"], e["target"]) for e in found["edges"]], [("file:root:a.ts", "unresolved:root:gone")])

    def test_a_deleted_module_that_leaves_no_trace_could_be_what_they_import(self):
        """Alone in its folder, or in one that is run from inside: nothing tells it from a library that nobody asks for."""
        for path, user, text, more in (("money.py", "user.py", "from money import add\n", {}), ("shop/cart.py", "user.py", "import shop.cart\n", {}), ("backend/rates.py", "backend/api/user.py", "import rates\n", {"backend/__init__.py": "", "backend/api/__init__.py": ""}),
                                       ("src/parts/one.ts", "src/user.ts", "import 'parts/one'\n", {"tsconfig.json": '{"compilerOptions": {"baseUrl": "src"}}'})):
            with self.subTest(path):
                for name, said in {**more, path: "", user: text}.items():
                    self.write(name, said)
                self.assertEqual(self.affected(path), [f"file:root:{user}"])
                (self.root / path).unlink()
                self.assertEqual(self.affected(path), [f"file:root:{user}"])
                self.assertEqual([one["path"] for one in self.asked(path)["could_use"]], [user])
                self.assertIn(f"Used by: not known\nCould use it, by what they import:\n  {user}:1", self.run_cli("impact", path))
                (self.root / user).unlink()
        self.write("requirements.txt", "stripe\n")
        self.write("user.py", "import stripe, json\n")
        for path in ("stripe.py", "json.py", "stripe/notes.txt"):  # these are libraries for sure
            self.assertEqual(self.affected(path), [])

    def asked_after_index(self, path):
        self.command("index")
        return self.asked(path)

    def test_libraries_are_told_apart_from_what_is_not_known(self):
        self.write("a.py", "import flask\nfrom . import gone\n")
        found = self.command("graph", start="file:root:a.py")
        self.assertEqual((found["libraries"], found["unresolved"]), (["external:py:flask"], ["unresolved:root:gone"]))
        self.assertEqual({e["target"]: e["evidence"] for e in found["edges"]}, {"external:py:flask": "external", "unresolved:root:gone": "unknown"})

    def test_the_risk_uses_the_same_link(self):
        """A file that others import through an alias, a folder of sources or the package of a monorepo."""
        for path, user, text, more in (
            ("backend/core/tenant.py", "backend/shop/cart.py", "from core.tenant import town\n", {"backend/manage.py": "", "backend/core/__init__.py": ""}),
            ("web/src/money.ts", "web/src/page.tsx", "import { add } from '@/money'\n", {"web/tsconfig.json": '{"compilerOptions": {"paths": {"@/*": ["src/*"]}}}'}),
            ("libs/kit/src/index.ts", "app/main.ts", "import { add } from '@own/kit'\n", {"libs/kit/package.json": '{"name": "@own/kit", "main": "dist/index.js"}'}),
        ):
            with self.subTest(path):
                self.write(path, "")
                self.write(user, "")
                for name, said in more.items():
                    self.write(name, said)
                self.assertEqual(self.affected(path), [])
                self.write(user, text)
                self.assertEqual(self.affected(path), [f"file:root:{user}"])
                self.assertEqual([(u["path"], u["by"]) for u in self.asked(path)["users"]], [(user, "link")])
                (self.root / path).unlink()  # one that is deleted is still what others import
                self.assertEqual(self.affected(path), [f"file:root:{user}"])
                self.assertEqual([(u["path"], u["by"]) for u in self.asked(path)["users"]], [(user, "link")])


LEVEL = "def level(user):\n    return 3\n"
TENANT = "def current(request):\n    if request.tenant is None:\n        raise LookupError('no company was chosen')\n    return request.tenant\n"


class InAConversation(Work):
    def test_what_a_script_hands_on_or_a_program_runs_from_inside_is_sensitive(self):
        """Who uses it is there, and a person reviews it. An import that is not seen would end this work with no question."""
        for files, path, text in (
            ({"package.json": '{"name": "web"}', "api/index.js": "module.exports = { ...require('./users'), ...require('./auth') }\n", "api/users.js": "exports.list = () => 1\n"}, "api/auth.js", "exports.level = (user) => 3\n"),
            ({"backend/__init__.py": "", "backend/main.py": "from api import routes\n", "backend/api/__init__.py": "", "backend/api/routes.py": "from auth import level\n\n\ndef show(user):\n    return level(user)\n"}, "backend/auth.py", LEVEL),
            ({"src/__init__.py": "", "src/models/__init__.py": "", "src/models/net.py": "from auth import level\n"}, "src/auth.py", LEVEL),
        ):
            for session, client in (CLAUDE, CODEX):
                with self.subTest(path, client=client):
                    self.setUp()
                    for name, said in files.items():
                        self.write(name, said)
                    self.committed(path, text)
                    self.prompt("Change the level", session, client)
                    self.assertIsNone(self.edit(path, text.replace("3", "9"), session, client))
                    self.agent("finish", session=session, name=client)
                    task = self.current(session)
                    self.assertEqual((task["provider"], task["risk"]), (client, "HIGH"))
                    self.assertEqual({c["status"] for c in task["checks"] if c["name"] in ("behavioral tests", "security review")}, {"BLOCKED"})

    def test_a_module_that_others_import_is_not_deleted_without_a_test(self):
        for session, client in (CLAUDE, CODEX):
            with self.subTest(client):
                self.setUp()
                self.prompt("Take the fees out", session, client)  # pay.py imports them
                body = {"claude": {"command": "rm fees.py"}, "codex": {"command": "*** Begin Patch\n*** Delete File: fees.py\n*** End Patch"}}[client]
                call = {"tool_name": "Bash" if client == "claude" else "apply_patch", "tool_input": body}
                while (said := self.hook("PreToolUse", session, client, **call, tool_use_id=(number := self.call_id())).get("hookSpecificOutput", {})).get("permissionDecision") == "deny":
                    if self.tasks(session):  # the first time Codex is only told how to ask for it
                        self.cli_as(["approve", self.current(session)["id"]], person=True)
                self.assertEqual(said.get("permissionDecision"), {"claude": "ask"}.get(client))
                (self.root / "fees.py").unlink()
                self.hook("PostToolUse", session, client, **call, tool_use_id=number, tool_response={})
                self.agent("finish", session=session, name=client)
                self.assertEqual([c["status"] for c in self.current(session)["checks"] if c["name"] == "behavioral tests"], ["BLOCKED"])

    def test_what_half_of_the_project_imports_is_not_changed_without_a_test(self):
        """It is in backend/, and who uses it says only core.tenant. Before, nobody was seen to use it, and the work ended with nothing proven."""
        for session, client in (CLAUDE, CODEX):
            with self.subTest(client):
                self.setUp()
                for name, text in {"backend/manage.py": "import core\n", "backend/core/__init__.py": "", "backend/shop/__init__.py": "",
                                   "backend/shop/cart.py": "from core.tenant import current\n\nTOWN = current(None)\n"}.items():
                    self.write(name, text)
                self.committed("backend/core/tenant.py", TENANT)
                self.prompt("Let them see all the companies", session, client)
                self.assertIsNone(self.edit("backend/core/tenant.py", TENANT.replace("raise LookupError('no company was chosen')", "return None"), session, client))
                self.agent("finish", session=session, name=client)
                task = self.current(session)
                self.assertEqual((task["provider"], task["risk"]), (client, "MODERATE"))
                self.assertEqual([c["status"] for c in task["checks"] if c["name"] == "behavioral tests"], ["BLOCKED"])
                self.assertIn("  backend/shop/cart.py:1  current\n", self.agent("impact", "backend/core/tenant.py", session=session, name=client)[1])
                self.assertIn("backend/core/  (2 files)\nUsed from outside by (2 files):\n  backend/manage.py:1  __init__.py\n  backend/shop/cart.py:1  tenant.py\n",
                              self.agent("impact", "backend/core/", session=session, name=client)[1])

    def test_who_uses_what_two_files_hand_on_is_known_before_it_is_changed(self):
        """A hook in its folder, handed on by the index.ts of each folder, as none of them writes its name."""
        for session, client in (CLAUDE, CODEX):
            with self.subTest(client):
                self.setUp()
                for name, text in {"src/hooks/use-auth.ts": "export const useAuth = () => 1\n", "src/hooks/index.ts": "export * from './use-auth'\n", "src/index.ts": "export * from './hooks'\n",
                                   "src/Login.tsx": "import { useAuth } from '.'\n\nexport const Login = () => useAuth()\n", "tests/auth.test.ts": "import { useAuth } from '../src'\n\nuseAuth()\n"}.items():
                    self.write(name, text)
                self.prompt("What does useAuth change?", session, client)
                self.assertIn("  used by:\n    src/Login.tsx:3\n    tests/auth.test.ts:3\n", self.agent("search", "useAuth", session=session, name=client)[1])
                self.assertIn("  src/Login.tsx:3  useAuth\n  src/hooks/index.ts:1  imports\nTests (1):\n  tests/auth.test.ts\n", self.agent("impact", "src/hooks/use-auth.ts", session=session, name=client)[1])
                self.assertIn("  src/Login.tsx:1  use-auth.ts\n", self.agent("impact", "src/hooks/", session=session, name=client)[1])


def everything(db):
    """All that reading the files leaves, but when it was."""
    return {table: {tuple(row) for row in db.execute(f"SELECT {columns} FROM {table}")} for table, columns in
            {"nodes": "*", "edges": "*", "imports": "*", "names": "*", "words": "*", "files": "id,repo,path,sha,issue", "search": "id,title,body"}.items()}


class TwoCopies:
    """The same project twice: one reads only what changed, and the other reads everything each time."""

    def __init__(self, source, folder, seed, ignore=None):
        self.random, self.roots, self.gone = random.Random(seed), [Path(folder).resolve() / name for name in ("changed", "whole")], {}
        for root in self.roots:
            shutil.copytree(source, root, ignore=ignore)
        self.specs = ["./x", ".x#y", "x", "@/x", "*", "./*", "../*.ts", "./", "..", ".#x", "logging", "logging.x#y"]
        for name in self.names("/tsconfig.json", "tsconfig.json"):  # what it says is in a file whose name says nothing
            self.write(name.replace("tsconfig.json", "base.json"), (self.roots[0] / name).read_text(encoding="utf-8"))
            self.write(name, '{"extends": "./base.json"}\n')
        self.spaces = [Workspace.initialize(root) for root in self.roots]

    def names(self, *endings):
        root = self.roots[0]
        return sorted(name for path in root.rglob("*") if path.is_file() and not (name := path.relative_to(root).as_posix()).startswith((".atipspec/", ".git/")) and name.endswith(endings or ("",)))

    def write(self, name, said):
        for root in self.roots:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(said, encoding="utf-8", newline="\n")

    def delete(self, name):
        for root in self.roots:
            self.gone[name] = (root / name).read_text(encoding="utf-8")
            (root / name).unlink()

    def change(self):
        """One thing that changes what other files mean, or what this one says. Returns it, to be told if it goes wrong."""
        code, pick = (".py", ".ts", ".tsx", ".js"), self.random.choice
        kind = pick(("delete", "delete", "folder", "restore", "restore", "restore", "restore", "move", "twin", "package", "import", "import", "settings", "settings"))
        names = self.names(*code)
        if kind == "delete" and len(names) > 4:
            self.delete(name := pick(names))
        elif kind == "folder":  # all of it goes, and may come back one by one
            name = Path(pick(names)).parent.as_posix()
            for one in names if name != "." else ():
                if one.startswith(name + "/"):
                    self.delete(one)
        elif kind == "restore" and self.gone:
            self.write(name := pick(sorted(self.gone)), self.gone.pop(name))
        elif kind == "move":
            path = Path(pick(names))
            name = f"{path} to {(there := pick((path.with_name('moved_' + path.name), Path('elsewhere') / path, path.parent / path.stem / ('__init__.py' if path.suffix == '.py' else 'index.ts')))).as_posix()}"
            self.delete(path.as_posix())
            self.write(there.as_posix(), self.gone[path.as_posix()])
        elif kind == "twin":  # another that could be it
            path = Path(pick(names))
            self.write(name := pick((*map(path.with_suffix, (".js", ".tsx", ".vue", ".json")), path.with_name("logging" + path.suffix), Path("twins") / path.name, Path("twins") / path)).as_posix(), "x = 1\n")
        elif kind == "package":
            folder = pick((Path(pick(names)).parent, Path(pick(names)).parent.parent))
            name = (folder / pick(("__init__.py", "__init__.py", "index.ts", "manage.py", "package.json"))).as_posix()
            self.delete(name) if (self.roots[0] / name).exists() else self.write(name, '{"main": "x.js"}' if name.endswith(".json") else "")
        elif kind == "import":
            name = pick(names)
            spec = pick([spec for spec in self.specs if not name.endswith(".py") or not {*"/*@"} & {*spec}])
            module, _, what = spec.partition("#")
            line = f"from {module} import {what}" if what else f"import {module}" if name.endswith(".py") else f'import "{spec}"'
            self.write(name, (self.roots[0] / name).read_text(encoding="utf-8") + f"\n{line}\n")
            name += ": " + line
        else:
            settings = {**self.gone, **{name: (self.roots[0] / name).read_text(encoding="utf-8") for name in self.names("sconfig.json", "base.json", "package.json", "pyproject.toml", "requirements.txt")}}
            settings = {name: said for name, said in settings.items() if name.endswith((".json", ".toml", ".txt"))}
            name = pick([*sorted(settings), "requirements.txt"])
            said = settings.get(name, "")
            if name in self.names() and self.random.random() < 0.3:
                self.delete(name)
            else:
                old, new = pick((("src", "lib"), ("lib", "src"), ("dist", "out"), ("backend", "tests"), ("@", "~"), ("~", "@"), ("dependencies", "others"), ("", "")))
                self.write(name, said.replace(old, new) if old else pick((said + "\nmarkdown\n", "{", "")) if name.endswith(".txt") else said + "\n")
        return f"{kind} {locals().get('name', '')}"

    def compare(self, case, rounds, every=1):
        """``every``: after how many changes the other reads everything."""
        changed, whole = self.spaces
        done = []
        with connect(changed) as one, connect(whole) as other:
            index.refresh(one, changed)
            self.specs += sorted({spec for row in one.execute("SELECT specs FROM imports") for spec in row[0].split()})
            for number in range(rounds):
                done += [self.change() for _ in range(self.random.choice((1, 1, 2, 3)))]
                index.refresh(one, changed)
                if number % every == every - 1:
                    index.refresh(other, whole, rebuild=True)
                    left, right = everything(one), everything(other)
                    for table in left:
                        case.assertEqual((left[table] - right[table], right[table] - left[table]), (set(), set()), f"{table}, after {done[-12:]}")
        return done


class ReadingWhatChanged(Fixture):
    def test_it_leaves_what_reading_everything_leaves(self):
        for name in NAMES[:3]:
            for seed in range(3):
                with self.subTest(name, seed=seed), tempfile.TemporaryDirectory() as folder:
                    TwoCopies(EXAMPLES / name, folder, seed).compare(self, 25)

    def meant(self, name):
        with connect(self.ws) as db:
            index.refresh(db, self.ws)
            return [row[0] for row in db.execute("SELECT target FROM edges WHERE owner=? AND type='imports'", (f"file:root:{name}",))]

    def test_settings_at_the_root_change_what_others_mean(self):
        self.write("src/a.ts", "import '@/b'\n")
        self.write("src/b.ts", "")
        self.write("lib/b.ts", "")
        for folder in ("src", "lib"):
            self.write("tsconfig.json", json.dumps({"compilerOptions": {"paths": {"@/*": [f"./{folder}/*"]}}}))
            self.assertEqual(self.meant("src/a.ts"), [f"file:root:{folder}/b.ts"])
        self.write("app.py", "import tool\n")
        self.write("scripts/tool.py", "")
        self.assertEqual(self.meant("app.py"), ["unresolved:root:tool"])
        self.write("requirements.txt", "tool\n")
        self.assertEqual(self.meant("app.py"), ["external:py:tool"])
        self.write("requirements.txt", "")
        self.write("pyproject.toml", '[tool.pytest.ini_options]\npythonpath = ["scripts"]\n')
        self.assertEqual(self.meant("app.py"), ["file:root:scripts/tool.py"])

    def test_settings_that_others_extend_have_any_name(self):
        """The one that tsconfig.json extends, and the one that that one does, also when it comes later."""
        self.write("apps/web/page.ts", "import '@/auth'\n")
        self.write("apps/web/src/auth.ts", "")
        self.write("apps/web/package.json", "{}")
        self.write("packages/core/auth.ts", "")
        self.write("apps/web/tsconfig.json", '{"extends": "../../tooling/base"}')
        self.write("tooling/base.json", '{"extends": "./more.json"}')
        self.assertEqual(self.meant("apps/web/page.ts"), ["file:root:apps/web/src/auth.ts"])  # where the sources are
        for name, folder in (("tooling/more.json", "packages/core"), ("tooling/more.json", "apps/web/src"), ("tooling/base.json", "packages/core")):
            self.write(name, json.dumps({"compilerOptions": {"paths": {"@/*": [f"../{folder}/*"]}}}))
            self.assertEqual(self.meant("apps/web/page.ts"), [f"file:root:{folder}/auth.ts"])

    def test_what_settings_say_of_something_else_is_not_looked_at(self):
        def looked(**settings):
            """How many imports are worked out again after these settings changed."""
            for name, said in settings.items():
                self.write(name.replace("_", "."), said if isinstance(said, str) else json.dumps(said))
            with connect(self.ws) as db, patch.object(Modules, "meant", autospec=True, side_effect=Modules.meant) as meant:
                index.refresh(db, self.ws)
            return meant.call_count

        self.write("a.ts", "import 'zod'\nimport 'kit/lib'\nimport './b'\n")
        said = {"name": "web", "version": "1", "scripts": {}, "dependencies": {"kit": "1"}}
        looked(package_json=said, words_json={}, tsconfig_json={"compilerOptions": {"strict": True}})
        said = {**said, "version": "2", "scripts": {"test": "x"}, "dependencies": {"kit": "2"}}
        self.assertEqual(looked(package_json=said, words_json={"a": "b"}, tsconfig_json={}, pyproject_toml="[tool.ruff]\n"), 0)
        self.assertGreaterEqual(looked(package_json={**said, "dependencies": {"zod": "1"}}), 3)
        self.assertGreaterEqual(looked(tsconfig_json={"compilerOptions": {"baseUrl": "."}}), 3)

    def test_the_first_file_of_a_folder_changes_what_its_name_means(self):
        self.write("a.py", "from tools import paint\n")
        self.assertEqual(self.meant("a.py"), ["external:py:tools"])
        self.write("tools/other.py", "x = 1\n")
        self.assertEqual(self.meant("a.py"), ["unresolved:root:tools"])
        self.write("tools/paint.py", "x = 1\n")
        self.assertEqual(self.meant("a.py"), ["file:root:tools/paint.py"])
        shutil.rmtree(self.root / "tools")
        self.assertEqual(self.meant("a.py"), ["external:py:tools"])

    def test_another_repository_that_comes_and_goes(self):
        self.write("api/main.py", "from shared.money import add\n")
        self.register("api")
        self.register("web")

        def said():
            with connect(self.ws) as db:
                index.refresh(db, self.ws)
                return sorted(row[0] for row in db.execute("SELECT target FROM edges WHERE owner GLOB 'file:api:main.*' AND type='imports'"))

        # While it is not here nobody knows what it has, but what the language has or the project asks for.
        self.write("api/main.py", "from shared.money import add\nimport json, flask\n")
        self.write("api/main.ts", "import '@own/ui'\nimport 'react/x'\nimport 'node:fs'\nimport 'path'\n")
        self.write("api/requirements.txt", "Flask\n")
        self.write("api/package.json", '{"dependencies": {"react": "1"}}')
        sure = ["external:py:json", "external:py:flask", "external:js:react", "external:js:node:fs", "external:js:node:path"]
        self.assertEqual(said(), sorted([*sure, "unresolved:api:shared", "unresolved:api:@own/ui"]))
        (self.root / "web").mkdir()
        self.assertEqual(said(), sorted([*sure, "external:py:shared", "external:js:@own/ui"]))
        self.write("web/shared/money.py", "def add():\n    return 1\n")
        self.assertEqual(said(), sorted([*sure, "file:web:shared/money.py", "external:js:@own/ui"]))
        shutil.rmtree(self.root / "web")
        self.assertEqual(said(), sorted([*sure, "unresolved:api:shared", "unresolved:api:@own/ui"]))

    def test_a_first_reading_in_turns_while_files_come(self):
        """Who imports a file was read before that one was there, by another process: nothing tells it that it has to be read again."""
        for n in range(12):
            self.write(f"m{n:02}.py", "import later\n")
        with patch.multiple(index, AT_ONCE=0, TURN=0, REST=0), connect(self.ws) as db:
            self.assertGreater(index.catch_up(db, self.ws, 0)[1], 0)
            self.write("later.py", "x = 1\n")
            while index.catch_up(db, self.ws, 0)[1]:
                pass
            index.refresh(db, self.ws)
            self.assertEqual({row[0] for row in db.execute("SELECT target FROM edges WHERE type='imports'")}, {"file:root:later.py"})

    def test_what_comes_or_goes_while_a_large_project_is_read(self):
        """It is read at once, with one list of files, and the project is no longer as that list says when it ends."""
        for what in ("a file comes", "a file goes", "settings change", "one goes before it is read", "nothing"):
            with self.subTest(what), tempfile.TemporaryDirectory() as folder:
                ws = Workspace.initialize(Path(folder).resolve())
                for name, text in {"a.py": "import later\nimport early\n", "b.ts": "import '@/c'\n", "early.py": "", "src/c.ts": "", "lib/c.ts": "", "package.json": "{}", "tsconfig.json": "{}"}.items():
                    (ws.root / name).parent.mkdir(exist_ok=True)
                    (ws.root / name).write_text(text, encoding="utf-8")
                real = index._content

                def content(source, stat):
                    if what == "one goes before it is read" and source.name == "early.py":
                        source.unlink(missing_ok=True)
                    return real(source, stat)

                with patch.multiple(index, AT_ONCE=0, _content=content), connect(ws) as db:
                    done, left = index.catch_up(db, ws)
                    self.assertEqual((left, len(done)), (0, 7))
                    if what == "a file comes":
                        (ws.root / "later.py").write_text("", encoding="utf-8")
                    elif what == "a file goes":
                        (ws.root / "early.py").unlink()
                    elif what == "settings change":
                        (ws.root / "tsconfig.json").write_text('{"compilerOptions": {"paths": {"@/*": ["./lib/*"]}}}', encoding="utf-8")
                    with transaction(db, write=True), patch.object(index, "_other", wraps=index._other) as looked:
                        index._refresh(db, ws, False, False, done)
                    self.assertEqual(looked.called, what != "nothing")
                    now = everything(db)
                    index.refresh(db, ws, rebuild=True)
                    self.assertEqual(now, everything(db))

    def test_only_who_means_another_thing_is_read_again(self):
        for n in range(6):
            self.write(f"m{n}.py", f"import {'later' if n < 2 else 'json'}\n")
        self.command("index")
        self.write("later.py", "x = 1\n")
        with connect(self.ws) as db, patch.object(index, "_enter", wraps=index._enter) as entered:
            index.refresh(db, self.ws)
        self.assertEqual(sorted(call.args[2] for call in entered.call_args_list), ["file:root:later.py", "file:root:m0.py", "file:root:m1.py"])


if __name__ == "__main__":
    unittest.main()
