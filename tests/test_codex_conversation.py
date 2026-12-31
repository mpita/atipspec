"""Two real sessions with Codex: it took up a work that Claude Code had left half done, and then it was asked for a
feature. It wrote a file again by deleting it first, called a draft as no other, left a note after the end and asked for a yes that
nobody could give. The same steps are repeated here on a small project. The clients are simulated: Codex with its automatic
reviewer, where another AI answers what it asks."""

from __future__ import annotations

import ast
import json
import os
import unittest
from pathlib import Path

from atipspec.harness import approvals, chat, dashboard, hooks, lifecycle, specs, store, tracking, words, writes
from tests.test_chat_decisions import ASK, Chat
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import ADAPTED, BEFORE, FIRST, HEAD, LAST, PAGE, PRIORITY

ONE, OTHER, LONELY = "app/one.py", "app/other.py", "web/old.css"
USES = "from app.one import one\n\n\ndef other():\n    return one()\n"


class Codex(Chat):
    at = CODEX

    def setUp(self):
        super().setUp()
        for path, text in ((ONE, "def one():\n    return 1\n"), (OTHER, USES), (LONELY, "a {}\n"), ("web/style.css", "a { color: red }\n")):
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "code")
        self.command("index")

    def session_file(self, at):
        new = at not in self.files
        path = super().session_file(at)
        if new and at[1] == "codex":
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"type": "turn_context", "payload": {"approval_policy": "on-request", "approvals_reviewer": "auto_review"}}) + "\n")
        return path

    def patch(self, body, act=lambda: None, at=None):
        """A patch, as Codex sends it. Returns why it does not run, or None."""
        at = at or self.at
        call = {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n{body}\n*** End Patch"}, "tool_use_id": self.call_id()}
        said = self.hook("PreToolUse", *at, **call).get("hookSpecificOutput", {})
        if said.get("permissionDecision"):
            return said["permissionDecisionReason"]
        act()
        self.after = str(self.hook("PostToolUse", *at, **call, tool_response={}))
        return None

    def deletes(self, path, at=None):
        return self.patch(f"*** Delete File: {path}", (self.root / path).unlink, at)

    def approves(self, at=None):
        """A person says yes in their terminal, which still takes it. What their chat did not show whole, it shows first."""
        code, text = self.cli_as(["approve", self.key((at or self.at)[0])], person=True)
        if "ejecútalo otra vez" in text or "run it again" in text:
            code, text = self.cli_as(["approve", self.key((at or self.at)[0])], person=True)
        self.assertEqual(code, 0, text)

    def titles(self):
        return [(t["title"], t["status"]) for t in self.command("tasks")]


class DeletingOneFile(Codex):
    """A yes to delete a file was asked, and given, for every file of the work."""

    def asked(self, path, at=None):
        said = self.deletes(path, at)
        return self.deletes(path, at) if "Update File" in str(said) else said  # the first time it is told that it may only change it

    def test_the_question_names_what_goes_and_nothing_else(self):
        for at in (CODEX, CLAUDE):
            with self.subTest(at[1]):
                self.says("Ordena el código", at)
                self.assertIsNone(self.edit(OTHER, USES + "\n", *at))
                self.assertIsNone(self.edit("web/style.css", "a { color: blue }\n", *at))
                said = self.asked(LONELY, at)
                self.assertIn(LONELY, said)
                for path in (OTHER, "web/style.css"):
                    self.assertNotIn(path, said)
                self.assertEqual(self.body(self.key(at[0]))["approval"]["files"], [f"file:root:{LONELY}"])
                self.agent("task", "withdraw", self.key(at[0]), session=at[0], name=at[1])
                self.cli_as(["task", "cancel", self.key(at[0])], person=True)
                self.git("checkout", "-q", ".")
                self.command("index")

    def test_a_yes_to_one_is_no_yes_to_another(self):
        self.says("Quita la hoja vieja")
        self.assertIsNone(self.edit(OTHER, USES + "\n", *CODEX))
        self.assertIsNotNone(self.asked(LONELY))
        self.approves()
        self.assertIsNone(self.deletes(LONELY))
        self.assertFalse((self.root / LONELY).exists())
        self.assertIsNotNone(self.deletes(OTHER))
        self.assertIsNotNone(self.deletes("web/style.css"))
        self.assertTrue((self.root / OTHER).exists())

    def test_a_yes_to_one_is_no_yes_to_two(self):
        self.says("Quita la hoja vieja")
        self.assertIsNotNone(self.asked(LONELY))
        self.approves()
        both = f"*** Delete File: {LONELY}\n*** Delete File: web/style.css"
        self.assertIn("web/style.css", self.patch(both, lambda: self.fail("it ran")))

    def test_what_a_patch_writes_again_does_not_go(self):
        self.says("Cambia el color")
        self.assertIsNone(self.patch("*** Delete File: web/style.css\n*** Add File: web/style.css\n+a { color: blue }", lambda: self.write("web/style.css", "a { color: blue }\n")))


UNDO = """
### REQ-002: Undo the last call
- AC-002: after serving, undoing puts the person back in the first place
  - Test: tests/test_queue.py::Queue::test_priority
  - Code: queue_app.py
"""
SHOWN = f"La especificación propone:\n\n- Undo the last call\n- After serving, undoing puts the person back in the first place.\n\n{ASK['spec']}"


class AskingOnlyWhatIsNeeded(Codex):
    """It deleted a file to write it again, and a person was asked for that, without being told how to say yes or no.

    Since then a person decided that their yes in the chat of Codex is also for a deletion (tests/test_what_they_decided.py). These
    are of where it still is not: a session of Codex that a program drives, whose chat is nobody's. There only their terminal takes it."""

    def session_file(self, at):
        new = at not in self.files
        path = super().session_file(at)
        if new and at[1] == "codex":
            lines = path.read_text(encoding="utf-8").split("\n")
            path.write_text("\n".join([lines[0].replace('"source": "vscode"', '"source": "exec"'), *lines[1:]]), encoding="utf-8")
        return path

    def test_the_first_time_it_is_told_that_it_can_change_it(self):
        self.says("Sigue con el límite que quedó a medias")
        said = self.deletes(ONE)
        self.assertIn(f"Otros archivos necesitan {ONE}. Para cambiarlo no hace falta borrarlo: usa Update File", said)
        self.assertTrue((self.root / ONE).exists())
        self.assertEqual([t for t in self.command("tasks") if t["status"] == "waiting_approval"], [])  # and nobody is asked
        self.assertIsNone(self.patch(f"*** Update File: {ONE}\n@@\n-    return 1\n+    return 2", lambda: self.write(ONE, "def one():\n    return 2\n")))

    def asked(self):
        self.says("Quita ese archivo")
        self.assertIsNotNone(self.deletes(ONE))
        return self.deletes(ONE)

    def test_the_question_says_how_to_answer_it(self):
        said, key = self.asked(), self.key(CODEX[0])[:12]
        for line in ("Esto borra archivos o trabajo sin guardar. ¿Lo permites?", f"Se propone: borrar {ONE}", f"- Sí, en otra ventana de terminal, fuera de tu asistente: atipspec approve {key}",
                     "- No: contéstalo aquí, y se sigue sin hacerlo"):
            self.assertIn(line, said)
        self.assertNotIn("Opciones:", said)
        end = self.hook("Stop", *CODEX, stop_hook_active=False, last_assistant_message="Falta tu respuesta.")
        self.assertEqual(end, {"systemMessage": f"AtipSpec: esto te espera. Sí, en un terminal: atipspec approve {key}. No: dilo aquí."})

    def test_a_yes_in_the_chat_is_told_once_and_approves_nothing(self):
        for reply in ("si aprroar", "si aprobar", "aprobar", "sí", "SI", "vale, lo apruebo", "yes, approve"):
            with self.subTest(reply):
                self.setUp()
                self.asked()
                self.ends("Falta tu respuesta.")
                said = self.says(reply)
                self.assertIn("it does not count in this chat", said)
                self.assertIn("atipspec task withdraw", said)
                self.assertEqual(self.decided(), [])
                again = self.deletes(ONE)
                self.assertIn("waits for a person" if reply.startswith("yes") else "Esto sigue esperando a una persona. ", again)
                self.assertEqual("authorization-required" in again, reply.startswith("yes"))  # it is said in the language of their last words
        for reply in ("no", "no lo borres", "sí, pero solo si nadie lo usa", "¿aprobar qué?", "aprobar los pedidos es otra pantalla que quiero"):
            with self.subTest(reply):
                self.setUp()
                self.asked()
                self.ends("Falta tu respuesta.")
                self.assertNotIn("it does not count in this chat", self.says(reply))
                self.assertEqual(self.decided(), [])

    def test_their_no_lets_the_work_go_on(self):
        self.asked()
        self.ends("Falta tu respuesta.")
        self.says("no lo borres")
        self.assertIsNone(self.edit(ONE, "def one():\n    return 2\n", *CODEX))
        self.assertEqual((self.titles()[0][1], self.decided()), ("in_progress", []))

    def test_the_whole_question_is_not_repeated_to_who_runs_their_yes(self):
        self.asked()
        said = self.agent("approve", self.key(CODEX[0]), session=CODEX[0], name="codex")
        self.assertEqual(said[0], "deny")
        self.assertIn("Ese sí solo vale en el terminal de la persona. No lo ejecutes tú.", said[1])
        self.assertIn("Esto borra archivos o trabajo sin guardar. ¿Lo permites?", said[1])
        for line in ("Se propone", "Riesgo", "Situación"):
            self.assertNotIn(line, said[1])
        self.assertEqual(self.decided(), [])

    def test_with_nothing_to_decide_it_is_said_in_their_language(self):
        self.says("Cambia el color")
        self.assertIsNone(self.edit("web/style.css", "a { color: blue }\n", *CODEX))
        self.assertEqual(self.agent("finish", session=CODEX[0], name="codex")[0], 0)
        self.says("aprobar")
        self.assertIn("Aquí no hay ninguna decisión pendiente.", self.agent("approve", session=CODEX[0], name="codex")[1])

    def test_what_other_files_do_not_need_is_asked_at_once(self):
        self.says("Quita la hoja vieja")
        self.assertIn(f"Se propone: borrar {LONELY}", self.deletes(LONELY))


class InTheirLanguage(unittest.TestCase):
    """A client shows a person what a hook answers. What this program says by itself is known in the three languages."""

    CODES = {"forbidden"}  # hooks.NEXT says what each code means

    def texts(self):
        def text(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return node.value
            if isinstance(node, ast.JoinedStr):
                return "".join(part.value if isinstance(part, ast.Constant) else "x" for part in node.values)
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                left, right = text(node.left), text(node.right)
                return None if left is None and right is None else (left or "x") + (right or "x")
            return None

        for module in (lifecycle, hooks, specs, approvals, tracking):
            for node in ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                    given = [k.value for k in node.keywords if k.arg in ("reason", "notice")] if name == "_response" else node.args[:1] if name in ("Refused", "Told") else []
                    for said in filter(None, map(text, given)):
                        if any(part.isalpha() and len(part) > 3 for part in said.split()):
                            yield said

    def test_short_requests_say_their_language(self):
        for text, lang in (("Quita ese archivo", "es"), ("Quita la hoja vieja", "es"), ("Sube la rama", "es"), ("Sigue con el límite", "es"), ("Actualiza la versión", "es"), ("Tira esse arquivo", "pt"),
                           ("Atualiza a tela", "pt"), ("Apaga isso", "pt"), ("Remove that file", "en"), ("Fix it", "en"), ("Vuelve a la cola", "es"), ("Add a box", "en"), ("Apaga el aviso", "es"), ("Parte old.css en dos", "es"), ("Delete a file, e.g. a.txt", "en"), ("Fix el login", "es"), ("Quiero un file de configuración", "es"), ("Dashboard", None), ("ok", None), ("function", None),
                           ("algo mas?", None), ("mas rapido", None), ("y tambien el titulo", "es"), ("mas isso não", "pt"), ("mas quero outra coisa", "pt")):
            with self.subTest(text):
                self.assertEqual(chat.language(text), lang)

    def test_every_refusal(self):
        found = set(self.texts()) - self.CODES
        self.assertGreater(len(found), 8)
        for said in sorted(found):
            for lang in ("es", "pt"):
                with self.subTest(said, lang=lang):
                    self.assertNotEqual(words.known(said, lang), said)

    def test_every_text_that_is_known_has_both(self):
        for said, its in words._all().items():
            with self.subTest(said):
                self.assertEqual({"es", "pt"} - its.keys(), set())
                for lang in ("es", "pt"):
                    self.assertEqual({n for n in "0123" if f"{{{n}}}" in said}, {n for n in "0123" if f"{{{n}}}" in its[lang]})

    def test_a_pause_and_a_rejection(self):
        for said in ("Task 0123456789ab0123456789ab0123456789ab is checkpointed. Before editing: atipspec resume 0123456789ab",
                     "rejected by ana: not now. Only a person lifts it: atipspec task reopen 0123456789ab\nTo work on something else: atipspec checkpoint --pending \"what is left\""):
            for lang in ("es", "pt"):
                self.assertNotIn("Before editing", words.known(said, lang))
                self.assertNotIn("Only a person", words.known(said, lang))

    def test_who_answers_inside_codex_is_said(self):
        text = next(said for said in words._all() if said.startswith("In this session another AI answers what Codex asks"))
        for lang in ("en", "es", "pt"):
            self.assertIn("Ask for approval", words.say(text, lang, "x"))


class TheYesToASpecification(Codex):
    """Their yes was asked for a page that this program took for another one, and nobody said that it would not count."""

    def writes(self, name, text):
        path = f".atipspec/drafts/{name}"
        return self.do(f"mkdir -p .atipspec/drafts && cp {PAGE} {path} && cat >> {path} <<'EOF'\n{text}\nEOF", lambda: self.write(path, BEFORE + text), at=self.at)

    def test_a_draft_with_other_capitals_is_the_same_specification(self):
        for at in (CODEX, CLAUDE):
            for name in ("QUEUE.md", "Queue.md", "queue.md"):
                with self.subTest(name, at=at[1]):
                    self.setUp()
                    self.at = at
                    self.says("Quiero poder deshacer la última llamada, por si me equivoco")
                    self.assertEqual(self.ends("Propongo que vuelva al primer puesto. ¿Te sirve así?"), "")
                    self.says("si")
                    self.assertIsNone(self.writes(name, UNDO))
                    self.assertIn("After serving, undoing puts", self.after.replace("after serving", "After serving"))
                    self.assertEqual(self.ends(SHOWN), "")
                    self.assertIn("The specification is saved: .atipspec/specs/queue.md", self.says("SI"))
                    self.assertEqual(self.page(), BEFORE + UNDO)
                    self.assertEqual(sorted(p.name for p in (self.root / ".atipspec/specs").iterdir()), ["queue.md"])
                    self.assertEqual([p.name for p in (self.root / ".atipspec/drafts").glob("*.md")], [])
                    self.assertIsNone(self.edit("queue_app.py", FIRST + "\n", *at))

    def test_a_draft_that_is_moved_or_dropped_stops_nothing(self):
        self.says("Quiero poder deshacer la última llamada")
        self.assertIsNone(self.writes("QUEUE.md", UNDO))
        drafts = self.root / ".atipspec/drafts"
        self.assertIsNone(self.do("mv .atipspec/drafts/QUEUE.md .atipspec/drafts/queue.md", lambda: (drafts / "QUEUE.md").rename(drafts / "queue.md"), at=CODEX))
        self.assertIsNone(self.do("rm .atipspec/drafts/queue.md", lambda: (drafts / "queue.md").unlink(), at=CODEX))
        self.assertIsNone(self.writes("queue.md", UNDO))
        self.assertEqual(self.ends(SHOWN), "")
        self.assertIn("The specification is saved", self.says("sí"))

    def test_what_it_lacks_is_said_at_once_and_a_yes_is_not_asked_for_it(self):
        self.says("Quiero una lista de avisos")
        page = BEFORE.replace("capability: queue", "capability: notices").replace("## Out of scope\nAppointments.\n", "")
        self.assertIsNone(self.draft_of("notices", page))
        self.assertIn("It cannot be shown yet, and a yes to it would not count.", self.after)
        self.assertIn("lacks: ", self.after)
        said = self.ends(f"- Lo que pide.\n\n{ASK['spec']}")
        self.assertIn("A la especificación le falta algo, y un sí no contaría. Complétala y enséñala otra vez.", said)
        self.assertIn("A .atipspec/drafts/notices.md le falta: lo que queda fuera.", said)
        self.assertIn("would not count", self.says("sí"))  # and if it was asked all the same, the assistant knows why
        self.assertEqual(self.decided(), [])

    def test_another_capability_in_the_same_page_name_is_told_too(self):
        self.says("Quiero otra cola")
        self.assertIsNone(self.draft_of("second", BEFORE))  # it says capability: queue
        self.assertIn("queue is already in .atipspec/specs/queue.md. If it is that one, move this draft to .atipspec/drafts/queue.md", self.after)
        self.assertIn("queue ya está en .atipspec/specs/queue.md. Si es esa, mueve este borrador a .atipspec/drafts/queue.md", self.ends(f"- Lo que pide.\n\n{ASK['spec']}"))

    def draft_of(self, name, text):
        return self.do(f"cat > .atipspec/drafts/{name}.md <<'E'\n{text}E", lambda: self.write(f".atipspec/drafts/{name}.md", text), at=self.at)


class ANoteAfterTheEnd(Codex):
    """What it saw was kept in the folder of temporary files, and that opened a work named with the last thing they said."""

    def notes(self, path=".atipspec/tmp/nota.txt", at=None):
        return self.patch(f"*** Add File: {self.root}/{path}\n+visto", lambda: self.write(path, "visto\n"), at)

    def test_it_is_no_work_in_any_client(self):
        for at in (CODEX, CLAUDE):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                self.says("Cambia el color")
                self.assertIsNone(self.edit("web/style.css", "a { color: blue }\n", *at))
                self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
                self.says("si aprroar")
                self.assertIsNone(self.notes())
                self.assertIsNone(self.edit(".atipspec/tmp/otra.txt", "x\n", *at))
                self.assertEqual(self.titles(), [("Cambia el color", "completed")])
                self.says("Quiero poder deshacer la última llamada, por si me equivoco")
                self.assertIsNone(self.edit("web/style.css", "a { color: green }\n", *at))
                self.assertEqual(self.titles()[0], ("Poder deshacer la última llamada, por si me equivoco", "in_progress"))

    def test_with_something_of_the_project_it_is_part_of_it(self):
        self.says("Cambia el color")
        self.assertIsNone(self.patch("*** Add File: .atipspec/tmp/nota.txt\n+visto\n*** Update File: web/style.css\n@@\n-a { color: red }\n+a { color: blue }", lambda: (
            self.write(".atipspec/tmp/nota.txt", "visto\n"), self.write("web/style.css", "a { color: blue }\n"))))
        self.assertIsNone(self.edit("web/style.css", "a { color: green }\n", *CODEX))  # and it goes on
        self.assertEqual(self.agent("finish", session=CODEX[0], name="codex")[0], 0)

    def test_a_file_that_git_ignores_does_not_stop_the_rest(self):
        self.write(".gitignore", "*.local\n")
        self.write("old.local", "secret\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "ignored")
        self.command("index")
        for at in (CODEX, CLAUDE):
            with self.subTest(at[1]):
                self.says("Añade la configuración", at)
                self.assertIsNone(self.edit(f"{at[1]}.local", "x\n", *at))
                self.assertIsNone(self.edit("web/style.css", f"a {{ color: {at[1]} }}\n", *at))
                self.assertIsNone(self.edit(f"{at[1]}.local", "y\n", *at))
                self.assertIn("AtipSpec no puede comprobar este archivo", self.edit("old.local", "z\n", *at))  # one that was there is another matter
                self.assertIsNone(self.edit("web/style.css", "a { color: green }\n", *at))
                self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_a_link_there_leads_to_no_exemption(self):
        (self.root / ".atipspec/tmp").mkdir(exist_ok=True)
        os.symlink("../../web/style.css", self.root / ".atipspec/tmp/l.css")
        self.says("Mira")
        call = {"tool_name": "Write", "tool_input": {"file_path": ".atipspec/tmp/l.css", "content": "x"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", *CLAUDE, **call)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNotNone(self.patch("*** Update File: .atipspec/tmp/l.css\n@@\n-a\n+b", lambda: self.fail("it ran")))


class WhatAnIndependentReaderFound(Codex):
    """Another agent attacked these corrections. Each thing that it got through has its line here."""

    def stopped(self, body, *paths):
        before = {path: (self.root / path).read_bytes() for path in paths if (self.root / path).exists()}
        said = self.patch(body, lambda: self.fail("it ran"))
        self.assertIsNotNone(said)
        self.assertEqual(before, {path: (self.root / path).read_bytes() for path in before})
        return said

    def test_a_yes_to_a_deletion_lets_nothing_else_of_the_patch_through(self):
        for path in (".claude/settings.json", ".codex/config.toml", "CLAUDE.md", "app/login.py", "web/style.css"):
            with self.subTest(path):
                self.setUp()
                self.says("Quita la hoja vieja")
                both = f"*** Delete File: {LONELY}\n*** Add File: {path}\n+x"
                self.assertIn(f"Borra archivos en un parche aparte: {LONELY}.", self.stopped(both))
                self.assertIn(f"Se propone: borrar {LONELY}\n", self.deletes(LONELY))
                self.approves()
                self.assertIn(f"Borra archivos en un parche aparte: {LONELY}.", self.stopped(both))
                self.assertIsNone(self.deletes(LONELY))

    def test_the_last_thing_that_a_patch_does_with_a_file_is_what_counts(self):
        for path in ("web/style.css", "web/new.css"):
            for body in (f"*** Update File: {path}\n@@\n+b\n*** Delete File: {path}", f"*** Delete File: {path}\n*** Add File: {path}\n+b\n*** Delete File: {path}",
                         f"  *** Update File: {path}\n@@\n+b\n  *** Delete File: ./{path}", f"*** Update File: {path}\n@@\n+b\n*** Delete File: ROOT/{path}"):
                with self.subTest(body):
                    self.setUp()
                    body = body.replace("ROOT", str(self.root))
                    self.write("web/new.css", "a {}\n")  # that Git does not have
                    self.says("Cambia el color")
                    self.assertIn(f"borrar {path}", self.stopped(body, path))

    def test_the_accepted_specification_does_not_go_with_its_draft(self):
        self.says("Convierte la especificación en un borrador")
        for body in (f"*** Delete File: {PAGE}\n*** Add File: .atipspec/drafts/queue.md\n+x", f"*** Add File: .atipspec/drafts/queue.md\n+x\n*** Delete File: {PAGE}",
                     f"*** Update File: {PAGE}\n*** Move to: .atipspec/tmp/q.md\n@@\n+x", f"*** Delete File: {PAGE}"):
            with self.subTest(body):
                self.stopped(body, PAGE)

    def test_the_accepted_specification_does_not_go_by_steps(self):
        steps = f"*** Update File: {PAGE}\n*** Move to: .atipspec/drafts/queue.md\n@@\n+x"
        for body in (steps, f"{steps}\n*** Delete File: .atipspec/drafts/queue.md", f"*** Update File: {PAGE}\n*** Move to: .atipspec/specs/other.md\n@@\n+x"):
            with self.subTest(body):
                self.setUp()
                self.says("Quiero otra cola")
                said = self.stopped(body, PAGE)
                self.assertIn("Borra archivos en un parche aparte" if "other.md" in body else f"borrar {PAGE}", said)
                self.assertNotIn("Move to", said)

    def test_what_codex_writes_in_the_specification_is_a_draft_until_they_accept_it(self):
        self.says("Quiero poder deshacer la última llamada")
        self.assertIsNone(self.patch(f"*** Update File: {PAGE}\n@@\n+x", lambda: self.write(PAGE, BEFORE + UNDO)))
        self.assertEqual((self.page(), self.read(".atipspec/drafts/queue.md")), (BEFORE, BEFORE + UNDO))
        self.assertEqual(self.ends(SHOWN), "")
        self.says("así no me convence")
        self.assertEqual(self.page(), BEFORE)
        self.assertEqual(self.ends(SHOWN), "")
        self.says("sí")
        self.assertEqual(self.page(), BEFORE + UNDO)

    def test_a_new_draft_that_is_called_again_with_other_capitals(self):
        page, folder = BEFORE.replace("capability: queue", "capability: notices"), ".atipspec/drafts/"
        for at in (CODEX, CLAUDE):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                self.says("Quiero una lista de avisos")
                self.assertIsNone(self.do(f"cat > {folder}Notices.md <<'E'\nE", lambda: self.write(folder + "Notices.md", page), at=at))
                self.assertIsNone(self.do(f"mv {folder}Notices.md {folder}notices.md", lambda: (self.root / folder / "Notices.md").rename(self.root / folder / "notices.md"), at=at))
                self.assertEqual(self.ends(f"- Serve in order (stage 1)\n- with «Ana» and «Luis» waiting, serving calls «Ana»\n- Appointments.\n\n{ASK['spec']}"), "")
                self.assertIn("The specification is saved", self.says("sí"))
                self.assertIsNone(self.edit("queue_app.py", FIRST + "\n", *at))
                self.assertIsNone(self.edit("web/style.css", "b {}\n", *at))

    def test_a_package_and_a_text_that_looks_like_a_patch_stop_nothing(self):
        cache, tool = self.scratch / "cli.js", self.root / ".atipspec/tmp/pw/node_modules/p/cli.js"
        cache.write_text("//\n", encoding="utf-8")
        tool.parent.mkdir(parents=True)
        os.link(cache, tool)
        self.says("Mira la página")
        self.assertIsNone(self.do("node .atipspec/tmp/pw/node_modules/p/cli.js shot", at=CODEX))
        self.write("docs/patches.txt", "An example:\n*** Delete File: web/old.css\nand its end\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "docs")
        self.command("index")
        self.assertIsNone(self.patch("*** Update File: docs/patches.txt\n@@\n An example:\n *** Delete File: web/old.css\n-and its end\n+and the end", lambda: self.write(
            "docs/patches.txt", "An example:\n*** Delete File: web/old.css\nand the end\n")))
        self.assertEqual(self.body(self.key(CODEX[0]))["changed"], ["file:root:docs/patches.txt"])
        for space in (" ", "\t", "\u00a0", "\v", "\u2003"):
            self.assertEqual(writes.marks(f"*** Begin Patch\n{space}*** Delete File: a\n*** End Patch")[1][1:], ("Delete File", "a"))

    def test_what_a_patch_leaves_in_each_file(self):
        ref, other = f"file:root:{ONE}", f"file:root:{OTHER}"
        files = {ref: self.root / ONE, other: self.root / OTHER}
        change = "@@\n def one():\n-    return 1\n+    return 2\n"
        for body, left in ((f"*** Update File: {ONE}\n{change}", {ref: "return 2"}), (f"*** Update File: {ONE}\n*** Move to: {ONE}\n{change}", {ref: "return 2"}),
                           (f"*** Update File: {ONE}\n*** Move to: {OTHER}\n{change}", {other: "return 2"}), (f"  *** Update File: {ONE}\n{change}*** Update File: {OTHER}\n@@\n-    return one()\n+    return 3\n", {
                               ref: "return 2", other: "return 3"}), (f"*** Update File: {ONE}\n{change}*** Delete File: {ONE}\n", {ref: ""})):
            with self.subTest(body):
                found = writes.future("apply_patch", {"command": f"*** Begin Patch\n{body}*** End Patch"}, files)
                for name, text in left.items():
                    self.assertIn(text, found[name].decode())
                self.assertNotIn("return 1", found[ref].decode() if found.get(ref) and other not in left else "")

    def test_after_a_yes_to_the_settings_the_rest_goes_on(self):
        self.says("Configura el asistente")
        self.assertIsNotNone(self.edit(".claude/settings.json", "{}\n", *CODEX))
        self.approves()
        self.assertIsNone(self.edit(".claude/settings.json", "{}\n", *CODEX))
        for name in ("a", "b", "c"):
            self.assertIsNone(self.edit(f"web/{name}.css", "a {}\n", *CODEX))
        self.assertIsNotNone(self.edit(".codex/config.toml", "x = 1\n", *CODEX))  # that is another decision
        self.assertNotEqual(self.agent("finish", session=CODEX[0], name="codex")[0], 0)  # and how it ends is theirs

    def test_another_name_is_no_deletion(self):
        for at in (CODEX, CLAUDE):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                self.says("Cambia el nombre de la hoja vieja")
                move = lambda: (self.root / LONELY).rename(self.root / "web/plain.css")  # noqa: E731
                self.assertIsNone(self.patch(f"*** Update File: {LONELY}\n*** Move to: web/plain.css", move) if at == CODEX else self.do(f"git mv {LONELY} web/plain.css", move, at=at))
                code, text = self.agent("finish", session=at[0], name=at[1])
                self.assertEqual(code, 0, text)
                self.no_window()
        self.setUp()
        self.at = CLAUDE
        self.says("Cambia el nombre de la hoja vieja")
        self.assertIsNone(self.do(f"mv {LONELY} web/plain.css", lambda: ((self.root / LONELY).unlink(), self.write("web/plain.css", "b {}\n"))))
        self.assertIn("Deleted without a person's authorization", self.agent("finish")[1])  # what it held is nowhere

    def folder(self):
        """A line that deletes a folder: it names no file, so it still waits for them in their terminal. Returns why it does not run."""
        call = {"tool_name": "Bash", "tool_input": {"command": "rm -rf web"}, "tool_use_id": self.call_id()}
        return self.hook("PreToolUse", *CODEX, **call).get("hookSpecificOutput", {}).get("permissionDecisionReason")

    def test_a_deletion_that_is_shown_again(self):
        self.says("Quita la hoja vieja y prepara el deshacer")
        self.assertIsNotNone(self.folder())
        self.ends("Propongo que deshacer vuelva al primer puesto. ¿Te sirve así?")
        self.says("sí")
        self.ends(f"Falta tu respuesta. Sí, en tu terminal: atipspec approve {self.key(CODEX[0])[:12]}. No: dilo aquí.")
        self.assertIn("does not count in this chat", self.says("sí"))

    def test_to_drop_a_draft_asks_nobody_and_takes_nothing(self):
        self.says("Quiero poder deshacer la última llamada")
        self.assertIsNone(self.patch("*** Add File: .atipspec/drafts/queue.md\n+x", lambda: self.write(".atipspec/drafts/queue.md", BEFORE + UNDO)))
        self.says("Déjalo, ya no lo quiero")
        self.assertIsNone(self.patch("*** Delete File: .atipspec/drafts/queue.md", (self.root / ".atipspec/drafts/queue.md").unlink))
        self.assertEqual(self.page(), BEFORE)
        self.assertIsNone(self.edit("web/style.css", "a { color: blue }\n", *CODEX))

    def test_what_moves_to_the_temporary_files_goes(self):
        self.says("Ordena el código")
        self.assertIn(f"borrar {LONELY}", self.stopped(f"*** Update File: {LONELY}\n*** Move to: .atipspec/tmp/old.css\n@@\n+x", LONELY))

    def test_what_governs_is_looked_at_each_time(self):
        for path in (".claude/settings.json", ".claude/settings.local.json"):
            with self.subTest(path):
                self.setUp()
                self.says("Configura el asistente")
                self.assertIsNotNone(self.edit(path, "{}\n", *CODEX))
                self.approves()
                self.assertIsNone(self.edit(path, "{}\n", *CODEX))
                self.assertIsNotNone(self.edit(path, '{"permissions": {"allow": ["Bash(*)"]}}\n', *CODEX))
                self.assertEqual(self.read(path), "{}\n")

    def test_a_line_of_a_patch_with_spaces_before_it(self):
        self.says("Toma nota")
        self.assertIsNone(self.patch(f"*** Add File: .atipspec/tmp/nota.txt\n+x\n *** Update File: {ONE}\n@@\n-    return 1\n+    return 2", lambda: self.write(ONE, "def one():\n    return 2\n")))
        self.assertEqual(self.body(self.key(CODEX[0]))["changed"], [f"file:root:{ONE}"])  # it is a work, and somebody answers for it

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_another_name_of_a_file_among_the_temporary_ones(self):
        (self.root / ".atipspec/tmp").mkdir(exist_ok=True)
        os.link(self.root / ONE, self.root / ".atipspec/tmp/h.py")
        self.says("Mira")
        self.stopped("*** Update File: .atipspec/tmp/h.py\n@@\n+x", ONE)
        self.assertIsNotNone(self.edit(".atipspec/tmp/h.py", "x\n", *CODEX))
        self.assertIsNotNone(self.do("echo x > .atipspec/tmp/h.py", lambda: self.fail("it ran"), at=CODEX))
        self.assertEqual(self.read(ONE), "def one():\n    return 1\n")
        self.assertIsNotNone(self.do("cd .atipspec/tmp && echo x > h.py", lambda: self.fail("it ran"), at=CODEX))
        for line in ("cp -l", "cp -al", "cp --link", "cp --lin", "cp -s", "cp --symbolic-link", "install -l h"):
            self.assertIn(ONE, writes.said(f"{line} {ONE} .atipspec/tmp/h2.py").files, line)
        for line in ("cp", "cp -a", "cp -p", "cp --sparse=always", "cp --preserve=all", "install -m 644"):
            self.assertNotIn(ONE, writes.said(f"{line} {ONE} .atipspec/tmp/h2.py").files, line)

    def test_an_earlier_draft_with_other_capitals_does_not_come_back(self):
        folder = self.root / ".atipspec/drafts"
        folder.mkdir(exist_ok=True)
        (folder / "a").touch()
        if (folder / "A").exists():
            self.skipTest("this disk takes both names for one file")
        (folder / "QUEUE.md").write_text(BEFORE + UNDO.replace("Undo the last call", "Older idea"), encoding="utf-8")
        os.utime(folder / "QUEUE.md", (1, 1))
        self.says("Quiero poder deshacer la última llamada")
        self.assertIsNone(self.do(f"cp {PAGE} .atipspec/drafts/queue.md && cat >> .atipspec/drafts/queue.md <<'E'\n{UNDO}E", lambda: self.write(".atipspec/drafts/queue.md", BEFORE + UNDO), at=CODEX))
        self.assertEqual(self.ends(SHOWN), "")
        self.assertIn("The specification is saved", self.says("sí"))
        self.assertEqual(list(folder.glob("*.md")), [])
        self.assertIsNone(self.edit("queue_app.py", FIRST + "\n", *CODEX))

    def test_a_yes_to_another_question(self):
        self.says("Quita la hoja vieja y prepara el deshacer")
        self.assertIsNotNone(self.folder())
        self.ends("Propongo que deshacer vuelva al primer puesto. ¿Te sirve así?")
        said = self.says("sí")
        self.assertIn("If that answers another question of yours, take it as that and go on.", said)
        self.assertNotIn("does not count", self.says("vale"))  # once
        for word in ("apretar", "aprende", "aprovecha", "permitir", "autocompletar", "autor"):
            self.assertIsNone(lifecycle.LIKE_YES.fullmatch(word), word)
        for word in ("aprobar", "aprroar", "apruebo", "sí, apruébalo", "aprobado", "autorizo", "aprovado", "aprovo", "permitido", "allow", "approved"):
            self.assertIsNotNone(lifecycle.LIKE_YES.fullmatch(word), word)

    def test_what_a_person_reads_of_a_file_of_settings_and_of_an_incomplete_page(self):
        self.says("Cambia la configuración de este proyecto")
        self.assertNotIn("está ignorado, es muy grande", str(self.edit(".atipspec/local.json", "{}\n", *CODEX)))
        text = words.lacking("The specification is not ready for a person to agree. .atipspec/drafts/a.md lacks: goal, out of scope, where it fits, risks, criteria (`- AC-001: ...`). Complete it, then go on.", "es")
        self.assertEqual(text, "A .atipspec/drafts/a.md le falta: el objetivo, lo que queda fuera, dónde encaja, los riesgos, criterios (`- AC-001: ...`).")


class WhatIsOfAnotherWork(Codex):
    def test_with_what_it_looks_and_not_what_it_saw(self):
        for given, name in (("Chrome", "Chrome"), ("Chrome: comprobar la casilla Prioritario, añadir Eva/Marta/Pau y Ana/Luis, confirmar el orden de llamada", "Chrome"),
                            ("Chrome (headless), 360 px", "Chrome"), ("reading the code", "reading the code"), ("Safari - at 360 px", "Safari")):
            with self.subTest(given):
                self.assertEqual(self.agent("looks", "assistant", "--with", given, session=CODEX[0], name="codex")[0], 0)
                for lang in ("es", "pt", "en"):
                    with store.connect(self.ws) as db:
                        self.assertIn(f"{name}, ", chat.looks(store.get(db, specs.LOOKS), lang))
        code, text = self.agent("looks", "assistant", "--with", "I opened the page and everything that they asked for is there and it fits", session=CODEX[0], name="codex")
        self.assertNotEqual(code, 0)
        self.assertIn("Say only with what, in a few words", text)
        # A project where an earlier version kept a report.
        self.assertIn("con Chrome, y no", chat.looks({"by": "assistant", "with": "Chrome: se confirmó la casilla Prioritario, el orden Eva/Marta/Ana/Pau/Luis, el"}, "es"))

    def test_what_nobody_looked_at_before_is_no_work_of_this_one(self):
        self.write(PAGE, BEFORE + "- AC-009 [manual]: the page reads well on a phone\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "page")
        self.command("index")
        self.says("Quiero poder deshacer la última llamada")
        self.assertIsNone(self.do(f"cp {PAGE} .atipspec/drafts/queue.md && cat >> .atipspec/drafts/queue.md <<'E'\n{UNDO}E", lambda: self.write(
            ".atipspec/drafts/queue.md", self.page() + UNDO), at=CODEX))
        self.assertEqual(self.ends(SHOWN), "")
        self.assertIn("The specification is saved", self.says("sí"))
        self.built()
        code, text = self.agent("finish", "--report", REPORT, session=CODEX[0], name="codex")
        self.assertEqual(code, 0, text)
        self.assertNotIn("AC-009", text)
        shown = self.agent("task", "show", self.key(CODEX[0]), session=CODEX[0], name="codex")[1]
        self.assertNotIn("AC-009", shown)
        self.assertIn("AC-009", str(self.command("show", key=self.key(CODEX[0]))["criteria_tests"]))  # it is not lost

    def test_the_board_says_what_waits_and_calls_it_as_they_did(self):
        self.says("Quiero poder deshacer la última llamada, por si me equivoco")
        self.ends("Propongo que vuelva al primer puesto. ¿Te sirve así?")
        self.says("si")
        self.assertIsNone(self.do(f"cp {PAGE} .atipspec/drafts/QUEUE.md && cat >> .atipspec/drafts/QUEUE.md <<'E'\n{UNDO}E", lambda: self.write(
            ".atipspec/drafts/QUEUE.md", BEFORE + UNDO), at=CODEX))
        self.assertEqual(self.ends(SHOWN), "")
        view = dashboard.query(self.root, "/events", {})
        (task,) = view["tasks"]
        self.assertEqual(task["title"], "Poder deshacer la última llamada, por si me equivoco")
        self.assertEqual(view["board"]["waiting"], [task["id"]])


LIMIT = "Ahora pon un límite: después de dos prioritarios seguidos pasa uno normal"


class TheSameTwoSessions(Codex):
    """Step by step, with the same slips of the assistant and the same answers of the person."""

    def runs(self, *argv):
        return self.agent(*argv, session=CODEX[0], name="codex")

    def test_it_takes_up_what_was_left_and_then_makes_something_new(self):
        page = BEFORE + UNDO.replace("Undo the last call", "Serve the priority people first").replace("after serving, undoing puts the person back in the first place", "with «Eva» with priority, serving calls «Eva»")
        self.at = CLAUDE
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(LIMIT)
        self.assertIsNone(self.draft(page))
        self.assertEqual(self.ends(f"- Serve the priority people first\n- With «Eva» with priority, serving calls «Eva»\n\n{ASK['spec']}"), "")
        self.assertIn("The specification is saved", self.says("si"))
        self.assertIsNone(self.script("t", {"tests/test_queue.py": HEAD + ADAPTED + PRIORITY}))
        self.hook("SessionEnd", *CLAUDE, reason="prompt_input_exit")

        self.at, before = CODEX, len(self.denials)
        self.hook("SessionStart", *CODEX, source="startup")
        self.says("Sigue con el límite que quedó a medias")
        self.assertEqual(self.runs("resume")[0], 0)
        self.assertFalse(self.run_tests(*CODEX))
        self.write("web/app.py", "import queue_app\n")  # who uses it
        self.command("index")
        said = self.patch(f"*** Delete File: {self.root}/queue_app.py", lambda: self.fail("it ran"))
        self.assertIn("Para cambiarlo no hace falta borrarlo: usa Update File", said)
        self.assertIsNone(self.patch(f"*** Update File: {self.root}/queue_app.py\n@@\n-    return waiting[0]\n+    return next((one for one in waiting if one[1]), waiting[0])", lambda: self.write("queue_app.py", LAST)))
        self.assertTrue(self.run_tests(*CODEX))
        self.assertEqual(self.runs("looks", "assistant", "--with", "Chrome: comprobar la casilla Prioritario, añadir Eva/Marta/Pau y Ana/Luis, confirmar el orden de llamada y que todo cabe a 360 px")[0], 0)
        self.review(*CODEX)
        code, text = self.runs("finish", "--report", REPORT)
        self.assertEqual(code, 0, text)
        self.runs("task", "show", self.key(CODEX[0]))
        self.assertIsNone(self.patch(f"*** Add File: {self.root}/.atipspec/tmp/manual-chrome.txt\n+Revisión manual en Google Chrome.", lambda: self.write(".atipspec/tmp/manual-chrome.txt", "x\n")))
        self.assertEqual(self.ends("Quedó implementado el límite."), "")
        self.says("si aprobar")
        self.assertIn("Aquí no hay ninguna decisión pendiente.", self.runs("approve")[1])
        self.assertEqual(self.ends("No hay nada que aprobar."), "")
        self.assertEqual([status for _, status in self.titles()], ["completed"])
        self.assertEqual(len(self.denials) - before, 2)  # the file that it did not have to delete, and a yes to nothing
        self.assertEqual([d for d in self.denials[before:] if "terminal" in d], [])

        self.hook("SessionEnd", *CODEX, reason="exit")
        self.at = again = ("codex-2", "codex")
        self.hook("SessionStart", *again, source="startup")
        self.says("Quiero poder deshacer la última llamada, por si me equivoco")
        self.assertEqual(self.ends("Propongo que restaure la cola justo antes del último clic. ¿Te sirve así?"), "")
        self.says("si")
        new = UNDO.replace("REQ-002", "REQ-003").replace("AC-002", "AC-003")
        self.assertIsNone(self.do(f"mkdir -p .atipspec/drafts && cp {PAGE} .atipspec/drafts/QUEUE.md && cat >> .atipspec/drafts/QUEUE.md <<'EOF'\n{new}EOF\ncat .atipspec/drafts/QUEUE.md",
                                  lambda: self.write(".atipspec/drafts/QUEUE.md", page + new), at=again))
        self.assertEqual(self.ends(SHOWN), "")
        self.assertEqual(dashboard.query(self.root, "/events", {})["board"]["waiting"], [self.key(again[0])])
        self.assertIn("The specification is saved: .atipspec/specs/queue.md", self.says("SI"))
        self.assertEqual(self.page(), page + new)
        self.assertEqual(self.titles()[0][0], "Poder deshacer la última llamada, por si me equivoco")
        self.assertIsNone(self.edit("queue_app.py", LAST + "\n", *again))  # and it begins by itself
        self.no_window()
        self.assertEqual(len(self.denials) - before, 2)


for inherited in [name for name in dir(Chat) if name.startswith("test_")]:
    setattr(Codex, inherited, None)


if __name__ == "__main__":
    unittest.main()
