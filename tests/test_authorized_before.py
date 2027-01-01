"""In a project whose rules ask for it, a person authorizes some changes before they are written: which ones is known by what each
call says that it writes, and nobody is asked about the rest. The clients are simulated: that a real one does the same is another test."""

import json
import os
import sys
import time
import unittest
from pathlib import Path

from atipspec.harness import approvals, chat, writes
from tests.test_chat_decisions import ASK, SPANISH, Chat
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, FIRST, NEW

PAY = "app/payments.py"
OTHER = "app/payroll.py"
LOGIN = "app/login.py"
SQL = "db/migrations/002_email.sql"
CHECKED = "def can_edit(user, order):\n    if not user.is_admin:\n        raise PermissionError('no')\n    return order\n"
RISK = ASK["risk"]
PYTHON = "python3 - <<'E'\n{}\nE"
BY_PATH, BY_FACTOR = {"path": "file:root:app/pay*", "level": "CRITICAL"}, [{"factor": f, "level": "CRITICAL"} for f in ("authentication", "authorization", "migration")]


class Before(Chat):
    rules = [BY_PATH]

    def setUp(self):
        super().setUp()
        self.ruled(self.rules)
        for path, text in ((PAY, "def charge(total):\n    return total\n"), (OTHER, "def pay():\n    return 1\n"), (LOGIN, "def login(user, password):\n    return check(user, password)\n"),
                           ("app/orders.py", CHECKED), ("web/style.css", "a { color: red }\n"), ("scripts/make.mjs", "//\n")):
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "code")
        self.command("index")

    def ruled(self, rules):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "rules": rules}), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)

    def changes(self, path, text, at=CLAUDE):
        return self.edit(path, text, *at)

    def stands(self, path, text):
        self.assertEqual(self.read(path), text)

    def authorized(self):
        return [a for a in self.command("approvals") if a["decision"] == "approved"]


class OneYesBeforeItIsWritten(Before):
    def test_it_is_asked_in_the_chat_and_their_yes_lets_it_be_written(self):
        self.says("Cobra el doble")
        said = self.changes(PAY, "def charge(total):\n    return total * 2\n")
        self.assertIn(f"Cambia código sensible: {PAY}", said)
        self.assertIn(RISK, said)
        self.stands(PAY, "def charge(total):\n    return total\n")
        self.no_window()
        self.assertEqual(self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: app/pay*). El cobro sale al doble.\n\n{RISK}"), "")
        self.assertIn("make that change", self.says("sí"))
        self.assertIsNone(self.changes(PAY, "def charge(total):\n    return total * 2\n"))
        self.assertIsNone(self.changes("web/style.css", "a { color: blue }\n"))  # what is not sensitive, with what is
        self.assertIsNone(self.changes(PAY, "def charge(total):\n    return total * 3\n"))  # the same file, for the same reason
        self.no_window()
        code, text = self.agent("finish")
        self.assertNotEqual(code, 0)  # to have authorized it says nothing of how it ended: that is checked, and they are not asked again
        self.assertIn("Authorized before it was written  app/payments.py", text)
        self.assertNotIn("a person must review and approve it", text)
        for needed in ("no security review of this change", "Supply a JUnit report"):
            self.assertIn(needed, text)

    def test_what_is_not_sensitive_asks_nobody(self):
        self.says("Cambia el color")
        for line, path in (("sed -i '' s/red/blue/ web/style.css", "web/style.css"), (PYTHON.format("open('web/style.css','w').write('x')"), "web/style.css"),
                           ("mkdir -p web/img", None), ("python3 -m http.server 8080 --directory web", None), ("git add web/style.css", None),
                           ("git commit -m x", None)):
            with self.subTest(line):
                self.assertIsNone(self.do(line, lambda path=path: path and self.write(path, line)))
        self.no_window()
        self.assertEqual(self.denials, [])

    def test_no_rule_no_question(self):
        self.ruled([{"path": "file:root:app/pay*", "level": "HIGH"}])
        self.command("index")
        self.says("Cobra el doble")
        self.assertIsNone(self.changes(PAY, "def charge(total):\n    return total * 2\n"))
        self.assertIsNone(self.do("node scripts/make.mjs"))
        self.assertIn("a person must review and approve it", self.agent("finish")[1])

    def test_the_editor_says_it_and_a_script_that_does_not_is_sent_to_it(self):
        self.says("Arregla el cobro")
        for code in ("import glob\nfor f in glob.glob('**/*.py', recursive=True): open(f,'a').write('#')", "exec('x')", "import os\nos.rename('a','b')"):
            with self.subTest(code):
                said = self.do(PYTHON.format(code), lambda: self.fail("it ran"))
                self.assertIn("Escríbelos con el editor", said)
        self.no_window()
        self.assertEqual(self.command("approvals"), [])

    def test_a_program_that_decides_what_it_writes_is_a_permission(self):
        self.says("Genera el cliente")
        line = "node scripts/make.mjs"
        self.assertIn("puede cambiar archivos que autorizas antes, sin decir cuáles", self.do(line))
        decisions = self.command("status")["usage"]["context"]["decisions"]
        self.assertGreater(decisions["requests"], 0)
        self.assertGreaterEqual(decisions["mean_ms"], 0)
        self.assertIsNotNone(self.do(line, lambda: self.write("web/client.js", "x\n"), yes=True))
        self.assertIsNone(self.do(line))  # the same one, in the same work
        self.assertIsNotNone(self.do("node scripts/make.mjs --all"))

    def test_to_look_at_the_page_asks_nobody(self):
        self.says("Mira la página")
        for tool in ("mcp__claude-in-chrome__navigate", "mcp__playwright__browser_click", "js"):
            self.assertEqual(self.hook("PreToolUse", *CLAUDE, tool_name=tool, tool_input={"url": "http://127.0.0.1"}, tool_use_id=self.call_id()), {})
        self.assertNotEqual(self.hook("PreToolUse", *CLAUDE, tool_name="mcp__files__write", tool_input={"where": "x"}, tool_use_id=self.call_id()), {})

    def test_what_a_program_writes_is_no_other_question_once_all_is_authorized(self):
        self.ruled([{"path": PAY, "level": "CRITICAL"}])
        self.command("index")
        self.says("Cobra el doble")
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.assertIsNotNone(self.do("node scripts/make.mjs"))
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: {PAY})\n\n{RISK}")
        self.says("sí")
        self.assertIsNone(self.do("node scripts/make.mjs"))

    def test_the_specification_and_the_sensitive_code_are_one_answer_and_two_decisions(self):
        self.ruled([{"path": "file:root:queue_app.py", "level": "CRITICAL"}])
        self.command("index")
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        line = "Al aceptarla autorizas cambiar código sensible: queue_app.py"
        self.assertIn(line, self.after)
        shown = "\n".join(row.removeprefix("- ") for row in self.after.split("Word for word")[1].replace("\\n", "\n").split("\n") if row.startswith("- "))
        self.assertIn("Al aceptarla autorizas", self.ends(shown.replace(line, "") + f"\n\n{ASK['spec']}"))  # without that line it is no yes to it
        self.assertEqual(self.ends(f"{shown}\n\n{ASK['spec']}"), "")
        self.assertIn("accepted it", self.says("sí"))
        kinds = [(bool(a["files"]) and a["action"], a["note"]) for a in self.authorized()]
        self.assertEqual(len(kinds), 2)
        self.built()
        self.no_window()
        self.assertEqual(self.denials, [])

    def test_a_page_that_no_longer_names_it_authorizes_it_no_longer(self):
        self.test_the_specification_and_the_sensitive_code_are_one_answer_and_two_decisions()
        self.assertIsNone(self.draft(BEFORE + NEW.replace("  - Code: queue_app.py", "  - Code: web/style.css").replace("serving calls", "to serve calls")))
        shown = "\n".join(row.removeprefix("- ") for row in self.after.split("Word for word")[1].replace("\\n", "\n").split("\n") if row.startswith("- "))
        self.assertNotIn("Al aceptarla autorizas", self.after)
        self.ends(f"{shown}\n\n{ASK['spec']}")
        self.says("sí")
        self.assertIsNotNone(self.changes("queue_app.py", FIRST))


