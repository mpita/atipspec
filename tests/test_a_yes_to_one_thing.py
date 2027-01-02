"""What is decided is in force because a person read it and said yes to it: not because they said yes to something else, and not until a line, a
script, a branch or a name with a space says another thing. And what nobody proposed is not asked."""

from __future__ import annotations

import subprocess
import unittest

from atipspec.harness import chat, decisions, given, specs
from atipspec.harness.store import connect
from tests.test_chat_decisions import ASK, LOOK, PROPOSAL, SPANISH
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, LAST, NEW
from tests.test_what_is_decided import DECIDED, DRAFT_P, DRAFT_Q, GROSS, LEFT, MONGO, PRICES, QUEUE, SAID, VAT, YES, Decisions, in_both, shown

CHANGE = [*SAID, "Hasta ahora estaba decidido: Los precios se guardan con IVA", "Deja de decir: Por qué: es lo que se cobra."]
WITH_VAT = ["Decisión: Los precios se guardan con IVA", "Por qué: es lo que se cobra."]
OTHER = ("other", "claude")
ASKED = "Calcula los precios del pedido"
LONG = "Lo miramos dos semanas con el equipo y con quien cuida los servidores. " * 9 + "Lo elegimos en la reunion de marzo."
ORDERS = f"# Los pedidos viven en PostgreSQL\n\n## Contexto\n\n{LONG}\n\n## Consecuencias\n\n- Los informes van más rápidos\n"


class Said(Decisions):
    def accepted(self, text=GROSS, lines=WITH_VAT, commit=True):
        """They accept it in the chat, as any day."""
        self.proposes(text, lines=lines)
        self.answers("sí")
        self.assertEqual(self.there(PRICES), text)
        if commit:
            self.commits(PRICES)

    def commits(self, *paths):
        self.git("add", *(paths or ["-A"]))
        self.git("commit", "-qm", "x")

    def runs(self, code, line="python3 tools/job.py"):
        """The assistant runs something that does not say what it writes."""
        return self.do(line, code, at=self.at)

    def told(self, asked=ASKED, at=OTHER):
        return self.says(asked, at)

    def given_to_review(self):
        with connect(self.ws) as db:
            return given.decisions(db, self.ws, ["file:root:queue_app.py"], "precios")

    def teammate(self, text, path=PRICES):
        """Somebody else changes it and publishes it, and this clone gets it."""
        bare, mate = self.scratch / "bare.git", self.scratch / "mate"

        def run(*line, cwd=mate):
            subprocess.run(["git", "-c", "user.name=m", "-c", "user.email=m@example.com", *line], cwd=cwd, check=True, capture_output=True)
        run("clone", "-q", "--bare", str(self.root), str(bare), cwd=self.scratch)
        run("clone", "-q", str(bare), str(mate), cwd=self.scratch)
        (mate / path).write_text(text, encoding="utf-8", newline="\n")
        run("commit", "-qam", "theirs")
        run("push", "-q")
        self.git("remote", "add", "origin", str(bare))
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--ff-only", "origin/main")


for inherited in [name for name in dir(Decisions) if name.startswith("test_")]:
    setattr(Said, inherited, None)


