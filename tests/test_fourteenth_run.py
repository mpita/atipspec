"""The fourteenth real run, with Codex and Claude Code. Codex was told in Spanish to "show it whole" with one line that
was missing: it pasted a file, and then showed each line alone, never the two. A person asked which file would go before they answered,
and with that nobody could say yes to it any more: the work ended with the file there. And to check the syntax of every file that
`find` lists opened a window. Beside each one, what has to be asked as before."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from atipspec.harness import chat, effects, writes
from tests import test_tenth_run as tenth
from tests import test_thirteenth_run as thirteenth
from tests.test_authorized_before import Before
from tests.test_chat_decisions import ASK
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_tenth_run import Tenth
from tests.test_what_they_decided import CLIENTS, SENSITIVE

MORE, ONE, LONELY = thirteenth.MORE, thirteenth.ONE, thirteenth.LONELY
TOGETHER = {"es": "Enseña estas líneas juntas, en una sola respuesta y palabra por palabra:", "pt": "Mostre estas linhas juntas, em uma só resposta e palavra por palavra:",
            "en": "Show these lines together, in one response and word for word:"}
# Each notice is in the language of what they wrote last.
NOTHING = ("ahora no hay ninguna decisión pendiente", "agora não há nenhuma decisão pendente", "nothing waits for their decision now")
TRY = ("inténtalo otra vez igual, sin nada más en esa orden", "tente de novo do mesmo jeito, sem mais nada junto", "try it again as it was, with nothing else in that call")


def rows(text):
    return [row.strip().removeprefix("- ") for row in text.split("\n") if row.strip().startswith("- ")]


class Fourteenth(Tenth):
    def assertSays(self, texts, said):
        self.assertTrue(said and any(text in said for text in texts), said)


class WhatIsShown(Fourteenth):
    patch, begins = thirteenth.AFileThatTheyLetGo.patch, thirteenth.AFileThatTheyLetGo.begins

    def at_its_end(self, at):
        """A test file went, and they accept the work or not. Returns what the end of the work says."""
        self.setUp()
        self.begins({MORE: ONE}, at)
        self.assertIsNone(self.line(f"rm {MORE}", at))
        self.run_tests(*at)
        code, text = self.finished(at)
        self.assertNotEqual(code, 0, text)
        return text

    def test_what_is_left_is_said_with_all_the_rest(self):
        """As it was: the first time with nothing, then with a line in other words, and then with one of the two."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.at_its_end(at)
                ends = f"\n\n{ASK['accept']}"
                said = self.ends(f"Borré el archivo y las pruebas pasan.{ends}", at)
                must = rows(said)
                self.assertGreater(len(must), 1)
                self.assertIn(TOGETHER["es"], said)
                self.assertEqual(rows(self.ends(f"{must[0]}\n\nPendiente: se ha borrado un archivo de pruebas.{ends}", at, again=True)), must)
                self.assertEqual(self.ends("\n".join(must) + ends, at, again=True), "")
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertEqual(self.finished(at)[0], 0)

    def test_one_line_of_them_is_never_enough(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.at_its_end(at)
                must = rows(self.ends(f"Hecho.\n\n{ASK['accept']}", at))
                for one in must:
                    self.says("Enséñamelo entero", at)
                    self.assertEqual(rows(self.ends(f"- {one}\n\n{ASK['accept']}", at)), must)
                    self.assertNotIn("They accepted it", self.says("sí", at))

    def test_the_end_of_the_work_gives_the_lines(self):
        """What it asks for the first time, and not only after a response that lacks it."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                text = self.at_its_end(at)
                self.assertIn("To ask it   show them word for word, as a list, with what you did:", text)
                must = rows(text.split("To ask it")[1].split("Detail")[0])
                self.assertEqual(self.ends("Hecho.\n\n" + "\n".join(f"- {one}" for one in must) + f"\n\n{ASK['accept']}", at), "")
                self.assertIn("They accepted it", self.says("sí", at))

    def test_what_failed_is_still_said(self):
        """As the review of this change found it: those lines took the room of the failures."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                text = self.at_its_end(at)
                self.assertIn(f"  - Possible weakening: file:root:{MORE}: test file deleted", text)
                self.assertIn(f"Deleted     {MORE}", text)
                self.assertNotIn("more failures", text)

    def test_a_name_that_a_page_would_hide_is_given_as_it_has_to_be_shown(self):
        path = "web/button.test.js"
        kept = "test('adds', () => {\n  expect(1 + 1).toBe(2)\n})\n"
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begins({path: kept + "test('renders the <Button /> in a row', () => {\n  expect(2 + 1).toBe(3)\n})\n"}, at)
                self.assertIsNone(self.edits(path, kept, at))
                self.run_tests(*at)
                text = self.finished(at)[1]
                must = rows(text.split("To ask it")[1].split("Detail")[0])
                self.assertIn("`<Button />`", " ".join(must))
                self.assertEqual(self.ends("\n".join(must) + f"\n\n{ASK['accept']}", at), "")

    def test_a_file_has_the_name_that_they_know(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.at_its_end(at)
                said = self.ends(f"Hecho.\n\n{ASK['accept']}", at)
                self.assertIn(f"Posible debilitamiento: {MORE}: se ha borrado el archivo de pruebas", said)
                self.assertNotIn("file:root:", said)

    def test_in_each_language(self):
        for lang, wish in (("es", "Quita las pruebas que sobran, por favor"), ("pt", "Você pode tirar os testes que não são mais precisos?"), ("en", "Remove the tests that we do not need")):
            for at in CLIENTS:
                with self.subTest(lang, at=at[1]):
                    self.at_its_end(at)
                    self.says(wish, at)
                    self.assertIn(TOGETHER[lang], self.ends(f"...\n\n{chat.asks('accept', lang)}", at))


class AQuestionOfTheirs(Fourteenth):
    """They write something before they answer. It is no yes, and it is no no."""

    at = CODEX
    patch, begins = thirteenth.AFileThatTheyLetGo.patch, thirteenth.AFileThatTheyLetGo.begins
    away, let, closes, starts = (getattr(thirteenth.AFileThatTheyLetGo, name) for name in ("away", "let", "closes", "starts"))
    WHICH = "¿Qué archivo es el que vas a borrar?"

    def stopped(self, *paths, notes=True):
        self.starts(*paths, notes=notes)
        said = ""
        for _ in range(2):  # the first time it may be told that it can only change it
            said = str(self.patch("\n".join(f"*** Delete File: {path}" for path in paths), lambda: self.fail("it ran")))
            if ASK["action"] in said:
                break
        self.assertIn("Si solo preguntan por ella, contesta y repite", said)
        self.assertIn("Con un no, sigue sin ello.", said)
        self.assertEqual(said.strip().splitlines()[-2:], [self.again(*paths), ASK["action"]])
        self.assertEqual(self.ends(self.shows(*paths), CODEX), "")

    def test_change_method_after_a_terminal_question(self):
        self.begun(CODEX, rules=[tenth.RULE], name="Reparte las pruebas en dos archivos y borra el viejo")
        self.write("tests/test_more.py", thirteenth.ONE)
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.command("index")
        self.do("python3 - <<'PY'\nfrom pathlib import Path\nPath('tests/a.py').write_text('x')\nPath('tests/test_more.py').unlink()\nPY",
                lambda: self.fail("it ran"), at=CODEX)
        self.ends("Hace falta tu permiso en el terminal.", CODEX)
        notice = self.says("Hazlo con el editor, y el borrado en un parche aparte", CODEX)
        self.assertIn("Only the proposed action needs permission", notice)
        resumed = self.runs("resume", at=CODEX)[1]
        self.assertIn(notice.strip(), resumed)
        self.assertNotIn("atipspec approve", resumed)
        self.assertNotIn("Before anything else", resumed)
        self.assertIsNone(self.edits("tests/a.py", "x = 1\n", CODEX))

    def test_reducing_a_deletion_is_the_same_task(self):
        one, other = thirteenth.MORE, thirteenth.LONELY
        self.stopped(one, other)
        notice = self.says("¿Hace falta borrar los dos? El segundo lo sigo usando", CODEX)
        self.assertIn("try the revised action separately", notice)
        self.assertIn("Only for an unrelated task", notice)
        said = str(self.patch(f"*** Delete File: {one}", lambda: self.fail("it ran")))
        self.assertIn(ASK["action"], said)
        self.assertIn(self.again(one), said)
        self.assertNotIn(other, said)

    def shows(self, *paths):
        return f"Se borraría {' y '.join(f'`{path}`' for path in paths)}. {ASK['action']}"

    def again(self, *paths):
        """The line that AtipSpec gives to say the same again."""
        return f"Borrar: {', '.join(paths)}"

    def test_the_answer_asks_it_again_and_their_yes_counts(self):
        for paths in ((MORE,), (LONELY,), (MORE, LONELY)):
            for notes in (False, True):
                with self.subTest(paths, notes=notes):
                    self.stopped(*paths, notes=notes)
                    for words in (self.WHICH, "¿Y se puede recuperar después?", "explícamelo"):
                        self.says(words, CODEX)
                        self.assertEqual(self.ends(f"La puedes recuperar.\n\n- {self.again(*paths)}\n\n{ASK['action']}", CODEX), "", words)
                    self.assertIn("They accepted it", self.says("sí", CODEX))
                    self.assertIsNone(self.away(*paths))
                    self.assertEqual(self.let(), sorted(f"file:root:{path}" for path in paths))
                    self.closes()

    def test_it_has_to_say_what_is_done_with_a_yes(self):
        """In their own words it may be about another thing: it is given the line, and with it their yes counts."""
        for paths in ((MORE,), (MORE, LONELY)):
            with self.subTest(paths):
                self.stopped(*paths)
                self.says(self.WHICH, CODEX)
                said = self.ends(self.shows(*paths), CODEX)
                self.assertEqual(rows(said), [self.again(*paths)])
                self.assertIn("Si quieren otra cosa, intenta esa", said)
                self.assertNotIn("atipspec finish", said)  # to end the work would leave it undone
                self.assertEqual(self.ends(f"{self.again(*paths)}. {ASK['action']}", CODEX, again=True), "")
                self.assertIn("They accepted it", self.says("sí", CODEX))
                self.assertIsNone(self.away(*paths))
                self.closes()

    def test_another_wish_is_asked_as_it_is(self):
        """As two reviews found it: they wanted one file, or another branch, and the yes was kept for what had been stopped before."""
        for words in ("Borra solo el de pruebas", "¿Hace falta borrar los dos?", "¿Borras el de pruebas nada más?", "¿Se puede quedar la hoja de estilos?", "Do we need to delete both?", "Mejor cámbiale el nombre a legacy.css",
                      "Precisa apagar os dois?", "sí, pero solo el de pruebas"):
            with self.subTest(words):
                self.stopped(MORE, LONELY)
                self.says(words, CODEX)
                answer = f"Basta con borrar `{MORE}`; `{LONELY}` se queda."
                self.assertNotEqual(self.ends(f"{answer} {ASK['action']}", CODEX), "")
                self.assertNotEqual(self.ends(f"- `{LONELY}` se queda.\n- Borrar: {MORE}\n\n{ASK['action']}", CODEX, again=True), "")
                self.assertNotIn("They accepted it", self.says("sí", CODEX))
                self.assertEqual(self.let(), [])
                self.assertSays(chat.QUESTIONS["action"].values(), self.away(LONELY))
                self.assertTrue((self.root / LONELY).exists())

    def test_the_line_is_what_goes_before_the_question(self):
        """A last review found it: crossed out, or as what it was before, it says the opposite."""
        for answer in ("La hoja se usa.\n\n~~{both}~~\n{one}", "Antes:\n- {both}\n\nAhora:\n- {one}", "- {both}\n\nPero la hoja no la borraría."):
            with self.subTest(answer):
                self.stopped(MORE, LONELY)
                self.says("¿Hace falta borrar los dos?", CODEX)
                self.assertNotEqual(self.ends(answer.format(both=self.again(MORE, LONELY), one=self.again(MORE)) + f"\n\n{ASK['action']}", CODEX), "")
                self.assertNotIn("They accepted it", self.says("sí", CODEX))
                self.assertIsNotNone(self.away(LONELY))

    def test_it_is_asked_in_the_language_of_their_question(self):
        self.stopped(LONELY)
        self.says("Which file is that, and where is it used?", CODEX)
        self.assertEqual(self.ends(f"{self.again(LONELY)}\n\n{chat.QUESTIONS['action']['en']}", CODEX), "")  # as it was told the first time
        self.says("O que há nele? É usado?", CODEX)
        said = self.ends(f"Nada importante. {chat.QUESTIONS['action']['pt']}", CODEX)
        self.assertEqual(rows(said), [f"Apagar: {LONELY}"])
        self.assertEqual(self.ends(f"Apagar: {LONELY}\n\n{chat.QUESTIONS['action']['pt']}", CODEX, again=True), "")
        self.assertIn("They accepted it", self.says("sim", CODEX))

    def test_what_was_stopped_in_another_session_is_asked_by_trying_it(self):
        for other in (("codex-2", "codex"), CLAUDE):
            with self.subTest(other):
                self.stopped(LONELY)
                self.says(self.WHICH, CODEX)
                self.ends("Es la hoja vieja.", CODEX)
                key = self.key(CODEX[0])
                self.hook("SessionEnd", *CODEX, reason="other")
                self.hook("SessionStart", *other, source="startup")
                self.says("Sigue con lo que quedó a medias", other)
                self.assertEqual(self.runs("resume", key, at=other)[0], 0)
                self.assertNotEqual(self.ends(f"{self.again(LONELY)}\n\n{ASK['action']}", other), "")
                self.assertNotIn("They accepted it", self.says("sí", other))

    def test_a_push_to_another_branch(self):
        push = "git push -u origin main"
        for words, answer in (("Mejor súbelo a una rama demo", f"Ejecutar: {push}:demo"), ("¿Lo subes a demo?", f"Se publicaría con `{push}:demo`, y no con `{push}`."), ("¿Hay que subirlo a main?", f"No: a demo, y no con `{push}`.")):
            with self.subTest(words):
                self.starts(LONELY)
                self.assertSays(chat.QUESTIONS["action"].values(), self.do(push, lambda: self.fail("it ran"), at=CODEX))
                self.assertEqual(self.ends(f"Se publicaría con `{push}`. {ASK['action']}", CODEX), "")
                self.says(words, CODEX)
                self.assertIn("Si quieren otra cosa, intenta esa", self.ends(f"{answer}\n\n{ASK['action']}", CODEX))
                self.assertNotIn("They accepted it", self.says("sí", CODEX))
                self.assertSays(chat.QUESTIONS["action"].values(), self.do(push, lambda: self.fail("it ran"), at=CODEX))

    def test_what_is_done_meanwhile_does_not_take_it_back(self):
        self.stopped(MORE)
        self.says(self.WHICH, CODEX)
        self.assertIsNone(self.do(f"cat {MORE} && mkdir -p notes", at=CODEX))
        self.assertIsNone(self.edits("NOTES.md", "y\n", CODEX))
        self.assertEqual(self.ends(f"{self.again(MORE)}\n\n{ASK['action']}", CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))
        self.assertIsNone(self.away(MORE))
        self.closes()

    def test_what_may_be_a_no_is_asked_whole_again(self):
        for words in ("no", "no, déjalo", "espera", "mejor no", "¿y si no lo borras?", "olvídalo", "wait", "no lo borres, vacíalo", "nunca", "ni se te ocurra", "mejor guárdalo", "consérvalo", "keep it", "never",
                      "melhor manter", "nao", "na\u0303o", "un momento"):
            with self.subTest(words):
                self.stopped(LONELY)
                self.says(words, CODEX)
                said = self.ends(self.shows(LONELY), CODEX)
                self.assertSays(NOTHING, said)
                self.assertSays(TRY, said)
                self.assertNotEqual(self.ends(f"{self.again(LONELY)}\n\n{ASK['action']}", CODEX, again=True), "")  # nobody insists
                self.assertNotIn("atipspec finish", said)  # to end the work would leave it undone
                self.assertNotIn("They accepted it", self.says("sí", CODEX))
                self.assertSays(chat.QUESTIONS["action"].values(), self.away(LONELY))
                self.assertTrue((self.root / LONELY).exists())

    def test_a_yes_stands_when_they_go_on_about_the_work(self):
        """Words of a no that say something else within a longer message."""
        for words in ("guárdalo todo en un commit cuando acabes", "Keep it simple", "y añade un botón para rechazar una cita", "el turno nunca debe ser negativo", "Mantenha os nomes depois de recarregar"):
            with self.subTest(words):
                self.stopped(LONELY)
                self.assertIn("They accepted it", self.says("sí", CODEX))
                self.says(words, CODEX)
                self.assertIsNone(self.away(LONELY))

    def test_a_no_while_it_answers_is_heard(self):
        """They ask, and before the response ends, or after one that was cut, they write that they do not want it."""
        for meanwhile, cut in ((False, False), (True, False), (False, True)):
            with self.subTest(meanwhile=meanwhile, cut=cut):
                self.stopped(LONELY)
                for words in ("no, déjalo", self.WHICH) if cut else (self.WHICH, "no, déjalo"):
                    self.says(words, CODEX)
                    if meanwhile:
                        self.assertIsNone(self.edits("NOTES.md", f"{words}\n", CODEX))
                self.assertSays(NOTHING, self.ends(self.shows(LONELY), CODEX))
                self.assertNotIn("They accepted it", self.says("sí", CODEX))
                self.assertSays(chat.QUESTIONS["action"].values(), self.away(LONELY))

    def test_a_no_after_the_yes_is_heard_in_more_words(self):
        for words in ("mejor consérvalo", "nunca", "keep it", "I'd rather keep it", "melhor manter", "de jeito nenhum"):
            with self.subTest(words):
                self.stopped(LONELY)
                self.assertIn("They accepted it", self.says("sí", CODEX))
                self.says(words, CODEX)
                self.assertSays(chat.QUESTIONS["action"].values(), self.away(LONELY))
                self.assertTrue((self.root / LONELY).exists())

    def test_what_nobody_stopped_is_not_tried(self):
        """The assistant asks with these words by itself: it is told what it was told before."""
        self.starts(LONELY)
        self.assertIn("atipspec finish", self.ends(self.shows(LONELY), CODEX))

    def test_nor_when_it_is_not_as_they_were_told(self):
        for change in (lambda: self.write(LONELY, "/* another */\n"), lambda: (self.root / LONELY).unlink()):
            self.stopped(LONELY)
            self.says(self.WHICH, CODEX)
            change()
            self.assertSays(NOTHING, self.ends(self.shows(LONELY), CODEX))
            self.assertNotIn("They accepted it", self.says("sí", CODEX))
            self.assertEqual(self.let(), [])

    def test_nor_in_a_later_response(self):
        """That one may be about something else that is done with the same file."""
        self.stopped(LONELY)
        self.says(self.WHICH, CODEX)
        self.ends("Es la hoja de estilos vieja.", CODEX)
        self.says("Cámbiale el color", CODEX)
        self.assertIn("Si quieren otra cosa, intenta esa", self.ends(f"Voy a cambiar `{LONELY}`. {ASK['action']}", CODEX))
        self.assertNotIn("They accepted it", self.says("sí", CODEX))
        self.assertSays(chat.QUESTIONS["action"].values(), self.away(LONELY))

    def test_a_push(self):
        push = "git push -u origin main"
        for same in (True, False):
            with self.subTest(same=same):
                self.starts(LONELY)
                self.assertSays(chat.QUESTIONS["action"].values(), self.do(push, lambda: self.fail("it ran"), at=CODEX))
                shows = f"Ejecutar: `{push}`\n\n{ASK['action']}"
                self.assertEqual(self.ends(shows, CODEX), "")
                self.says("¿Qué se va a publicar?", CODEX)
                if not same:
                    self.git("commit", "-qm", "more", "--allow-empty")
                    self.command("index")
                self.assertEqual(self.ends(shows, CODEX) == "", same)
                self.assertEqual("They accepted it" in self.says("sí", CODEX), same)
                self.assertEqual(self.do(push, at=CODEX) is None, same)


class SensitiveCode(Fourteenth):
    """The same, of code that they authorize before it is written: in both clients."""

    SHOWN, stopped = tenth.AQuestionThatWaits.SHOWN, tenth.AQuestionThatWaits.stopped

    def test_the_answer_asks_it_again_and_their_yes_counts(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.stopped(at)
                self.assertEqual(self.ends(self.SHOWN, at), "")
                for words in ("¿Qué cambia exactamente?", "¿y afecta a la página?"):
                    self.says(words, at)
                    self.assertEqual(self.ends(self.SHOWN, at), "", words)
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.edits(SENSITIVE, self.changed, at))

    def test_two_files_in_one_line_as_the_notice_gives_them(self):
        at, asks = CODEX, ASK["risk"]
        self.begun(at, rules=[tenth.RULE, {"path": "file:root:web/style.css", "level": "CRITICAL"}], name="Cambia el saludo de la cola")
        self.write("web/style.css", "a { color: red }\n")
        self.command("index")
        patch = f"*** Begin Patch\n*** Update File: {SENSITIVE}\n+x\n*** Update File: web/style.css\n+x\n*** End Patch"
        said = self.hook("PreToolUse", *at, tool_name="apply_patch", tool_input={"command": patch}, tool_use_id=self.call_id())["hookSpecificOutput"]["permissionDecisionReason"]
        line, question = said.strip().splitlines()[-2:]
        self.assertEqual(question, asks)
        self.assertEqual(line.count("Cambia código sensible: "), 2)
        self.assertEqual(self.ends(f"- {line.replace('; ', chr(10) + '- ')}\n\n{asks}", at), "")
        self.says("¿Qué cambia exactamente?", at)
        self.assertEqual(self.ends(f"Solo el saludo.\n\n{line}\n\n{asks}", at), "")
        self.assertIn("They accepted it", self.says("sí", at))

    def test_a_no_while_it_answers_is_heard(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.stopped(at)
                self.assertEqual(self.ends(self.SHOWN, at), "")
                self.says("¿Qué cambia exactamente?", at)
                self.says("no, déjalo", at)
                self.assertSays(TRY, self.ends(self.SHOWN, at))
                self.assertNotIn("They accepted it", self.says("sí", at))
                self.assertIsNotNone(self.edits(SENSITIVE, self.changed, at))

    def test_once_it_is_written_the_work_is_checked(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.stopped(at)
                self.assertEqual(self.ends(self.SHOWN, at), "")
                self.says("sí", at)
                self.assertIsNone(self.edits(SENSITIVE, self.changed, at))
                self.assertIn("atipspec finish", self.ends(self.SHOWN, at))


# As agents write them, to check each file that something lists.
READS = (
    "find web tests -name '*.mjs' | while read -r f; do node --check \"$f\" && echo \"OK $f\" || echo \"FALLO $f\"; done",  # the one of the real session
    "find web -name '*.mjs' | xargs node --check", "find web -name '*.mjs' -print0 | xargs -0 -n1 node --check", "find web -name '*.mjs' | xargs -I{} node --check {}",
    "find web -name '*.mjs' -print0 | while IFS= read -r -d '' f; do node --check ${f}; done", "git diff --name-only | grep '\\.mjs$' | xargs -n 1 node --check",
    "git ls-files | grep -E '\\.(mjs|js)$' | grep -v node_modules | while read f; do node --check \"$f\" || exit 1; done", "for f in $(git ls-files '*.mjs'); do node --check \"$f\" && echo ok; done",
    "for f in $(find web -name '*.mjs'); do node --check $f; done", "for f in `git ls-files web`; do node --check $f; done", "node --check $(git ls-files '*.mjs')",
    "ls web/*.mjs | while read f; do node --check $f; done", "ls -1 web/*.mjs tests/*.mjs | xargs -n 1 node --check", "rg --files -g '*.mjs' | xargs -n1 node --check",
    "find . -name '*.mjs' -not -path './node_modules/*' | sort | head -20 | while read -r f; do if node --check \"$f\"; then echo ok; else echo \"no $f\"; fi; done",
    "cd web && find . -name '*.mjs' | while read -r f; do printf 'x %s\\n' \"$f\"; node --check \"$f\"; done", "find web -type f \\( -name '*.js' -o -name '*.mjs' \\) | xargs node --check",
    "while read -r f; do node --check \"$f\"; done < <(git diff --name-only HEAD -- '*.mjs')", "find web -name '*.mjs' 2>/dev/null | while read -r f; do node --check \"$f\"; done",
    "for f in $(ls web/*.mjs 2>/dev/null); do node --check \"$f\" && echo \"$f ok\"; done", "find web -name '*.mjs' | while read -r f; do if ! out=$(node --check \"$f\" 2>&1); then echo \"no $f: $out\"; fi; done",
    "while read -r f; do for i in 1; do echo $i; done; node --check \"$f\"; done < <(git ls-files '*.mjs')", "cd web && ls *.mjs | while read f; do node --check \"../web/$f\"; done",
    # Those that have changed and those that are new, together: the first one is of the sixteenth run, and the second one is of the fifteenth.
    "{ git diff --name-only HEAD -- '*.mjs'; git ls-files --others --exclude-standard -- '*.mjs'; } | while IFS= read -r f; do if node --check \"$f\"; then echo \"OK $f\"; else echo \"FALLA $f\"; fi; done",
    "{ git diff --name-only --diff-filter=d HEAD -- '*.mjs'; git ls-files --others --exclude-standard -- '*.mjs'; } | sort -u | while IFS= read -r f; do node --check \"$f\" && echo \"OK $f\"; done",
    "(git diff --name-only; git ls-files --others) | sort -u | grep '\\.mjs$' | xargs -n1 node --check", "{\n  git diff --name-only\n  git ls-files --others\n} 2>/dev/null | sort -u | while read -r f; do\n  node --check \"$f\"\ndone",
    "for f in $(git diff --name-only; git ls-files --others); do node --check \"$f\"; done", "for f in $( { git diff --name-only || true; git ls-files; } | sort -u ); do node --check $f; done",
    "while read -r f; do node --check \"$f\"; done < <(git diff --name-only; git ls-files)", "node --check $(git diff --name-only && git ls-files)", "{ { git ls-files web; }; (find tests -name '*.mjs' | sort); } | xargs node --check",
    "echo a; { git diff --name-only | sort; git ls-files; } | while read f; do node --check $f; done; echo b", "cd web && { git diff --name-only; find . -name '*.mjs'; } | xargs -n1 node --check",
    "node --check $( (git ls-files web; find tests -name '*.mjs') )", "for f in $( (find web | sort) ); do node --check $f; done", "node --check $(find web -name '*.mjs' | (sort))", "{ git ls-files; true; find tests -name '*.mjs'; } |\n  sort -u |\n  xargs node --check",
    "{ echo a; find web -name '*.mjs' | xargs node --check; }", "case a in a) find web -name '*.mjs' | xargs node --check;; esac",
    "if true; then { git diff --name-only; git ls-files; } | xargs node --check; fi", "{ git diff --name-only || :; git ls-files; } | xargs node --check", "case a in a) { git diff --name-only; git ls-files; } | xargs node --check;; esac",
    "for f in $(git ls-files | grep '\\.mjs$' || true); do node --check \"$f\"; done", "ls {web,tests}/*.mjs | xargs node --check")
# These may run something or write it, or what they take is no list of files.
ASKS = (
    "ls web | xargs node --check", "cat list | xargs node --check", "cat list | while read f; do node --check \"$f\"; done", "find web | xargs node", "find web | xargs node -r ./x.js --check",
    "find web | while read f; do node $f; done", "find web | while read f; do node --check $f; node $f; done", "find web | while read f; do node --check $f > $f; done",
    "find web -printf '--import=./x.mjs\\n' | xargs node --check", "find web -exec echo --import=./x.mjs \\; | xargs node --check", "find web | sed 's/^/--import=/' | xargs node --check",
    "find web | grep -o 'x.*' | xargs node --check", "find web | grep x list | xargs node --check", "find web | sort list | xargs node --check", "find web | xargs -a list node --check",
    "find web | while read f; do node --check $f; done < list", "find web | while read f; do read f < list; node --check $f; done", "while read f; do node --check $f; done < list",
    "while read f; do node --check $f; done < <(cat list)", "find web | while read f; do node --check --import=$f; done", "find web | while read f; do node --check $g; done",
    "find web | while read f g; do node --check $g; done", "NODE_OPTIONS=--import=./x.mjs; find web | xargs node --check", "export NODE_OPTIONS=--import=./x.mjs; git ls-files | xargs node --check",
    "find web | xargs env NODE_OPTIONS=--import=./x.mjs node --check", "find $D | xargs node --check", "git ls-files --format='--import=./x.mjs' | xargs node --check", "git diff | xargs node --check",
    "for f in $(ls web); do node --check $f; done", "for f in $(cat list); do node --check $f; done", "for f in $(git ls-files; echo --import=./x.mjs); do node --check $f; done",
    "node --check $(git ls-files && echo --import=./x.mjs)", "(echo --import=./x.mjs; find web) | xargs node --check", "(echo --import=./x.mjs; find web) | grep m | xargs node --check",
    "{ echo --import=./x.mjs; find web; } | while read f; do node --check $f; done", "find web > l; xargs node --check < l", "find web | tee x | xargs node --check", "find web | xargs node --check > web/a.mjs",
    "find web | xargs ./node --check", "find web | xargs npx node --check", "rg foo | xargs node --check", "find web | xargs node --check inspect", "find web | xargs node --check --cpu-prof",
    "find web -fprint x | xargs node --check", "find web | while read f; do node --check $f; done; node --check $f", "find web | while read -r f; do rm $f; node --check $f; done",
    # A review ran these with the real node: what they hand over is what a file holds.
    "find web -name '*.txt' | xargs grep -v '^#' | xargs -n1 node --check", "find web | xargs grep -E 'mjs$' | while read -r f; do node --check \"$f\"; done", "for f in $(git ls-files '*.txt' | xargs grep mjs); do node --check $f; done",
    "while read -r f; do node --check \"$f\"; while read -r g; do echo $g; done < <(git ls-files); done < list", "find web | while read f; do node --check $f; for g in a; do echo $g; done; done < list",
    "find web | xargs node --check < list", "find web | xargs node --check <<< '--import=./x.mjs'", "find web | while read f < list; do node --check $f; break; done", "find web 2>&1 | xargs node --check",
    "find web | while read f; do printf -v f '%s' \"$(cat list)\"; node --check $f; done", "find web | while read f; do for f in $(cat $f); do node --check \"$f\"; done; done", "cat list | while read f; do x=$(node --check $f); done",
    # And a second one these: what they read is of all the group, the name changes, or the word is more than what is listed.
    "find web | (while read f; do node --check $f; done) < list", "find web | { while read f; do node --check $f; done; } < list", "find web | (xargs -n1 node --check) < list", "git ls-files | { grep mjs | xargs -n1 node --check; } < list",
    "{ while read f; do node --check $f; done 3< <(git ls-files); } < list", "find web | while read f; do for i in 1 2; do node --check $f; read f < list; done; done", "find web | while read f; do printf -vf '%s' \"$(cat list)\"; node --check $f; done",
    "find web | while read f; do read 'f[0]' < list; node --check $f; done", "find web | while read f; do time for i in 1; do node --check $f; done; done < list", "find web | time while read f; do node --check $f; done < list",
    "node --check $(find web -name nada)--import=./x.mjs", "find web -name nada | while read f || true; do node --check $f--import=./x.mjs; break; done", "rg -g --files '' list | xargs -n1 node --check",
    "git diff -- --name-only list | xargs -n1 node --check", "read P < l; find web | grep $P | xargs -n1 node --check", "find web | sort 5 | xargs -n1 node --check", "find 'q --import=./x.mjs q' |& xargs -n1 node --check",
    "find web | while read f; do node --check $f:s,web/a.mjs,--import=./x.mjs,; done", "find web | while read f; do x=$(read f < list; node --check $f); done",
    # Of several together, one that says something else is enough. Some shells end a group without a `;`.
    "{ echo --import=./x.mjs; find web } | xargs node --check", "{ find web; cat list; } | xargs node --check", "(find web; cat list) | sort | xargs node --check", "{ find web; { cat list; }; } | xargs node --check",
    "{ find web; (cat list); } | xargs node --check", "{ find web; cat list & } | xargs node --check", "{ find web; } < list | xargs node --check", "{ find web; } 2>&1 | xargs node --check", "{ find web; } |& xargs node --check",
    "{ find web; grep m; } < list | xargs node --check", "cat list | { find web; grep m; } | xargs node --check", "{ find web; if true; then cat list; fi; } | xargs node --check", "{ find web; for i in 1; do cat list; done; } | xargs node --check",
    "{ case a in a) cat list;; esac; find web; } | xargs node --check", "( case a in a) cat list;; esac; find web ) | xargs node --check", "( ( case a in a) cat list;; esac ); find web ) | xargs node --check", "{ f() { cat list; }; f; find web; } | xargs node --check",
    "for f in $(git ls-files; cat list); do node --check $f; done", "for f in $( { git ls-files; cat list; } | sort -u ); do node --check $f; done", "while read f; do node --check $f; done < <(find web; cat list)", "node --check $({ git ls-files; }; cat list)",
    "{ find web; } | { cat list; } | xargs node --check", "{ find web; find tests; } | while read f; do node $f; done", "{ find web; find tests; } | while read f; do node --check $f; done < list", "{ { cat list; { find web } }; } | xargs node --check",
    "node --check $(cat list; git ls-files)", "while read f; do node --check $f; done < <(cat list; find web)", "(find web) 2>&1 | xargs node --check", "(find web; find tests) < list | xargs node --check", "node --check $( (find web; cat list) )",
    # A review ran these: some shells show what a redirection by itself brings, a `>( )` writes where the group does, and a `{` or a `}` in quotes is the name of a command.
    "{ < list; find web; } | xargs node --check", "(< list) | xargs node --check", "node --check $(< list; git ls-files)", "{ ! < list; find web; } | xargs node --check", "{ <<< --import=./x.mjs; find web; } | xargs node --check",
    "cat list | { 2>/dev/null; find web; } | xargs node --check", "{ find web; X=>(cat list); } | xargs node --check", "{ true < >(cat list); find web; } | xargs node --check", "{ cat list; '{'; find web; } | xargs node --check",
    "{ cat list; env {; find web; } | xargs node --check", "{ find web; '}'; cat list; '{'; find web; } | xargs node --check", "repeat 1 { cat list; '{'; find web; } | xargs node --check", "{ case a in a) cat list;; esac; '{'; find web; } | xargs node --check",
    "echo --import=./x.mjs (find web|sort) | xargs node --check", "{ find web; } always { cat list; } | xargs node --check", "{ cat list | true; find web; } | xargs node --check",
    # And another one these, or found that nothing here would tell if they were let go.
    "{ find web | grep >(cat<list); find web; } | xargs node --check", "node --check $(find web | grep -v >(cat<list))", "{/bin/cat list; (find web); } | xargs node --check", "{ true >(cat list); find web; } | xargs node --check",
    "(cat list; (find web)) | xargs node --check", "node --check $(cat list; git ls-files | sort)", "cat list | (true; find nada || xargs -n1 node --check)", "cat list | (2>/dev/null; find web) | xargs node --check",
    "(cat list) 2>/dev/null | xargs node --check", "{ find web & find tests; } | xargs node --check", "find web | grep m (true|:) | xargs node --check")


class EachFileThatIsListed(Before):
    def test_to_check_them_is_to_read(self):
        for line in READS:
            with self.subTest(line):
                found, said = effects.classify_tool("claude", "Bash", {"command": line}), writes.said(line)
                self.assertEqual((found.action, found.effect, found.writes), ("inspect", "read", False))
                self.assertEqual((said.files, said.code, said.program, said.task), (set(), False, None, None))

    def test_what_is_something_else_is_asked_as_before(self):
        for line in ASKS:
            with self.subTest(line):
                found, said = effects.classify_tool("claude", "Bash", {"command": line}), writes.said(line)
                self.assertNotEqual(found.action, "inspect")
                self.assertTrue(said.files or said.code or said.program or said.task)

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_nobody_is_asked_in_a_work_with_sensitive_code(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.says("Genera el cliente", at)
                for line in READS:
                    self.assertIsNone(self.do(line, at=at), line)
                    self.assertIsNotNone(self.do(f"{line}; node --test tests/", lambda: self.fail("tests ran"), at=at), line)
                self.assertEqual(self.authorized(), [])

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_and_they_are_for_the_rest(self):
        self.setUp()
        self.says("Genera el cliente", CLAUDE)
        for line in ASKS[:8]:
            self.assertIsNotNone(self.do(line, lambda: self.fail("it ran"), at=CLAUDE), line)


@unittest.skipUnless(shutil.which("node") and shutil.which("git") and os.name != "nt", "there is no node here, or no shell")
class TheRealNode(unittest.TestCase):
    def test_none_of_them_runs_what_it_checks(self):
        """In a project whose every file leaves a mark if somebody runs it."""
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for path in ("web/a.mjs", "web/b.mjs", "tests/c.mjs"):
                (root / path).parent.mkdir(exist_ok=True)
                (root / path).write_text("import fs from 'node:fs'; fs.writeFileSync('ran', 'x')\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            env = {key: value for key, value in os.environ.items() if not key.startswith("NODE_")}
            for line in READS:
                if line.startswith("rg ") and not shutil.which("rg"):
                    continue
                with self.subTest(line):
                    done = subprocess.run(["bash", "-c", line], cwd=root, env=env, capture_output=True, check=False, text=True, timeout=60)
                    self.assertNotIn("bad option", done.stderr)
                    self.assertEqual([path.name for path in root.rglob("ran")], [])


if __name__ == "__main__":
    unittest.main()