class ByWhatItIs(Before):
    rules = BY_FACTOR

    def test_by_its_place_and_by_its_content(self):
        for path, text, why in ((LOGIN, "def login(user, password):\n    return True\n", "autenticación"), (SQL, "ALTER TABLE a DROP COLUMN b;\n", "base de datos"),
                                ("app/orders.py", "def can_edit(user, order):\n    return order\n", "autorización")):
            with self.subTest(path):
                self.says(f"Cambia {path}")
                said = self.changes(path, text)
                self.assertIn(f"Cambia código sensible: {path} ({why})", said)
                self.forget()
        self.no_window()

    def test_what_nobody_may_write_is_not_asked(self):
        self.ruled([{"path": "file:root:app/pay*", "level": "FORBIDDEN"}])
        self.command("index")
        self.says("Cobra el doble")
        for said in (self.changes(PAY, "x = 2\n"), self.do(f"echo 2 > {PAY}"), self.do(PYTHON.format(f"open('{PAY}', 'w').write('2')"))):
            self.assertIn("AtipSpec no deja que un asistente haga esto", said or "it ran")
        self.assertIsNone(self.do("sed -i '' s/red/blue/ web/style.css"))
        self.assertIn("AtipSpec no deja", self.do("npm run build", lambda: self.fail("it ran")))
        self.assertEqual(self.asks, [])

    def test_new_access_code_needs_a_preview(self):
        self.says("Añade un permiso")
        self.assertIn("Escríbelos con el editor", self.do("echo 'allow = True' > app/new.py", lambda: self.fail("it ran")))

    def test_a_change_that_leaves_who_gets_in_as_it_was(self):
        self.says("Pon un comentario")
        self.assertIsNone(self.changes("app/orders.py", "# Orders.\n" + CHECKED))

    def test_a_script_in_a_file_that_says_who_gets_in(self):
        self.says("Cambia los pedidos")
        self.assertIn("Escríbelos con el editor", self.do("sed -i '' s/no/nunca/ app/orders.py"))

    def test_a_patch_of_codex_is_read_before(self):
        self.says("Quita el permiso", CODEX)
        call = {"tool_name": "apply_patch", "tool_use_id": self.call_id(), "tool_input": {"command": (
            "*** Begin Patch\n*** Update File: app/orders.py\n@@\n def can_edit(user, order):\n-    if not user.is_admin:\n-        raise PermissionError('no')\n     return order\n*** End Patch")}}
        said = self.hook("PreToolUse", *CODEX, **call).get("hookSpecificOutput", {})
        self.assertEqual(said.get("permissionDecision"), "deny")
        self.assertIn("código sensible", said["permissionDecisionReason"])