class WhatTheyRead(Said):
    @in_both
    def test_a_yes_about_something_else_decides_nothing_that_waits(self, at):
        for before, lines, said in ((None, SAID, "La cola se guarda en Redis, que ya lo usamos.\n\n" + YES),
                                    (GROSS, CHANGE, shown(["Decisión: La cola se guarda en Redis", "Por qué: ya lo usamos."]))):
            self.begin(at)
            if before:
                self.decided_before(before)
            self.proposes(lines=lines)
            self.says("Espera, eso lo hablo con contabilidad. ¿Dónde guardamos la cola?")
            stopped = self.ends(said)
            for line in (lines[0], "Si preguntas por otra cosa, escríbela antes en .atipspec/drafts/decisions/NAME.md"):
                self.assertIn(line, stopped)
            self.assertIn("nothing was approved", self.says("sí"))
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P), self.decided()), (before, VAT, []))
            self.assertEqual(self.ends(shown(lines)), "")  # and with what it says in front of them, it is
            self.answers("sí")
            self.assertEqual(self.there(PRICES), VAT)

    @in_both
    def test_nor_when_another_work_was_done_in_between(self, at):
        self.proposes()
        self.says("Luego lo miro. Pon el pie en minúscula")
        self.assertIsNone(self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("El pie está en minúscula."), "")
        self.says("¿Dónde guardamos la cola?")
        self.assertIn(SAID[0], self.ends("La cola se guarda en Redis.\n\n" + YES))
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.decided()), (None, []))

    @in_both
    def test_what_an_agent_reports_in_between_shows_it_again(self, at):
        self.proposes()
        self.says("<task-notification>\n<task-id>a1</task-id>\n</task-notification>", origin="agent")
        stopped = self.ends("El agente ha terminado de mirar los archivos.")
        self.assertIn(SAID[0], stopped)
        self.assertEqual(self.ends(shown(SAID), again=True), "")
        self.answers("sí")
        self.assertEqual(self.there(PRICES), VAT)

    @in_both
    def test_the_page_as_it_is_counts_as_read(self, at):
        """The name of what it is, and of the part that it is in, are how each line is given. A person who reads the page reads them too."""
        text = "# Los pedidos viven en PostgreSQL\n\n## Contexto\n\nLos informes tardan.\n\n## Consecuencias\n\n- Van más rápidos\n- Un sistema más\n\n```sql\nCREATE TABLE orders;\n```\n"
        self.says(LEFT)
        self.writes(DRAFT_P, text)
        self.assertEqual(self.ends(f"Lo dejo escrito:\n\n{text}\n\n{YES}"), "")
        self.assertIn("They accepted it", self.says("sí"))
        self.assertEqual(self.there(PRICES), text)
        for page, said in ((VAT, "> **Los precios se guardan sin IVA**\n>\n> Por qué: cada país tiene el suyo."), (
                text, "**Los pedidos viven en PostgreSQL**\n\n**Contexto:** Los informes tardan.\n\n**Consecuencias:**\n- Van más rápidos\n- Un sistema más\n- CREATE TABLE orders;")):
            self.assertEqual(chat.lacks(said, decisions.told({}, decisions.read(page), "es", label=False)), [])

    def test_what_changes_what_a_line_says_has_to_be_there(self):
        must = ["Los precios, sin IVA", "Consecuencias: un sistema más", "Hasta ahora estaba decidido: Los precios, con IVA", "Deja de decir: Por qué: es lo que se cobra."]
        self.assertEqual(chat.lacks("# Los precios, sin IVA\n\n## Consecuencias\n- otra cosa\n- un sistema más\n\nHasta ahora estaba decidido: los precios, con IVA\n\n"
                                    "Deja de decir:\n- Por qué: es lo que se cobra.", must), [])
        self.assertEqual(chat.lacks("# Los precios, sin IVA\n\n## Ventajas\n- un sistema más\n\nLos precios, con IVA\n\nPor qué: es lo que se cobra.", must), must[1:])

    @in_both
    def test_with_a_feature_it_says_that_it_is_decided(self, at):
        """The question is the one of the specification: nothing else says that this is for the whole project."""
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.writes(DRAFT_P, VAT)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn(SAID[0], self.ends(PROPOSAL.replace(LOOK, f"- Los precios se guardan sin IVA\n- {SAID[1]}\n\n{LOOK}")))

    @in_both
    def test_each_page_says_to_the_assistant_what_it_adds(self, at):
        self.says("Apunta lo que hemos decidido")
        told = [self.writes(f".atipspec/drafts/decisions/d{n}.md", f"# Lo {n} vive en PostgreSQL\n\nPor qué: un solo sistema, también para lo {n}.\n") for n in range(6)]
        self.assertLess(max(map(len, told[1:])), len(told[0]))
        self.assertIn("Lo 5 vive en PostgreSQL", told[5])
        self.assertNotIn("Lo 4 vive en PostgreSQL", told[5])
        self.assertTrue(told[5].endswith(YES))
        lines = [line for n in range(6) for line in (f"Decisión: Lo {n} vive en PostgreSQL", f"Por qué: un solo sistema, también para lo {n}.")]
        self.assertIn("Lo 0 vive en PostgreSQL", self.ends(shown(lines[2:])))
        self.assertEqual(self.ends(shown(lines)), "")
        self.answers("sí")
        self.assertEqual(len([*(self.root / DECIDED).glob("*.md")]), 6)


class WhatIsLeftAfterTheYes(Said):
    @in_both
    def test_the_rest_of_what_they_asked_goes_on_in_the_same_work(self, at):
        self.decided_before(GROSS)
        asked = "Los precios, sin IVA a partir de ahora: cambia lo que estaba decidido, y luego pon «Sin IVA» en el título"
        self.says(asked)
        self.writes(DRAFT_P, VAT)
        self.assertEqual(self.ends(shown(CHANGE)), "")
        self.assertIn("If something is left of what they asked, go on now with it", self.says("sí"))
        self.assertIsNone(self.edit("web/index.html", "<h1>Sin IVA</h1>\n", *at))
        self.assertIn("aún no está comprobado", self.ends("El título dice «Sin IVA»."))
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        (task,) = self.tasks(at[0])
        self.assertEqual((task["status"], task["changed"]), ("completed", [f"file:root:{PRICES}", "file:root:web/index.html"]))
        self.assertIn("Los precios, sin IVA a partir de ahora", task["title"])

    @in_both
    def test_a_no_right_after_the_yes_takes_it_out(self, at):
        for before, lines in ((None, SAID), (GROSS, CHANGE)):
            self.begin(at)
            if before:
                self.decided_before(before)
            self.proposes(lines=lines)
            self.says("sí")
            self.assertEqual(self.there(PRICES), VAT)
            said = self.says("no, déjalo")
            self.assertIn(f"{PRICES} is as it was before their yes", said)
            self.assertEqual((self.there(PRICES), self.there(".atipspec/tmp/decision-prices.given-up.md"), self.status()), (before, VAT, ["cancelled"]))
            self.assertEqual(self.ends("Queda como estaba."), "")
            self.assertNotIn("Current decisions apply", self.told())  # that yes is none

    @in_both
    def test_it_is_over_also_when_they_write_before_the_response_ends_or_close_the_session(self, at):
        for how in ("writes", "closes"):
            self.begin(at)
            self.proposes()
            self.says("sí")
            self.says("¿Qué hora es?") if how == "writes" else self.hook("SessionEnd", *at, reason="other")
            self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed"]))

    @in_both
    def test_finish_ends_it_too(self, at):
        self.proposes()
        self.says("sí")
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.status(), ["completed"])


class HowTheWorkEnds(Said):
    """A person has to accept how it ends, and something is to be decided too: that is one question."""

    LINES = ["Los correos se guardan en minúscula", "Por qué: dos personas escribieron el mismo de dos maneras."]
    PATH = f"{DECIDED}/emails.md"

    def migration(self, at):
        self.says("Añade el correo a la tabla de usuarios, y desde ahora los correos se guardan en minúscula: apúntalo")
        self.assertIsNone(self.edit("db/migrations/003_email.sql", "ALTER TABLE users ADD COLUMN email text;\n", *at))
        self.writes(self.PATH, f"# {self.LINES[0]}\n\n{self.LINES[1]}\n")
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertNotEqual(code, 0)
        rows = text.split("\n")
        self.assertIn(f"  - Decisión: {self.LINES[0]}", rows)
        return [row.removeprefix("  - ") for row in rows[next(n for n, row in enumerate(rows) if "word for word" in row) + 1:] if row.startswith("  - ")]

    @in_both
    def test_one_yes_takes_both(self, at):
        lines = self.migration(at)
        self.assertEqual(self.ends(shown(lines, ASK["accept"], "La columna está.")), "")
        self.assertIn(f"What is decided is saved: {self.PATH}", self.says("sí"))
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertNotIn("Proposed", text)
        self.assertEqual((self.status(), len(self.decided())), (["completed"], 1))
        self.assertIn("Current decisions apply", self.told("Guarda los correos de los pedidos"))

    @in_both
    def test_only_what_they_read_is_decided(self, at):
        lines = self.migration(at)
        left = [line for line in lines if not any(its in line for its in self.LINES)]
        self.assertIn(self.LINES[0], self.ends(shown(left, ASK["accept"], "La columna está.")))
        self.assertEqual(self.ends(shown(lines, ASK["accept"], "La columna está.")), "")
        self.write(".atipspec/drafts/decisions/emails.md", f"# {self.LINES[0]}, o no\n")
        self.assertIn("nothing was approved", self.says("sí"))
        self.assertEqual((self.there(self.PATH), self.decided()), (None, []))