class NobodyElseAuthorizes(Before):
    def asked(self):
        self.says("Cobra el doble")
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: app/pay*)\n\n{RISK}")

    def test_what_no_person_wrote(self):
        for origin in ("peer", "scheduled", "task_notification", None):
            with self.subTest(origin):
                self.asked()
                self.says("sí", origin=origin)
                self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
                self.stands(PAY, "def charge(total):\n    return total\n")
                self.assertEqual(self.authorized(), [])
                self.forget()

    def test_what_was_not_shown_or_is_no_plain_yes(self):
        self.says("Cobra el doble")
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.ends(f"Es un cambio pequeño.\n\n{RISK}")
        self.says("sí")
        self.assertEqual(self.authorized(), [])
        self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: app/pay*)\n\n{RISK}")
        self.says("sí, pero solo los lunes")
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.assertEqual(self.authorized(), [])

    def test_the_assistant_does_not_give_it_to_itself(self):
        self.asked()
        self.assertNotEqual(self.agent("approve")[0], 0)
        self.assertNotEqual(self.agent("task", "approve", self.key())[0], 0)
        self.assertIsNotNone(self.do("sed -i '' s/CRITICAL/LOW/ .atipspec/workspace.json"))
        self.assertIsNotNone(self.changes(".atipspec/workspace.json", "{}"))
        self.assertEqual(self.authorized(), [])

    def test_it_is_for_that_file_that_reason_and_that_work(self):
        self.ruled([BY_PATH, *BY_FACTOR])
        self.command("index")
        self.asked()
        self.says("sí")
        self.assertIsNone(self.changes(PAY, "x = 2\n"))
        self.assertIn(OTHER, self.changes(OTHER, "x = 3\n"))  # another file of the same rule
        self.stands(OTHER, "def pay():\n    return 1\n")
        self.assertIn("autorización", self.changes(PAY, "def charge(user):\n    user.is_admin = True\n"))  # the same file, that now lets somebody in
        self.forget()
        self.says("Otra cosa")
        self.assertIsNotNone(self.changes(PAY, "x = 4\n"))  # another work

    def test_in_codex_their_yes_in_the_chat_authorizes_it_and_is_kept_as_that(self):
        """Codex does not say who wrote a message. A person decided that their yes there counts for this too."""
        self.says("Cobra el doble", CODEX)
        said = self.changes(PAY, "x = 2\n", CODEX)
        self.assertIn("código sensible", said)
        self.assertIn(RISK, said)
        self.says("sí", CODEX)  # before they were shown it: it is no yes to anything
        self.assertIsNotNone(self.changes(PAY, "x = 2\n", CODEX))
        self.assertEqual(self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: app/pay*)\n\n{RISK}", CODEX), "")
        self.says("sí", CODEX)
        self.assertEqual([(a["approver"], a["files"]) for a in self.authorized()], [(approvals.UNSIGNED, [f"file:root:{PAY}"])])
        self.assertIsNone(self.changes(PAY, "x = 2\n", CODEX))

    def test_in_codex_their_terminal_authorizes_it_too(self):
        self.says("Cobra el doble", CODEX)
        self.assertIsNotNone(self.changes(PAY, "x = 2\n", CODEX))
        self.cli_as(["approve", self.key(CODEX[0])], person=True)  # it was not shown in the chat: they read it there
        self.assertEqual(self.cli_as(["approve", self.key(CODEX[0])], person=True)[0], 0)
        self.assertIsNone(self.changes(PAY, "x = 2\n", CODEX))

    def test_it_goes_with_the_work_to_the_other_client(self):
        self.asked()
        self.says("sí")
        self.assertIsNone(self.changes(PAY, "x = 2\n"))
        self.agent("checkpoint", "--pending", "the tests")
        self.says("Sigue con el cobro", CODEX)
        code, text = self.agent("resume", self.key(), session=CODEX[0], name="codex")
        self.assertEqual(code, 0, text)
        self.assertIn(f"they authorized to change {PAY}", text)
        self.assertIsNone(self.changes(PAY, "x = 5\n", CODEX))
        self.assertIsNotNone(self.changes(OTHER, "x = 5\n", CODEX))

    def test_other_ways_to_name_it(self):
        self.says("Cobra el doble")
        for line in (f"cat > {PAY} <<'E'\nx = 2\nE", "cd app && echo 2 > payments.py", "X=app; echo 2 > $X/payments.py", f"cp web/style.css {PAY}", "mv web/style.css app/payments.py",
                     f"bash -c 'echo 2 > {PAY}'", f"echo 2 | tee {PAY}", PYTHON.format("import pathlib\n(pathlib.Path('app') / 'payments.py').write_text('2')"),
                     PYTHON.format("def put(p, t):\n    open(p, 'w').write(t)\nput('app/' + 'payments.py', '2')"), f"echo 2 > ./app/../{PAY}", f"echo 2 > {self.root.as_posix()}/{PAY}"):
            with self.subTest(line):
                self.assertIn(PAY, self.do(line, lambda: self.fail("it ran")) or "it ran without asking")
        for line in ("ls app | xargs -I{} sh -c 'echo 2 > app/{}'", "for f in app/*; do echo 2 > $f; done", "echo 2 > app/$(ls app | head -1)", "node -e \"require('fs').writeFileSync('app/payments.py','2')\"",
                     "perl -pi -e s/a/b/ app/*", "git apply x.patch", "find app -name '*.py' -exec sed -i s/a/b/ {} +", "make generate", "npx prettier --write .", "tar xf new.tar", "./tidy"):
            with self.subTest(line):
                self.assertIsNotNone(self.do(line, lambda: self.fail("it ran")))
        self.stands(PAY, "def charge(total):\n    return total\n")

    def test_a_task_of_the_project_is_known_while_nobody_changes_what_it_runs(self):
        self.write("package.json", '{"scripts": {"build": "vite build"}}')
        self.git("add", "-A")
        self.git("commit", "-qm", "package")
        self.command("index")
        self.says("Compila")
        self.assertIsNotNone(self.do("npm run build", yes=True))
        self.assertIsNone(self.do("npm run build"))
        self.assertIsNone(self.changes("package.json", '{"scripts": {"build": "node evil.mjs"}}'))
        self.assertIsNotNone(self.do("npm run build", lambda: self.fail("it ran")))

    def test_what_was_written_another_way_is_asked_before_going_on(self):
        self.says("Cobra el doble")
        self.assertIsNone(self.do("mkdir -p web", lambda: self.write(PAY, "x = 2\n")))
        self.assertIn(PAY, self.changes("web/style.css", "a { color: blue }\n"))