class WhatTheyAccepted(Said):
    @in_both
    def test_what_the_last_commit_says_does_not_take_its_place(self, at):
        """It is accepted and not committed: to write again the text of before is a change of what they accepted."""
        for line in (f"cat > {PRICES} <<'E'\n{GROSS}E", "python3 gen.py"):
            self.begin(at)
            self.decided_before(GROSS)
            self.accepted(VAT, CHANGE, commit=False)
            self.says("Repasa las decisiones")
            self.assertIsNone(self.do(line, lambda: self.write(PRICES, GROSS), at=at))
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (VAT, GROSS))
            self.assertIn("Nobody accepted it yet", self.after)
            self.assertIn("cada país tiene el suyo", self.told().partition("Proposed in")[0])

    def test_what_they_let_git_bring_back_is_asked_once(self):
        """The window of the client shows them that line, with the name of the page. One that does not name it says nothing of it."""
        for line, yes, now in ((f"git checkout -- {PRICES}", True, (GROSS, None)), ("git checkout -- .", True, (VAT, GROSS)), ("python3 tools/undo.py", False, (VAT, GROSS))):
            self.begin()
            self.commits()
            self.decided_before(GROSS)
            self.accepted(VAT, CHANGE, commit=False)
            self.says("Deja la que había, deshazlo")
            self.do(line, lambda: self.git("checkout", "--", PRICES), yes=yes)
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), now, line)
        self.begin()
        self.decided_before(GROSS)
        self.write(PRICES, VAT)  # by hand: nobody accepted that in the chat
        self.says("Deshaz lo que escribí en la decisión de los precios")
        self.do("python3 tools/undo.py", lambda: self.git("checkout", "--", PRICES))
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (GROSS, None))

    @in_both
    def test_what_counts_is_the_last_yes(self, at):
        """They accept one text, and then another one in its place. The first one comes back, and nobody said yes to that."""
        for how in ("a teammate", "git revert"):
            self.begin(at)
            self.accepted()
            self.accepted(VAT, CHANGE)
            self.assertIn("Current decisions apply", self.told())
            if how == "a teammate":
                self.teammate(GROSS)
            else:
                self.says("Deshaz el último commit")
                self.assertIsNone(self.do("git revert --no-edit HEAD", lambda: self.git("revert", "--no-edit", "HEAD"), at=at))
                self.assertNotIn("Nobody accepted it", self.after)
            self.assertEqual(self.there(PRICES), GROSS)
            told = self.told(at=("another", "claude"))
            self.assertNotIn("Current decisions apply", told)
            self.assertIn("They accepted this text of legacy:root:decisions:prices once, and then another one in its place", told)
            self.assertIn("they accepted it once, and then another text in its place", self.given_to_review())

    @in_both
    def test_the_same_yes_is_not_asked_again_after_a_stash(self, at):
        for before, lines in ((None, SAID), (GROSS, CHANGE)):
            self.begin(at)
            self.commits()
            if before:
                self.decided_before(before)
            self.accepted(VAT, lines, commit=False)
            for _ in range(2):
                self.says("Guárdalo con git stash y tráelo de vuelta")
                for line in (("git", "stash", "-u"), ("git", "stash", "pop")):
                    self.assertIsNone(self.do(" ".join(line), lambda line=line: self.git(*line[1:]), at=at))
                    self.assertNotIn("Nobody accepted it", self.after)
                    self.assertNotIn("—", self.after)
                self.agent("finish", session=at[0], name=at[1])
                self.assertEqual(self.ends("Hecho."), "")
            self.assertEqual((self.there(PRICES), len(self.decided())), (VAT, 1))
            self.assertIn("Current decisions apply", self.told())

    @in_both
    def test_what_a_program_puts_over_another_one_waits(self, at):
        self.decided_before(GROSS)
        self.decided_before(MONGO, QUEUE)
        self.says("Ejecuta el guion")
        self.assertIsNone(self.runs(lambda: (self.write(PRICES, MONGO), self.write(QUEUE, GROSS))))
        self.assertEqual([self.there(path) for path in (PRICES, QUEUE, DRAFT_P, DRAFT_Q)], [GROSS, MONGO, MONGO, GROSS])

    @in_both
    def test_what_a_program_deletes_or_writes_and_commits_waits_too(self, at):
        """A commit in the same line does not make it something that Git brought."""
        def deletes(tracked):
            (self.root / PRICES).unlink()
            if tracked:
                self.git("add", "-A")
            self.git("commit", "-q", "--allow-empty", "-m", "job")

        def writes():
            self.write(PRICES, VAT)
            self.commits()
        for act, draft in ((lambda: deletes(False), f"---\nstatus: retired\n---\n{GROSS}"), (lambda: deletes(True), f"---\nstatus: retired\n---\n{GROSS}"), (writes, VAT)):
            self.begin(at)
            self.decided_before(GROSS)
            self.says("Ejecuta el guion")
            self.assertIsNone(self.runs(act))
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (GROSS, draft))
            self.assertIn("Nobody accepted it yet", self.after)

    def test_what_another_commit_had_is_not_what_the_line_wrote(self):
        """Also when the line makes a commit of its own with it."""
        self.begin()
        self.commits()
        self.decided_before(GROSS)
        self.git("switch", "-qc", "other")
        self.write(PRICES, VAT)
        self.git("commit", "-qam", "vat")
        self.git("switch", "-q", "main")
        self.command("index")
        self.says("Trae aquí lo de la otra rama")
        self.assertIsNone(self.do("git cherry-pick -n other && git commit -m vat", lambda: (self.git("cherry-pick", "-n", "other"), self.git("commit", "-qm", "here"))))
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (VAT, None))

    def test_what_is_taken_out_of_the_next_commit_stays_in_it(self):
        self.begin()
        self.decided_before(GROSS)
        self.says("Borra lo de los precios")
        self.assertIsNone(self.do(f"git rm -q {PRICES}", lambda: self.git("rm", "-q", PRICES)))
        self.assertEqual(self.there(PRICES), GROSS)
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        self.assertEqual(self.git("show", f"HEAD:{PRICES}"), GROSS)


class WhatNobodyProposed(Said):
    """What Git already had is no proposal of anybody: it is told as what it is, and nothing is asked."""

    def branches(self):
        self.commits()
        self.decided_before()
        self.git("switch", "-qc", "other")
        self.write(PRICES, GROSS)
        self.git("commit", "-qam", "gross")
        self.git("switch", "-q", "main")
        self.command("index")

    def quietly(self, *lines):
        for line in lines:
            self.assertIsNone(self.do(f"git {line}", lambda line=line: self.git(*line.split()), at=self.at), line)
            self.assertNotIn("Nobody accepted it", self.after, line)
        self.assertIsNone(self.edit("web/index.html", "<h1>Cola</h1>\n", *self.at))
        code, text = self.agent("finish", session=self.at[0], name=self.at[1])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.ends("El título dice «Cola»."), "")
        self.assertEqual((self.there(DRAFT_P), self.decided()), (None, []))

    @in_both
    def test_what_a_branch_an_old_commit_or_a_revert_has(self, at):
        for lines, now in ((["switch -q other", "checkout -q HEAD~1", "switch -q main", "switch -q other"], GROSS), (["switch -q other", "revert --no-edit HEAD"], VAT)):
            self.begin(at)
            self.branches()
            self.says("Ve a la otra rama y pon «Cola» en el título")
            self.quietly(*lines)
            self.assertEqual(self.there(PRICES), now)
            self.assertIn("Written in this project as decided, and no yes of a person to it is on record", self.told())


class TheNamesOfFiles(Said):
    @in_both
    def test_a_name_with_any_sign_goes_to_its_draft(self, at):
        names = ("Precios de venta.md", "vat&prices.md", "precios, y más.md", "precios (2027) [nuevo].md", "precios-año.md")
        for n, name in enumerate(names):
            path, draft, before = f"{DECIDED}/{name}", f".atipspec/drafts/decisions/{name}", GROSS if n % 2 == 0 else None
            if before:
                self.decided_before(before, path)
            self.says(LEFT)
            self.assertIn("Nobody accepted it yet", self.writes(path, VAT), name)
            self.assertEqual((self.there(path), self.there(draft)), (before, VAT))
            self.assertEqual(self.ends(shown(CHANGE if before else SAID)), "")
            self.says("no, déjalo")
            self.assertEqual((self.there(path), self.there(draft)), (before, None))

    def test_a_patch_of_codex_names_them_too(self):
        self.begin(CODEX)
        path = f"{DECIDED}/Precios de venta.md"
        self.decided_before(GROSS, path)
        self.says(LEFT)
        patch = f"*** Begin Patch\n*** Update File: {path}\n@@\n-# Los precios se guardan con IVA\n+# Los precios se guardan sin IVA\n*** End Patch"
        self.assertIsNone(self.tool("apply_patch", {"command": patch}, *CODEX)[0])
        self.write(path, GROSS.replace("con IVA", "sin IVA"))
        self.hook("PostToolUse", *CODEX, tool_name="apply_patch", tool_input={"command": patch}, tool_use_id="call-9", tool_response="ok")
        self.assertEqual(self.there(path), GROSS)

    def test_what_is_new_goes_in_a_patch_with_the_rest(self):
        """It holds nothing back. What changes what was decided goes before the code."""
        self.begin(CODEX)
        for before, stops in ((None, False), (GROSS, True)):
            self.begin(CODEX)
            if before:
                self.decided_before(before)
            self.says("Los precios, sin IVA, y pon «Cola» en el título")
            patch = f"*** Begin Patch\n*** {'Update' if before else 'Add'} File: {PRICES}\n+x\n*** Update File: web/index.html\n@@\n-<p>\n+<h1>Cola</h1>\n*** End Patch"
            call = {"tool_name": "apply_patch", "tool_input": {"command": patch}, "tool_use_id": "call-7"}
            stopped = self.hook("PreToolUse", *CODEX, **call).get("hookSpecificOutput", {})
            self.assertEqual(stopped.get("permissionDecision") == "deny", stops)
            if stops:
                self.assertIn("en un parche aparte, antes que los demás archivos", stopped["permissionDecisionReason"])
                continue
            self.write(PRICES, VAT)
            self.write("web/index.html", "<h1>Cola</h1>\n")
            self.assertIn(DRAFT_P, str(self.hook("PostToolUse", *CODEX, **call, tool_response="ok")))
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P), self.there("web/index.html")), (None, VAT, "<h1>Cola</h1>\n"))