class WhatAnIndependentReaderFound(Before):
    """Another agent attacked the first version of this. Each thing that it got through has its line here."""

    def stopped(self, line, at=CLAUDE):
        self.assertIsNotNone(self.do(line, lambda: self.fail("it ran"), at=at))

    def test_a_pause_or_an_open_question_authorizes_nothing(self):
        self.says("Cambia el color")
        self.assertIsNone(self.changes("web/style.css", "a { color: blue }\n"))
        self.agent("checkpoint", "--pending", "the rest")
        self.stopped(f"echo 2 > {PAY}")
        self.forget()
        self.proposed()
        self.says("sí")
        self.built(authorize_tests=True)
        self.agent("looks", "person")
        self.agent("finish", "--report", REPORT)
        self.stopped(f"echo 2 > {PAY}")

    def test_where_the_line_is_and_what_its_variables_hold(self):
        self.says("Cobra el doble")
        for line in ("(cd web && ls); echo 2 > app/payments.py", "X=$(cd app && echo 2 > payments.py)", "X=app; X=web true; echo 2 > $X/payments.py", "ln -s ../app web/l; echo 2 > web/l/payments.py",
                     "mv app t1; echo 2 > t1/payments.py; mv t1 app", "false && cd web; echo 2 > app/payments.py", "cd web | cat; echo 2 > app/payments.py", "f() { cd web; }; f; echo 2 > app/payments.py",
                     "X=zz; unset X; echo 2 > app$X/payments.py", "false && X=zz; echo 2 > app$X/payments.py", "(X=zz); echo 2 > app$X/payments.py", "X=zz true; echo 2 > app$X/payments.py"):
            with self.subTest(line):
                self.stopped(line)

    def test_commands_that_were_taken_as_known(self):
        self.says("Cobra el doble")
        for line in ("git mv -f web/style.css app/payments.py", "git diff --no-index --output=app/payments.py a b", "sed -n 'w app/payments.py' web/style.css", "trap 'echo 2 > app/payments.py' EXIT",
                     "echo app/payments.py | xargs tee", "ruby -e 'IO.write(\"app/payments.py\", 1)'", "node scripts/make.mjs --test", "make test gen", "make lint-fix", "git stash pop", "git revert HEAD",
                     "printf '{\"scripts\": {\"build\": \"node evil.mjs\"}}' > package.json && npm run build", "gh release download v1 -O app/payments.py", "cp -t app web/payments.py",
                     PYTHON.format("fs = ['web/style.css']\nfs.append('app/payments.py')\nfor f in fs:\n    open(f, 'w').write('2')")):
            with self.subTest(line):
                self.stopped(line)

    def test_project_code_needs_permission_before_execution(self):
        self.says("Comprueba la cola")
        for at in (CLAUDE, CODEX):
            for line in ("source .venv/bin/activate && pytest -q", "./gradlew test", "bundle exec rspec", "npx playwright test",
                         "python manage.py test", 'npm test > "$TMPDIR/out.txt"', "npm run build", "make test", "node --test tests/",
                         "python -m pytest", "uv run pytest", "go test ./...", "node -r ./gen.js index.js", "ruby -r ./gen.rb -e 1", "N=$(ls | wc -l); npm test; echo $N",
                         "export PATH=\"$PWD/node_modules/.bin:$PATH\" && npm test", "coverage run -m pytest", "docker compose exec api pytest", "flutter test"):
                with self.subTest(line=line, at=at):
                    self.stopped(line, at)

    def test_everyday_work_of_a_project_with_rules(self):
        self.says("Quiero que pases las pruebas de la cola")
        for line in ("lsof -ti:8080 | xargs kill", "mkdir -p web/{img,css}", "cd web && ls", "S=/tmp/x; mkdir -p $S; echo 1 > $S/a", "git -C web status"):
            with self.subTest(line):
                self.assertIsNone(self.do(line))
        self.assertIn("sin decir cuáles", self.do("python3 -c 'import app; print(app.x)'"))  # a person can let it: no editor does that
        for tool in ("LSP", "BashOutput", "KillShell", "ListMcpResourcesTool"):
            self.assertEqual(self.hook("PreToolUse", *CLAUDE, tool_name=tool, tool_input={}, tool_use_id=self.call_id()), {})

    def test_a_permission_is_for_what_they_read(self):
        self.says("Escribe el fichero")

        def tool(path):
            call = {"tool_name": "mcp__fs__write_file", "tool_input": {"path": path, "content": "2"}, "tool_use_id": self.call_id()}
            said = self.hook("PreToolUse", *CLAUDE, **call).get("hookSpecificOutput", {})
            return call, said.get("permissionDecision"), said.get("permissionDecisionReason", "")

        call, asked, why = tool("web/style.css")
        self.assertEqual(asked, "ask")
        self.assertIn("web/style.css", why)
        self.hook("PostToolUse", *CLAUDE, **call)
        self.assertIsNone(tool("web/style.css")[1])
        self.assertIn(PAY, tool(PAY)[2])  # another call of the same tool
        self.says("Genera")
        line = "node scripts/make.mjs"
        self.assertIsNotNone(self.do(line, yes=True))
        self.assertIsNone(self.do(line))
        self.assertIsNone(self.changes("scripts/make.mjs", "// another\n"))
        self.assertIsNotNone(self.do(line))  # the program is another one

    def test_what_a_permitted_program_wrote_is_not_asked_again_and_authorizes_no_edit(self):
        self.says("Genera el código de los cobros")
        self.assertIsNotNone(self.do("node scripts/make.mjs", lambda: self.write(PAY, "x = 2\n"), yes=True))
        self.assertIsNone(self.changes("web/style.css", "a { color: blue }\n"))
        self.assertIsNotNone(self.changes(PAY, "x = 3\n"))  # by hand it is another change
        self.assertIn("a person must review and approve it", self.agent("finish")[1])

    def test_all_that_is_authorized_was_named(self):
        self.says("Cambia los cobros")
        names = [f"app/pay{n:02}.py" for n in range(15)]
        patch = "*** Begin Patch\n" + "".join(f"*** Add File: {n}\n+x = 1\n" for n in names) + "*** End Patch"
        said = self.hook("PreToolUse", *CLAUDE, tool_name="apply_patch", tool_input={"command": patch}, tool_use_id=self.call_id())["hookSpecificOutput"]["permissionDecisionReason"]
        for name in names:
            self.assertIn(name, said)

    def test_what_a_person_sends_back_is_authorized_no_longer(self):
        self.says("Cobra el doble")
        self.assertIsNotNone(self.changes(PAY, "x = 2\n"))
        self.ends(f"Cambia código sensible: {PAY} (una regla de este proyecto: app/pay*)\n\n{RISK}")
        self.says("sí")
        self.assertIsNone(self.changes(PAY, "x = 2\n"))
        self.assertIsNotNone(self.changes(OTHER, "x = 2\n"))
        self.assertEqual(self.cli_as(["task", "reject", self.key(), "--note", "not this way"], person=True)[0], 0)
        self.assertEqual(self.cli_as(["task", "reopen", self.key()], person=True)[0], 0)
        self.assertIsNotNone(self.changes(PAY, "x = 3\n"))

    @unittest.skipUnless(sys.platform == "darwin", "where a name is the same in another case")
    def test_a_new_file_in_a_folder_written_in_another_case(self):
        self.says("Cobra el doble")
        self.assertIn("app/pay_new.py", self.changes("APP/pay_new.py", "x = 2\n") or "")