class WhileAChangeWaits(Said):
    @in_both
    def test_the_code_waits_also_after_they_write_something_else(self, at):
        for said in ("¿Cuánto tardas?", "Quita el IVA del cálculo de los pedidos"):
            self.begin(at)
            self.decided_before(GROSS)
            self.proposes(lines=CHANGE)
            self.says(said)
            stopped = self.edit("prices.py", "VAT = 0\n", *at)
            self.assertIsNotNone(stopped, said)
            if ASK["beside"] not in stopped:  # the assistant says first of which work it is, as with a specification
                self.assertIn("is not finished, and they have just asked for something", stopped)
                stopped = self.edit("prices.py", "VAT = 0\n", *at)
            self.assertIn(ASK["beside"], stopped)
            self.assertIsNone(self.there("prices.py"))

    @in_both
    def test_what_they_say_that_is_apart_goes_on_and_is_asked_once(self, at):
        self.decided_before(GROSS)
        self.proposes(lines=CHANGE)
        self.says("¿Y el pie?")
        self.assertIn("is not finished", self.edit("web/foot.html", "<p>b\n", *at))
        self.assertIn(ASK["beside"], self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.ends(f"Queda por decidir lo del IVA, y esto toca el pie.\n\n{PRICES}\n\n{ASK['beside']}"), "")
        self.says("aparte")
        self.assertIsNone(self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("El pie está en minúscula."), "")
        self.says("Y ahora en mayúscula")
        self.assertIsNone(self.edit("web/foot.html", "<p>B\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("El pie está en mayúscula."), "")
        self.says("¿Y lo del IVA?")
        self.assertEqual(self.ends(shown(CHANGE)), "")
        self.answers("sí")
        self.assertEqual(self.there(PRICES), VAT)

    @in_both
    def test_what_was_put_off_is_named_when_they_come_back_to_it(self, at):
        self.decided_before(GROSS)
        self.proposes(lines=CHANGE)
        self.says("Ahora no. Cambia el pie")
        self.assertIn("is not finished, and they have just asked for something", self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.agent("checkpoint", "--pending", "lo del IVA", session=at[0], name=at[1])[0], 0)
        self.assertIsNone(self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("El pie está en minúscula."), "")
        self.says("¿Y lo del IVA?")
        stopped = self.ends(shown(CHANGE))
        self.assertIn(DRAFT_P, stopped)
        self.assertRegex(stopped, r"atipspec resume \w{12}")

    @in_both
    def test_the_draft_keeps_its_work_when_a_teammate_changes_the_page(self, at):
        theirs = GROSS.replace("con IVA", "con IGIC")
        self.decided_before(GROSS)
        self.proposes(lines=CHANGE)
        self.teammate(theirs)
        self.assertIn("nothing was approved", self.says("sí"))
        lines = [*SAID, "Hasta ahora estaba decidido: Los precios se guardan con IGIC", CHANGE[3]]
        self.assertEqual(self.ends(shown(lines)), "")
        self.answers("sí")
        self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed"]))

    def test_a_draft_that_no_work_answers_for_is_named(self):
        self.begin()
        self.write(DRAFT_P, VAT)
        self.command("index")
        self.says("¿Y lo del IVA?")
        stopped = self.ends(shown(SAID))
        self.assertIn(f"lo propuesto espera en {DRAFT_P}", stopped)
        self.assertIn("escríbelo otra vez con tu editor", stopped)

    @in_both
    def test_both_sides_of_a_conflict_are_not_what_is_decided(self, at):
        self.decided_before("# Los precios se guardan en euros\n")
        self.accepted(VAT, [*SAID, "Hasta ahora estaba decidido: Los precios se guardan en euros"])
        self.git("switch", "-qc", "theirs", "HEAD~1")
        self.write(PRICES, GROSS)
        self.git("commit", "-qam", "theirs")
        self.git("switch", "-q", "-")
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "theirs"], cwd=self.root, capture_output=True)
        self.assertIn("<<<<<<<", self.there(PRICES))
        for told in (self.told(), self.given_to_review()):
            self.assertIn("cada país tiene el suyo", told)
            self.assertNotIn("es lo que se cobra", told)
            self.assertNotIn("=======", told)
            self.assertIn("onflict", told)


class WhatIsTakenOut(Said):
    @in_both
    def test_to_delete_the_file_is_to_propose_it(self, at):
        """The line runs, nobody is asked in a window, and what was decided is in force until they say that it is not."""
        lines = [f"rm {PRICES}", f"git rm -q {PRICES}"] + ["a patch"] * (at is CODEX)
        for line in lines:
            self.begin(at)
            self.decided_before()
            self.says("Borra lo del IVA, que ya no vale")
            if line == "a patch":
                call = {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n*** Delete File: {PRICES}\n*** End Patch"}, "tool_use_id": "call-5"}
                self.assertEqual(self.hook("PreToolUse", *at, **call).get("hookSpecificOutput", {}).get("permissionDecision"), None)
                (self.root / PRICES).unlink()
                self.after = str(self.hook("PostToolUse", *at, **call, tool_response="ok"))
            else:
                self.assertIsNone(self.do(line, lambda line=line: self.git("rm", "-q", PRICES) if line.startswith("git") else (self.root / PRICES).unlink(), at=at))
            self.assertIn("Deja de estar decidido: Los precios se guardan sin IVA", self.after)
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (VAT, f"---\nstatus: retired\n---\n{VAT}"))
            self.assertEqual(self.ends(shown(["Deja de estar decidido: Los precios se guardan sin IVA", "Deja de decir: Por qué: cada país tiene el suyo."])), "")
            self.answers("sí")
            self.assertEqual((self.there(PRICES), self.status()), (f"---\nstatus: retired\n---\n{VAT}", ["completed"]))
            self.assertEqual(len(self.decided()), 1)
            self.no_window()