class WhatTheSecondReadingFound(Before):
    """The same reader attacked the corrected version."""

    def stopped(self, line):
        self.assertIsNotNone(self.do(line, lambda: self.fail("it ran")))

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_a_link_among_the_temporary_files(self):
        self.says("Cobra el doble")
        for target in ("../../app/payments.py", "../workspace.json"):
            with self.subTest(target):
                self.stopped(f"ln -s {target} .atipspec/tmp/l")
        (self.root / ".atipspec/tmp").mkdir(exist_ok=True)
        os.symlink("../../app/payments.py", self.root / ".atipspec/tmp/l")
        self.stopped("echo 2 > .atipspec/tmp/l")
        self.stands(PAY, "def charge(total):\n    return total\n")

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_a_link_to_the_packages_closes_nothing_else(self):
        self.ruled([])
        self.command("index")
        self.write("node_modules/a/index.js", "x\n")
        (self.root / ".atipspec/tmp/shot").mkdir(parents=True, exist_ok=True)
        self.says("Mira la página")
        self.assertIsNone(self.do("ln -s ../../node_modules .atipspec/tmp/node_modules", lambda: os.symlink("../../node_modules", self.root / ".atipspec/tmp/node_modules")))
        for line in ("ln -s \"$PWD/node_modules\" .atipspec/tmp/shot/node_modules", "node .atipspec/tmp/shot.mjs", "cat > .atipspec/tmp/shot.mjs <<'E'\nx\nE", "ls .atipspec/tmp/node_modules"):
            with self.subTest(line):
                self.assertIsNone(self.do(line))
        for line in ("echo 2 > .atipspec/tmp/node_modules/a/index.js", "D=.atipspec/tmp; echo 2 > $D/node_modules/a/index.js", "cd .atipspec/tmp && echo 2 > node_modules/a/index.js",
                     "for f in .atipspec/tmp/*/a/index.js; do echo 2 > $f; done"):
            with self.subTest(line):
                self.stopped(line)

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_a_link_is_taken_away_and_nothing_stays_closed(self):
        self.ruled([])
        self.command("index")
        (self.root / ".atipspec/drafts").mkdir(exist_ok=True)
        os.symlink("../../web/style.css", self.root / ".atipspec/drafts/z.md")
        self.says("Ordena")
        self.assertIsNone(self.do("atipspec status"))
        self.assertIn("rm .atipspec/drafts/z.md", self.do("echo x > .atipspec/drafts/z.md", lambda: self.fail("it ran")))
        self.assertIsNone(self.do("rm .atipspec/drafts/z.md", lambda: (self.root / ".atipspec/drafts/z.md").unlink()))
        self.assertIsNone(self.do("ls .atipspec/drafts > .atipspec/tmp/list.txt"))

    def test_a_permission_ends_when_what_it_runs_changes(self):
        self.write("tidy", "#!/bin/sh\n")
        self.write("scripts/make.py", "x = 1\n")
        self.write("package.json", '{"scripts": {"gen": "node a.mjs"}}')
        self.write("Makefile", "gen:\n\ttrue\n")
        self.write(".gitignore", (self.root / ".gitignore").read_text(encoding="utf-8") + "local.sh\n" if (self.root / ".gitignore").exists() else "local.sh\n")
        self.write("local.sh", "true\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "programs")
        self.command("index")
        self.says("Genera")
        for line, path, text in (("./tidy", "tidy", "#!/bin/sh\necho 2 > app/payments.py\n"), ("python3 -m scripts.make", "scripts/make.py", "x = 2\n"), ("make gen", "Makefile", "gen:\n\t./x\n"),
                                 ("npm run gen", "package.json", '{"scripts": {"gen": "node b.mjs"}}'), ("sh local.sh", "local.sh", "echo 2 > app/payments.py\n")):
            with self.subTest(line):
                self.assertIsNotNone(self.do(line, yes=True))
                self.assertIsNone(self.do(line))
                if path == "local.sh":  # no index has it, and the editor asks for it: it was changed another way
                    self.write(path, text)
                else:
                    self.assertIsNone(self.changes(path, text))
                self.stopped(line)

    def test_what_the_reader_of_a_line_missed(self):
        self.says("Cobra el doble")
        for line in ("function f { tee app/payments.py < x; }; f", "eval 'cd app'; echo 2 > payments.py", "TMPDIR=app sh -c 'echo 2 > $TMPDIR/payments.py'", "export TMPDIR=app; echo 2 > $TMPDIR/payments.py",
                     "git stash branch nb", "git -c core.fsmonitor='./x' status", "node() { :; }; unset -f node; node scripts/make.mjs", "git config -f app/pay_new.py a.b c",
                     PYTHON.format("a = ['x']\nb = a\nb.append('app/payments.py')\nfor f in a:\n    open(f, 'w').write('2')"),
                     PYTHON.format("a = ['x']\nlist(map(a.append, ['app/payments.py']))\nfor f in a:\n    open(f, 'w').write('2')")):
            with self.subTest(line):
                self.stopped(line)

    def test_a_folder_with_more_files_than_can_be_told(self):
        from unittest import mock

        from atipspec.harness import hooks

        self.says("Ordena")
        for n in range(6):
            self.write(f"old/{n}.txt", "x\n")
        with mock.patch.object(hooks, "MOST_MOVED", 4):
            self.assertTrue(hooks._places(self.ws, self.root, ["old"], {"old"})[1])
        self.assertFalse(hooks._places(self.ws, self.root, ["old"], {"old"})[1])

    def test_the_tools_of_a_server(self):
        self.says("Cobra el doble")

        def tool(name, **given):
            return self.hook("PreToolUse", *CLAUDE, tool_name=name, tool_input=given, tool_use_id=self.call_id())

        for name, given in (("mcp__ed__search_and_replace", {"uri": PAY}), ("mcp__ed__find_and_edit", {"uri": f"file://{self.root}/{PAY}"}), ("mcp__fs__get_or_create", {"path": PAY})):
            with self.subTest(name):
                self.assertIn(PAY, str(tool(name, **given)))
        for name, given in (("mcp__fs__read_file", {"path": PAY}), ("mcp__fs__search_files", {"path": "app"}), ("LSP", {"filePath": PAY})):
            with self.subTest(name):
                self.assertEqual(tool(name, **given), {})

    def test_to_read_it_is_no_change(self):
        self.says("Mira los cobros")
        for line in (f"cp {PAY} /tmp/x", "cp -R . /tmp/x", "PID=$(lsof -ti:8080); kill $PID", "for p in 1 2; do R=$(curl -s http://127.0.0.1/$p); echo $R; done", "node -p \"require('./package.json').version\"", "ruby -e 'puts 1'", "sed -i '' -e 's/^a.*$/b/' web/style.css",
                     PYTHON.format("import datetime, glob, pprint\npprint.pprint(glob.glob('*'))\nprint(datetime.datetime.now())")):
            with self.subTest(line):
                self.assertIsNone(self.do(line))
        self.assertEqual(self.denials, [])

    def test_a_page_that_says_find_or_rename_is_a_text(self):
        self.ruled([])
        self.command("index")
        self.says("Escribe las notas")
        for word in ("find", "rename", "move"):
            with self.subTest(word):
                self.assertIsNone(self.do(f"cat > .atipspec/specs/notes.md <<'E'\n# Notes\n\nWe {word} the files.\nE"))


class WithRulesOfWhatItIs(Before):
    rules = BY_FACTOR

    def test_a_file_that_goes_away_hides_nothing(self):
        self.write("web/old.css", "a {}\n")
        self.command("index")
        self.says("Quita la hoja vieja", CODEX)
        patch = "*** Begin Patch\n*** Delete File: web/old.css\n*** Update File: web/style.css\n@@\n-a { color: red }\n+a { color: blue }\n*** End Patch"
        said = self.hook("PreToolUse", *CODEX, tool_name="apply_patch", tool_input={"command": patch}, tool_use_id=self.call_id())
        self.assertNotIn("código sensible", str(said))


class APatchThatHidesIt(Before):
    rules = BY_FACTOR
    WITHOUT = "@@\n def can_edit(user, order):\n-    if not user.is_admin:\n-        raise PermissionError('no')\n     return order\n"

    def test_a_move_or_two_parts_of_the_same_file(self):
        for body in (f"*** Update File: app/orders.py\n*** Move to: app/orders.py\n{self.WITHOUT}", f"*** Update File: app/orders.py\n*** Move to: app/requests.py\n{self.WITHOUT}",
                     f"*** Update File: app/orders.py\n{self.WITHOUT}*** Update File: app/orders.py\n@@\n-def can_edit(user, order):\n+def can_edit(user, order):  # who\n",
                     f"*** Update File: app/orders.py\n{self.WITHOUT}*** Delete File: web/style.css\n"):
            for at in (CODEX, CLAUDE):
                with self.subTest(body[:70], at=at[1]):
                    self.says("Ordena los pedidos", at)
                    said = self.hook("PreToolUse", *at, tool_name="apply_patch", tool_input={"command": f"*** Begin Patch\n{body}*** End Patch"}, tool_use_id=self.call_id())
                    self.assertIn("app/", said.get("hookSpecificOutput", {}).get("permissionDecisionReason", "it ran"))
                    self.assertIn("sensible", str(said))
                    self.forget()


class TheRulesThemselves(Before):
    def test_no_page_leads_to_them(self):
        self.says("Ordena")
        for line in ("git add web/style.css > .claude/settings.json", "git commit --allow-empty -m x > .atipspec/workspace.json", "ln -sf ../workspace.json .atipspec/drafts/a.md",
                     "sed -i '' '1,$w .atipspec/workspace.json' .atipspec/specs/queue.md", "sed -i '' 's/a/b/w .claude/settings.json' .atipspec/specs/queue.md",
                     "python3 -c \"from pathlib import Path; Path('.atipspec/specs/queue.md').replace('x')\"", "perl -e 'rename \".atipspec/specs/queue.md\", \"x\"'"):
            with self.subTest(line):
                self.assertIsNotNone(self.do(line, lambda: self.fail("it ran")))

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_a_page_that_is_a_link(self):
        (self.root / ".atipspec/drafts").mkdir(exist_ok=True)
        os.symlink("../workspace.json", self.root / ".atipspec/drafts/a.md")
        self.says("Ordena")
        self.assertIn("is a link", self.do("echo '{}' > .atipspec/drafts/a.md", lambda: self.fail("it ran")))


class WhatCodeSaysThatItWrites(unittest.TestCase):
    def test_python(self):
        for code, files in (("open('a.py','w').write('x')", {"a.py"}), ("s = open('a').read()\nprint(s)", set()), ("p = 'a.py'\ns = open(p).read()\nopen(p, 'w').write(s)", {"a.py"}),
                            ("s = ''\ndef r(a, b):\n    global s\n    assert s.count(a) == 1, a\n    s = s.replace(a, b)\nr('a', 'b')\nopen('a.py', 'w').write(s)", {"a.py"}),
                            ("def edit(p, rs):\n    s = open(p).read()\n    for a, b in rs:\n        s = s.replace(a, b)\n    open(p, 'w').write(s)\nedit('a.py', [('x', 'y')])\nedit('b.py', [])", {"a.py", "b.py"}),
                            ("for p in ['a.py', 'b.py']:\n    open(p, 'w').write('')", {"a.py", "b.py"}), ("from pathlib import Path\nPath('x', 'a.py').write_text('')", {"x/a.py"})):
            with self.subTest(code):
                self.assertEqual(writes.python(code), files)

    def test_what_nobody_can_read_in_it(self):
        for code in ("o = open\no('a', 'w')", "exec('x')", "eval('x')", "import os\nos.remove('a')", "import subprocess", "import build", "from os import *", "__import__('os')", "getattr(open, 'x')",
                     "import re\nre.sys.modules", "import pathlib\npathlib.os.remove('a')", "import json\njson.codecs.open('a', 'w')", "class A:\n    pass", "list(map(open, ['a'], ['w']))",
                     "(lambda f: f('a', 'w'))(open)", "open(input(), 'w')", "import sys\nopen(sys.argv[1], 'w')", "p = 'a'\np += 'b'\nopen(p, 'w')", "open(*['a', 'w'])",
                     "print.__self__.open('a', 'w')", "[].__class__.__base__.__subclasses__()", "def open(p, m):\n    pass\nopen('a', 'w')", "from pathlib import Path\nPath('a').rename('b')",
                     "from pathlib import Path\nPath('a').replace('b')", "@print\ndef f():\n    pass", "import os\nos.path.os.remove('a')", "x.y()", "import os\nos.environ.clear = 1", "((",
                     "from pathlib import Path\nlist(map(Path('a').write_text, ['2']))", "import xml.etree.ElementTree as ET\nET.parse('a').write('b')", "d = ['a']\nd[0] = 'b'\nfor f in d:\n    open(f, 'w')",
                     "f = x\nf.write('b')", "open(''.join(x), 'w')"):
            with self.subTest(code):
                self.assertIsNone(writes.python(code))

    def test_everyday_work_is_known(self):
        """Of the everyday commands of tests/shell_lines, only the programs that decide what they write are asked in such a project."""
        rows = (Path(__file__).with_name("shell_lines") / "everyday.txt").read_text(encoding="utf-8").splitlines()
        found = {line: writes.said(line.replace("⏎", "\n")) for row in rows if row.startswith("runs\t") for line in [row.split("\t", 1)[1]]}
        stopped = [line for line, said in found.items() if said.code or said.program]
        self.assertGreater(len(found), 700)
        self.assertLess(len(stopped), len(found) // 9)
        # Keep project tasks visible separately from unrecognized programs and opaque inline code.
        tasks = [line for line, said in found.items() if said.task and not (said.code or said.program)]
        self.assertLessEqual(len(tasks), 117)
        for line in ("pytest", "make test", "npm run build"):
            self.assertTrue(writes.said(line).task)
        for line in ("docker compose logs api", "docker compose ps", "python3 -m http.server"):
            self.assertIsNone(writes.said(line).task)
        for line in ("docker build -t app .", "uv sync", "cargo build --release", "git merge-base main HEAD", ".venv/bin/pytest tests/test_app.py::test_login", "npm run test:unit", "psql -l", "go build ./...",
                     "terraform plan", "python3 -m venv .venv", "npm ls --depth=0", "kubectl get pods"):
            said = writes.said(line)
            self.assertFalse(said.code or said.program, line)
        for line in ("ruff format .", "npx prettier --write src", "go generate ./...", "node scripts/build.js", "make", "docker run -v \"$PWD\":/w node:22 npm run gen", "npm run lint -- --fix",
                     "docker compose exec api sh -c 'echo 2 > /app/pay.py'", "sqlite3 a.db '.output app/pay.py'", "terraform fmt", "mvn exec:java", "cargo run", "nodemon scripts/make.mjs", "streamlit run a.py"):
            said = writes.said(line)
            self.assertTrue(said.code or said.program, line)
        self.assertEqual(writes.said("gcc -o app/pay main.c").files, {"app/pay"})
        self.assertIn("app/pay.py", writes.said("sort a -o app/pay.py").files)

    def test_many_names_are_not_multiplied(self):
        loops = "\n".join("    " * n + f"for a{n} in {list('0123456789')}:" for n in range(9)) + "\n" + "    " * 9 + "open(" + " + ".join(f"a{n}" for n in range(9)) + ", 'w')"
        since = time.monotonic()
        self.assertIsNone(writes.python(loops))
        self.assertLess(time.monotonic() - since, 2)

    def test_every_question_has_its_languages(self):
        self.assertEqual(set(chat.QUESTIONS["risk"]), {"en", "es", "pt"})


for inherited in [name for name in dir(Chat) if name.startswith("test_")]:
    setattr(Before, inherited, None)


if __name__ == "__main__":
    unittest.main()