class WhatAPageLacks(Said):
    @in_both
    def test_a_long_paragraph_is_read_by_its_sentences(self, at):
        path = f"{DECIDED}/orders.md"
        self.decided_before(ORDERS, path)
        self.says("Hay una errata en la decisión de los pedidos, «reunion». Y pon «Cola» en el título")
        told = self.writes(path, ORDERS.replace("reunion", "reunión"))
        lines = ["Los pedidos viven en PostgreSQL", "Contexto: Lo elegimos en la reunión de marzo.", "Deja de decir: Contexto: Lo elegimos en la reunion de marzo."]
        for line in lines:
            self.assertIn(line, told)
        self.assertNotIn("dos semanas", told)
        self.assertEqual(self.ends(shown(lines)), "")
        self.says("sí")
        self.assertIsNone(self.edit("web/index.html", "<h1>Cola</h1>\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertIn("reunión", self.there(path))

    @in_both
    def test_one_that_is_not_ready_does_not_stop_the_feature_that_comes_with_it(self, at):
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.assertIn("aún no se puede", self.writes(DRAFT_P, "Los precios, sin IVA.\n").replace("It cannot be shown yet", "aún no se puede"))
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn("It cannot be asked with the rest yet", self.after)
        self.assertEqual(self.ends(PROPOSAL), "")
        self.says("sí")
        self.assertEqual((self.page(), self.there(PRICES), self.there(DRAFT_P)), (BEFORE + NEW, None, "Los precios, sin IVA.\n"))
        self.assertIsNone(self.edit("queue_app.py", LAST, *at))

    @in_both
    def test_one_that_says_in_its_text_that_it_is_proposed(self, at):
        adr = "# Usamos PostgreSQL\n\n## Estado\n\nPropuesto\n\n## Contexto\n\nLos informes tardan.\n"
        self.says("Escribe el ADR: usamos PostgreSQL")
        self.assertIn("its state out of the text (`Estado: Propuesto`)", self.writes(DRAFT_P, adr))
        self.assertIn("quitar del texto su estado (`Estado: Propuesto`)", self.ends(shown(["Usamos PostgreSQL", "Estado: Propuesto", "Contexto: Los informes tardan."])))
        self.writes(DRAFT_P, adr.replace("## Estado\n\nPropuesto\n\n", ""))
        self.assertEqual(self.ends(shown(["Usamos PostgreSQL", "Contexto: Los informes tardan."]), again=True), "")
        self.answers("sí")
        self.assertNotIn("Propuesto", self.there(PRICES))

    @in_both
    def test_a_file_that_begins_with_a_mark_of_its_encoding(self, at):
        self.decided_before("\ufeff" + VAT.replace("cada país", "cada pais"))
        self.says("Corrige la errata de los precios")
        self.writes(PRICES, "\ufeff" + VAT)
        self.assertEqual(self.ends(shown(["Los precios se guardan sin IVA", SAID[1], "Deja de decir: Por qué: cada pais tiene el suyo."])), "")
        self.answers("sí")
        self.assertEqual(self.there(PRICES), "\ufeff" + VAT)
        self.begin(at)
        self.decided_before(f"\ufeff---\nstatus: retired\n---\n{VAT}")
        self.assertNotIn("cada país", self.told())

    def test_what_is_too_long_says_what_is_enough(self):
        self.begin()
        self.says("Apunta lo de los pedidos")
        told = self.writes(DRAFT_P, "# Los pedidos viven en PostgreSQL\n\n" + "".join(f"## Parte {n}\n\n{LONG}\n\n" for n in range(12)))
        self.assertIn("Leave in it what is decided and why, and the rest in a document that it names", told)
        self.assertIn("deja lo que se decide y por qué, y el resto en un documento que cite", self.ends(shown(["Los pedidos viven en PostgreSQL"])))


class HowAPageIsRead(unittest.TestCase):
    def test_each_line_says_what_it_is_under(self):
        kept = "# Qué se guarda de cada cliente\n\nSe guarda:\n\n- el nombre\n- el correo\n\nNo se guarda nunca:\n\n- la tarjeta\n"
        for text, line in ((kept.replace("- el correo\n", "- el correo\n- el DNI\n"), "Se guarda: el DNI"), (kept + "- el DNI\n", "No se guarda nunca: el DNI")):
            self.assertEqual(decisions.told(decisions.read(kept), decisions.read(text), "es")[1:], [line])
        said = decisions.read("# A\n\n- No usar:\n  - Redis\n- Mongo\n\n  Solo en pruebas.\n- Kafka\n\nNunca:\n\nla tarjeta\n\nFin.\n\n**Así:**\n```\nif a:\n    b\n```\n")["said"]
        self.assertEqual(said, ["No usar: Redis", "Mongo", "Mongo: Solo en pruebas.", "Kafka", "Nunca: la tarjeta", "Fin.", "Así: if a:", "Así:     b"])

    def test_what_is_chosen_is_part_of_what_it_says(self):
        one = "# Dónde se guardan los datos\n\n- [x] MongoDB\n- [ ] PostgreSQL\n"
        other = one.replace("[x]", "[_]").replace("[ ]", "[X]").replace("[_]", "[ ]")
        self.assertEqual(decisions.told({}, decisions.read(one), "es"), ["Decisión: Dónde se guardan los datos", "[x] MongoDB", "[ ] PostgreSQL"])
        self.assertEqual(decisions.told(decisions.read(one), decisions.read(other), "es")[1:], ["[ ] MongoDB", "[x] PostgreSQL", "Deja de decir: [x] MongoDB", "Deja de decir: [ ] PostgreSQL"])
        mark = lambda text: specs.mark_of(text, PRICES)  # noqa: E731
        for text, same in (("- Admins:\n  - borrar\n- Invitados:\n  - leer\n", "- Admins:\n- borrar\n- Invitados:\n- leer\n"), ("```\nif a:\n    b\nc\n```\n", "```\nif a:\n    b\n    c\n```\n"), (one, other)):
            self.assertNotEqual(mark(text), mark(same), text)

    def test_what_has_no_title_is_not_told_as_none(self):
        was = decisions.read("Los precios, con IVA.\n")
        self.assertEqual(decisions.told(was, decisions.read(VAT), "es"), [*SAID, "Deja de decir: Los precios, con IVA."])
        self.assertEqual(decisions.told(was, {}, "es"), ["Deja de estar decidido: Los precios, con IVA."])
        self.assertEqual(decisions.told({}, {}, "es"), [])

    def test_no_line_is_too_long_to_read(self):
        for text in (LONG, "sin un punto " * 200, "x" * 3000):
            said = decisions.read(f"# A\n\n{text}\n")["said"]
            self.assertLessEqual(max(map(len, said)), decisions.LONG)
            self.assertEqual("".join("".join(said).split()), "".join(text.split()))


if __name__ == "__main__":
    unittest.main()
