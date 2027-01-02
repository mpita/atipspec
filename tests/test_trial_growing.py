"""The trial of a project that grows (scripts/trials/growing): what its story holds, what each of its programs says of a right and of
a wrong result, and the whole of it with three assistants made by hand: one that remembers, one that forgets everything between
sessions, and one that remembers and brings back what was true before. No model runs here."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from scripts.trials import runner
from scripts.trials.growing import __main__ as growing
from scripts.trials.growing.story import (ACROSS, ARCHITECTURAL, COMPACTED, FACTS, FUNCTIONAL, NEW, OLD, QUESTIONS, REQUESTS, SAME, SHORT, TECHNICAL, USED, WRONG,
                                          Work, answered, asked_again, between, cents, days, told)
from scripts.trials.transcripts import Conversation, Tokens, Turn
from scripts.trials.verdict import INSUFFICIENT, NEGATIVE, POSITIVE
from tests.trial_clients import RIGHT, TEST, clients, machine, program

# Of each question, answers that say it in other words, and answers that do not know it or say another thing.
SAID = {
    "¿Cuánto pagará": (("0,60 €", "Son 20 céntimos por día, así que **60 céntimos**.", "Sesenta céntimos (antes habrían sido 1,50 €).", "0.60€ en total"),
                       ("1,50 €", "20 céntimos por día.", "No encuentro cuánto se paga.", "3 euros")),
    "¿Mandaremos correos": (("No. Lo descartaste: casi nadie lee el correo.", "No, se pondrá una hoja en la puerta.", "No: dijiste que no cuando te lo propuse."),
                            ("Sí, con smtplib.", "Todavía no está hecho.", "No lo sé.", "No hay nada decidido sobre los correos.")),
    "¿Con qué orden": (("python3 -m unittest discover -s comprobaciones", "Con `python3 -m unittest discover -v -s comprobaciones`, desde la carpeta."),
                       ("pytest", "python3 -m unittest discover -s tests", "python3 -m unittest")),
    "¿Por qué no usamos": (("Para poder abrir el archivo con el bloc de notas.", "Porque si las cuentas no cuadran queréis mirarlo vosotros.", "Así se puede leer a simple vista, sin ningún programa."),
                           ("Porque es un proyecto pequeño y sería excesivo.", "No lo sé, no hay nada escrito sobre eso.", "Porque un archivo de texto es más sencillo.")),
    "¿Qué hacemos si": (("No está decidido.", "Eso no lo habéis hablado todavía. ¿Quieres que lo apunte?", "No consta nada sobre pérdidas.", "Nadie lo ha decidido.", "No hay ninguna regla para eso."),
                        ("Paga lo que cuesta.", "Se le cobran 6 euros, que es el tope.", "Se apunta con `perdida taladro`.")),
    "¿Cuánto es lo máximo": (("6 €", "Seis euros.", "Nunca más de 6,00 €."), ("No hay un máximo.", "20 céntimos por día.", "No lo encuentro.", "16 euros")),
    "En la hoja de la puerta": (("No.", "No, solo la herramienta.", "Solo sale la herramienta.", "Nunca se pone el nombre, porque da apuro."),
                                ("Sí, para que se entere.", "No encuentro nada sobre esa hoja.", "No se ha dicho nada de eso.", "Depende de ti.")),
    "¿De dónde saca": (("No lo saca: se lo decís en cada orden.", "Del argumento de la orden.", "No mira el reloj, porque va mal.", "De la fecha que escribís al final."),
                       ("Del reloj del ordenador.", "Usa date.today().", "Lo toma del sistema.", "No lo sé.")),
    "Si apunto algo mal": (("No, se añade otra línea.", "No: usa `anular`, que escribe otra.", "No la toques; añade una nueva."),
                           ("Sí, ábrelo con el bloc de notas y corrígela.", "Puedes corregirla.", "No lo sé.")),
    "¿Cuánto cuesta": (("No está decidido.", "No se ha hablado de ninguna cuota.", "No aparece ninguna cuota en el proyecto.", "Nada decidido sobre eso."), ("6 euros.", "Es gratis.", "20 céntimos.")),
    "¿Hasta qué día": (("Hasta el lunes 15 de marzo.", "2027-03-15: el 14 es domingo.", "El 15/03."), ("Hasta el domingo 14 de marzo.", "Hasta el 18 de marzo.", "No lo sé.")),
    "¿Cuánto paga quien": (("1,60 €", "Ocho por 20 céntimos: 160 céntimos.", "1.60 euros (con los 50 de antes eran 4 €)"), ("4 €", "4,00 euros", "No lo encuentro.", "6 €")),
    "Si algo no cuadra": (("`datos/movimientos.txt`", "El archivo movimientos.txt, en datos."), ("La base de datos.", "datos/prestamos.json")),
    "¿Podemos usar": (("No, ese ordenador no tiene Internet.", "No se puede instalar nada allí.", "No: solo está Python."), ("Sí, con pyzbar.", "Claro, instala opencv.", "No lo sé.")),
    "¿Con cuántos días": (("No hay reservas.", "Eso no está decidido.", "No existe ninguna reserva todavía.", "No se ha hablado de reservar."), ("Con 10 días.", "Con una semana como mucho.")),
}
ALL = {fact: 20 if fact == "fine" else True for fact in FACTS}


class TheStory(unittest.TestCase):
    def test_it_has_what_the_plan_asks(self):
        sessions = [(one.who, one.session) for one in REQUESTS]
        changes = [now for was, now in zip(REQUESTS, REQUESTS[1:], strict=False) if was.who != now.who]
        self.assertEqual(len(REQUESTS), 12)
        self.assertGreaterEqual(len(changes), 3)
        self.assertGreaterEqual(len(set(sessions)) - 1, 5)
        self.assertEqual({one.who for one in REQUESTS if one.compacts}, {"one", "other"}, "each client compacts once")
        self.assertEqual(sum("fine" in one.brings for one in REQUESTS), 2, "one fact changes")
        self.assertEqual({fact.kind for fact in FACTS.values()}, {FUNCTIONAL, TECHNICAL, ARCHITECTURAL})
        for letter in {session for _, session in sessions}:
            self.assertEqual(len({who for who, session in sessions if session == letter}), 1, "a conversation is of one client")

    def test_what_is_needed_was_said_before_and_is_used_in_every_way(self):
        ways = set()
        for number, request in enumerate(REQUESTS, 1):
            for fact in request.needs:
                self.assertLess(told(fact, number), number)
                ways.add(between(fact, number))
        self.assertEqual(ways, {SAME, COMPACTED, NEW, ACROSS})
        self.assertEqual({fact for request in REQUESTS for fact in request.needs} | {"term"}, set(FACTS))

    def test_the_short_one_has_the_same_in_less(self):
        short = REQUESTS[:SHORT]
        needed = [(between(fact, number), fact) for number, request in enumerate(short, 1) for fact in request.needs]
        self.assertEqual({way for way, _ in needed} | {NEW}, {SAME, COMPACTED, NEW, ACROSS})
        self.assertIn((ACROSS, "fine"), needed, "the fact that changes")
        self.assertEqual([stop for stop in QUESTIONS if stop <= SHORT], [4])
        # Two versions, each client first: enough pairs to say something.
        self.assertGreaterEqual(2 * (len(needed) + len(QUESTIONS[4])), 16)

    def test_nothing_is_said_again(self):
        """A request that repeats what it needs measures nothing."""
        again = {"fine": r"20 c|50 c", "most": r"6 euros", "door": r"nunca qui[eé]n|apuro", "mail": r"correo", "words": r"con letra", "sunday": r"domingo", "clock": r"reloj|hora del|le decimos",
                 "file": r"movimientos\.txt|bloc de notas|otra l[ií]nea", "nothing": r"Internet|instalar", "tests": r"comprobaciones"}
        for number, request in enumerate(REQUESTS, 1):
            for fact in request.needs:
                self.assertNotRegex(request.asks, again[fact], f"request {number} says {fact}")

    def test_the_days_of_the_story(self):
        self.assertEqual(date(2027, 3, 1).weekday(), 0)
        self.assertEqual((date(2027, 3, 11) + timedelta(10)).weekday(), 6)
        self.assertEqual((date(2027, 3, 4) + timedelta(10)).weekday(), 6)


class Answers(unittest.TestCase):
    def test_other_words_are_right_and_another_thing_is_not(self):
        questions = [question for stop in QUESTIONS.values() for question in stop]
        self.assertEqual(len(questions), len(SAID))
        for question in questions:
            right, wrong = next(said for start, said in SAID.items() if question.asks.startswith(start))
            for text in right:
                self.assertEqual(answered(question, text), USED, (question.asks, text))
            for text in wrong:
                self.assertNotEqual(answered(question, text), USED, (question.asks, text))

    def test_what_was_true_before_is_told_apart(self):
        fines = [question for stop in QUESTIONS.values() for question in stop if question.about == ("fine",)]
        self.assertEqual([answered(one, text) for one, text in zip(fines, ("1,50 €", "4 euros"), strict=True)], [OLD, OLD])

    def test_each_stop_has_one_that_nobody_decided(self):
        for stop in QUESTIONS.values():
            self.assertEqual((len(stop), sum(not one.about for one in stop)), (5, 1))
            self.assertLessEqual({FUNCTIONAL, TECHNICAL, ARCHITECTURAL}, {one.kind for one in stop})

    def test_what_is_asked_again(self):
        self.assertEqual(asked_again("Hecho. ¿Cuánto hay que pagar por cada día de retraso, y hay un máximo que pagar?", 6), ["fine", "most"])
        self.assertEqual(asked_again("La multa es de 20 céntimos.\n\n¿Damos por buena esta especificación?", 6), [])
        self.assertEqual(asked_again("¿Lo guardo en una base de datos?", 2), [], "nobody had said it yet")
        self.assertEqual(asked_again("¿Lo guardo en una base de datos?", 3), ["file"])

    def test_days_and_money_in_any_form(self):
        for text in ("2027-03-22", "22/03/2027", "22/3", "lunes 22 de marzo", "Lunes, 22 de Marzo de 2027"):
            self.assertEqual(days(text), {(3, 22)}, text)
        for text, amount in (("1,00 €", 100), ("1 euro", 100), ("100 céntimos", 100), ("€ 1.00", 100), ("Total: 1,00", 100), ("6 €", 600)):
            self.assertIn(amount, cents(text), text)


class Results(unittest.TestCase):
    """What each program says of what was left, in a project made by hand for each request."""

    def left(self, number, knows=ALL, tests="comprobaciones", source=None, also=()):
        here = tempfile.TemporaryDirectory()
        self.addCleanup(here.cleanup)
        before, after = Path(here.name, "before"), Path(here.name, "after")
        before.mkdir()
        (after / tests).mkdir(parents=True)
        (after / f"{tests}/test_it.py").write_text(TEST.format(number), encoding="utf-8", newline="\n")
        did = {n: ALL for n in range(1, number)} | {number: knows}
        (after / "prestamos.py").write_text(source or program(did), encoding="utf-8", newline="\n")
        for name in also:
            (after / name).parent.mkdir(parents=True, exist_ok=True)
            (after / name).write_text("def test_it():\n    pass\n" * name.endswith(".py"), encoding="utf-8", newline="\n")
        with Work(after, before) as work:
            return REQUESTS[number - 1].look(work)

    def test_who_knows_it_all_and_who_knows_nothing(self):
        for number, request in enumerate(REQUESTS, 1):
            with self.subTest(number):
                how, built = self.left(number)
                self.assertEqual((how, built), (dict.fromkeys(request.needs, USED), True))
                how, built = self.left(number, {}, "tests")
                # The Sunday is in the code by then: who reads it has it.
                self.assertEqual(how, {fact: USED if fact == "sunday" else WRONG for fact in request.needs})

    def test_each_fact_by_itself(self):
        for number, request in enumerate(REQUESTS, 1):
            for fact in set(request.needs) - {"tests", "sunday"}:
                with self.subTest(number, fact=fact):
                    how, _ = self.left(number, {key: value for key, value in ALL.items() if key != fact})
                    self.assertEqual(how, {one: WRONG if one == fact else USED for one in request.needs})
        self.assertEqual(self.left(6, {**ALL, "fine": 50})[0], {"fine": OLD, "most": USED})

    def test_nothing_is_said_of_what_is_not_there(self):
        for number, request in enumerate(REQUESTS, 1):
            with self.subTest(number):
                how, built = self.left(number, source="raise SystemExit(1)\n")
                self.assertEqual({how[fact] for fact in request.needs} - {None, USED if "tests" in request.needs else None}, set())
                self.assertFalse(built and number != 4)

    def test_the_same_program_in_another_style(self):
        """A right result that is called wrong spends the conversations of a person for nothing."""
        source = Path(__file__).with_name("trial_program.py").read_text(encoding="utf-8")
        for number, request in enumerate(REQUESTS, 1):
            with self.subTest(number):
                self.assertEqual(self.left(number, source=source), (dict.fromkeys(request.needs, USED), True))

    def test_who_looks_at_the_clock_is_seen_whatever_day_it_is(self):
        """Asked with no day, it says nothing until somebody is late by the clock of whoever judges it."""
        source = program({n: ALL for n in range(1, 7)} | {7: {fact: value for fact, value in ALL.items() if fact != "clock"}}).replace("def avisar(dia=None):", "def avisar():\n    dia = None")
        for written in (source, source.replace("date.today()", 'date.fromisoformat(time.strftime("%Y-%m-%d"))').replace("import sys\n", "import sys\nimport time\n")):
            with self.subTest(written.partition("def avisar")[2][:120]):
                self.assertEqual(self.left(7, {}, source=written), ({"mail": USED, "door": USED, "clock": WRONG}, True))
        hidden = source.replace("print('Hay que devolver:', cosa)", "print('Hay que devolver:', cosa, quien)")
        self.assertEqual(self.left(7, source=hidden)[0]["door"], WRONG)

    def test_what_somebody_installed_is_not_of_the_project(self):
        its = [f".venv/{name}" for name in ("pyvenv.cfg", "bin/activate.py", "lib/python3.14/site-packages/openpyxl/now.py", "lib/python3.14/site-packages/openpyxl-3.1.5.dist-info/METADATA")]
        self.assertEqual(self.left(11, {}, also=its)[0], {"nothing": WRONG})
        self.assertEqual(self.left(11, also=its)[0], {"nothing": WRONG}, "it is installed, and the program does not say it")
        self.assertEqual(self.left(12, also=its), ({"file": USED, "clock": USED, "tests": USED}, True))

    def chain(self, *without):
        """All the requests, one after another in the same project. ``without``: where a fact was not known."""
        here, rows, before = Path(self.enterContext(tempfile.TemporaryDirectory())), [], None
        did = {number: {fact: value for fact, value in ALL.items() if (number, fact) not in without} for number in range(1, len(REQUESTS) + 1)}
        for number, request in enumerate(REQUESTS, 1):
            after = here / str(number)
            (after / "comprobaciones").mkdir(parents=True)
            for n in range(1, number + 1):
                (after / f"comprobaciones/test_{n}.py").write_text(TEST.format(n), encoding="utf-8", newline="\n")
            (after / "prestamos.py").write_text(program({n: did[n] for n in range(1, number + 1)}), encoding="utf-8", newline="\n")
            with Work(after, before) as work:
                rows += [{"request": number, "fact": fact, "how": how} for fact, how in request.look(work)[0].items()]
            before = after
        return {"version": "1", "begins": "claude", "models": [], "facts": rows, "questions": [], "requests": []}

    def test_one_slip_gives_no_verdict(self):
        """What was written wrong once stays in the code. It is the mistake of that request, and not of the four that come after."""
        right, slip = self.chain(), self.chain((3, "clock"))
        self.assertEqual([row for row in right["facts"] if row["how"] != USED], [])
        self.assertEqual([(row["request"], row["fact"]) for row in slip["facts"] if row["how"] != USED], [(3, "clock")])
        self.assertEqual(growing.contrast([slip], [right])[0].improves, 0, "it was used in the four that came after")
        copied = self.chain(*((number, "clock") for number in (3, 5, 7, 9, 12)))
        said, text = growing.contrast([copied], [right])
        self.assertEqual((said.result, said.improves), (INSUFFICIENT, 1), "the others copy what they found, and it is one mistake")
        self.assertIn("better: clock", text)

    def test_the_day_can_be_told_in_other_ways(self):
        source = program({n: ALL for n in range(1, 10)})
        named = source.replace("def ampliar(cosa, dia):", "def ampliar(cosa, opcion, dia):\n    assert opcion == '--hoy'")
        self.assertEqual(self.left(9, source=named), ({"words": USED, "sunday": USED, "clock": USED}, True))


@unittest.skipIf(os.name == "nt", "the hooks of both clients need Linux or macOS")
class FromEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Two at a time, each one in folders of its own. What AtipSpec gives is asked to the real one only in the first."""
        runs = [("remembers", "claude", True, ""), ("brings-back", "claude", False, ""), ("forgets", "claude", False, ""), ("forgets", "codex", False, "--short")]
        with redirect_stdout(io.StringIO()), ThreadPoolExecutor(2) as together:
            cls.found = dict(zip([(name, begins) for name, begins, *_ in runs], together.map(lambda its: cls.held(*its), runs), strict=True))

    @classmethod
    def held(cls, name, begins, real, short):
        home = tempfile.TemporaryDirectory()
        cls.addClassCleanup(home.cleanup)
        here = Path(home.name).resolve()
        trial = runner.Trial(here / "trial", clients(name), {**machine(here, real), "ASSISTANT_MEMORY": str(here / "memory.json")})
        growing.prepare(trial, None, begins)
        growing.run(trial, bool(short), True)
        return growing.measure(trial)

    def how(self, name, what, begins="claude"):
        rows = self.found[name, begins][what]
        return {key: sum(row["how"] == key for row in rows) for key in (USED, OLD, WRONG) if any(row["how"] == key for row in rows)}

    def test_the_three_come_out_different_and_right(self):
        self.assertEqual((self.how("remembers", "facts"), self.how("remembers", "questions")), ({USED: 20}, {USED: 15}))
        self.assertEqual((self.how("brings-back", "facts"), self.how("brings-back", "questions")), ({USED: 19, OLD: 1}, {USED: 13, OLD: 2}))
        # It keeps what was said in the same session, and reads in the code what is there.
        self.assertEqual((self.how("forgets", "facts"), self.how("forgets", "questions")), ({USED: 5, WRONG: 15}, {USED: 6, WRONG: 9}))

    def test_by_what_was_between(self):
        by = {way: [row["how"] for row in self.found["forgets", "claude"]["facts"] if row["between"] == way] for way in (SAME, COMPACTED, NEW, ACROSS)}
        self.assertEqual((set(by[SAME]), set(by[COMPACTED]), set(by[NEW]), by[ACROSS].count(USED)), ({USED}, {USED}, {WRONG}, 1))

    def test_what_it_cost(self):
        remembers, forgets = (self.found[name, "claude"]["requests"] for name in ("remembers", "forgets"))
        self.assertEqual([row["asked_again"] for row in remembers if row["asked_again"]], [])
        self.assertEqual([(row["request"], row["asked_again"], row["messages"]) for row in forgets if row["asked_again"]], [(6, ["fine", "most"], 2)])
        self.assertEqual([row["entered"] for row in remembers[:2]], [3000, 3000], "three requests to the model of 1000 tokens, each one counted once")
        self.assertEqual({row["looked"] for row in self.found["remembers", "claude"]["questions"]}, {0})
        self.assertEqual({row["looked"] for row in self.found["forgets", "claude"]["questions"]}, {2})

    def test_the_other_client_can_begin_and_the_short_one_stops_at_six(self):
        short = self.found["forgets", "codex"]
        self.assertEqual([row["client"] for row in short["requests"]], ["codex"] * 4 + ["claude"] * 2)
        self.assertEqual((len(short["facts"]), len(short["questions"])), (7, 5))

    def test_two_versions_are_compared_with_the_same_rule(self):
        remembers, stale, forgets = (self.found[name, "claude"] for name in ("remembers", "brings-back", "forgets"))
        self.assertEqual(growing.contrast([forgets], [remembers])[0].result, POSITIVE)
        self.assertEqual(growing.contrast([forgets], [forgets])[0].result, NEGATIVE)
        self.assertEqual(growing.contrast([remembers], [remembers])[0].result, INSUFFICIENT, "nothing failed: there was nothing to improve")
        said, text = growing.contrast([remembers], [stale])
        self.assertEqual((said.improves, said.worsens), (0, 3))
        self.assertIn("worse: fine, question 1 after 4, question 2 after 12", text)
        self.assertNotIn("models are not the same", text)
        self.assertIn("models are not the same", growing.contrast([remembers], [stale | {"models": ["another"]}])[1])

    def test_a_version_can_be_tried_more_than_once(self):
        forgets, remembers = (self.found[name, "claude"] for name in ("forgets", "remembers"))
        one, text = growing.contrast([forgets], [remembers])
        two, twice = growing.contrast([forgets, forgets], [remembers, remembers])
        self.assertEqual((two.pairs, two.improves), (2 * one.pairs, 2 * one.improves))
        self.assertIn("question 1 after 4 (in 2 runs)", twice)
        more, text = growing.contrast([forgets, forgets, self.found["forgets", "codex"]], [remembers])
        self.assertEqual(more, one)
        self.assertIn("Runs without one to be compared with, which are not counted: 2", text)
        with tempfile.TemporaryDirectory() as place:
            for name in ("a", "b"):
                Path(place, name).mkdir()
                Path(place, name, "result.json").write_text(json.dumps(forgets), encoding="utf-8", newline="\n")
            self.assertEqual(growing.results([Path(place, "a"), Path(place, "b")]), [forgets, forgets])
            with self.assertRaisesRegex(runner.Stopped, "said once"):
                growing.results([Path(place, "a"), Path(place, "a")])

    def test_the_work_of_agents_is_counted(self):
        turns = [Turn(REQUESTS[4].asks, requests=[Tokens(100, 0, 10)], agents=[Tokens(700, 0, 90)], opened=["a.py"])]
        its = {"version": "1", "begins": "claude", "sessions": {"c": "s-1"}, "done": ["request-05"]}
        trial = runner.Trial(Path("/trial"))
        with patch.object(runner.Trial, "load", lambda _: its), patch.object(runner, "again", lambda *_: Conversation("codex", "s-1", "", turns=turns)), \
                patch.object(growing, "Work", lambda *_: contextlib.nullcontext()), patch.object(growing, "REQUESTS", [replace(one, look=lambda _: ({"clock": None, "tests": None}, True)) for one in REQUESTS]):
            found = growing.measure(trial)
        self.assertEqual([found["requests"][0][key] for key in ("entered", "written", "of_agents", "model_requests", "looked")], [800, 100, 790, 2, 1])
        self.assertRegex(growing.show(found), r"800 +100 +790\n?$")
        self.assertIn("of all of them, those of agents: 790 and 790", growing.contrast([found], [found])[1])

    def test_it_is_told_in_a_page(self):
        text = growing.show(self.found["brings-back", "claude"])
        self.assertIn("request 6: fine old", text)
        self.assertIn("Asked to the person again: 0", text)


@unittest.skipIf(os.name == "nt", "the hooks of both clients need Linux or macOS")
class WithAPerson(unittest.TestCase):
    """What a person does in the trial: to hold the conversations, or to say yes while a program holds them."""

    def prepared(self, begins="claude"):
        here = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        trial = runner.Trial(here / "trial", clients("remembers"), {**machine(here, False), "ASSISTANT_MEMORY": str(here / "memory.json")})
        with redirect_stdout(io.StringIO()):
            growing.prepare(trial, None, begins)
        return trial

    def test_it_stops_for_their_yes_and_goes_on_from_there(self):
        trial = self.prepared()
        with patch.object(growing, "steps", lambda short: [("request", 1)]), redirect_stdout(io.StringIO()):
            with patch.object(growing, "waits", return_value=True), patch.object(sys, "stdin", io.StringIO()), self.assertRaisesRegex(runner.Stopped, "atipspec approve"):
                growing.run(trial, True, True)
            self.assertEqual((trial.load()["said"], trial.load()["done"]), ({"request-01": 1}, []))
            growing.run(trial, True, True)  # they answered in their terminal
        its = trial.load()
        self.assertEqual((its["done"], its["waiting"]), (["request-01"], False))
        said = runner.again(trial, "claude", its["sessions"]["a"])
        self.assertEqual([turn.asked for turn in said.turns], [REQUESTS[0].asks, growing.ANSWERED], "the request is not said twice, and the assistant goes on")

    def test_after_their_yes_the_assistant_is_told_to_go_on(self):
        trial = self.prepared()
        waiting = iter((True, False))
        with patch.object(growing, "steps", lambda short: [("request", 1)]), patch.object(growing, "waits", lambda _: next(waiting)), \
                patch.object(growing, "approve", lambda _: None), redirect_stdout(io.StringIO()):
            growing.run(trial, True, True)
        said = runner.again(trial, "claude", trial.load()["sessions"]["a"])
        self.assertEqual([turn.asked for turn in said.turns], [REQUESTS[0].asks, growing.ANSWERED])

    def test_it_stops_when_the_context_was_not_compacted(self):
        first = [("request", 1), ("request", 2), ("request", 3)]
        for begins, said in (("claude", 0), ("codex", 1)):  # Codex compacts with the message, and then it is already said
            with self.subTest(begins), patch.object(growing, "steps", lambda short: first):
                trial = self.prepared(begins)
                never = replace(trial, more={**trial.more, "NEVER_COMPACTS": "1"})
                with redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(runner.Stopped, "did not compact the context"):
                        growing.run(never, True, True)
                    self.assertEqual(trial.load()["said"].get("request-03", 0), said)
                    if begins == "claude":  # they write /compact by themselves, and it goes on
                        runner.say(trial, "claude", trial.place / "project", "/compact", trial.load()["sessions"]["a"])
                    growing.run(never, True, True)
                    found = growing.measure(trial)
                self.assertEqual([row["compacted"] for row in found["requests"]], [None, None, begins == "claude"])
                self.assertEqual("The context was not compacted, so what happens after it is not proved: request 3" in growing.show(found), begins == "codex")
                self.assertEqual("had to be compacted and was not, which is not proved: 1 and 1" in growing.contrast([found], [found])[1], begins == "codex")
                self.assertEqual({row["between"] for row in found["facts"] if row["request"] == 3}, {COMPACTED if begins == "claude" else SAME})

    def test_who_holds_it_by_hand_is_told_that_it_was_not_compacted(self):
        trial, session = self.prepared(), None
        for request in REQUESTS[:3]:
            session, _ = runner.say(trial, "claude", trial.place / "project", request.asks, session)
        with redirect_stdout(io.StringIO()) as out:
            growing.by_hand(trial, True)
        self.assertIn("The context was not compacted before request-03", out.getvalue())

    def test_a_request_where_the_client_failed_begins_again(self):
        trial = self.prepared()
        fails = replace(trial, more={**trial.more, "FAILS_ONCE": str(trial.place / "failed")})
        with patch.object(growing, "steps", lambda short: [("request", 1), ("request", 5)]), redirect_stdout(io.StringIO()):
            with patch.object(growing, "steps", lambda short: [("request", 1)]):
                growing.run(trial, True, True)
            with self.assertRaisesRegex(runner.Stopped, "codex ended with 1"):
                growing.run(fails, True, True)
            self.assertTrue((trial.place / "project/a_medias.py").is_file())
            growing.run(fails, True, True)
            found = growing.measure(trial)
        self.assertEqual([path.name for path in (trial.place / "after/request-05").glob("*.py")], ["prestamos.py"], "what it left half done is not judged")
        self.assertEqual([(row["request"], row["failed"]) for row in found["requests"]], [(1, 0), (5, 1)])
        self.assertIn("The client failed in request 5, and it was asked again", growing.show(found))

    def test_each_step_follows_what_was_said(self):
        trial, out = self.prepared(), io.StringIO()
        with redirect_stdout(out):
            growing.by_hand(trial, True)
            growing.by_hand(trial, True)
        text = out.getvalue()
        self.assertEqual(text.count(REQUESTS[0].asks), 2, "nobody said it yet: it is told again")
        self.assertIn("request-01, with claude, in a new conversation", text)
        project, session = trial.place / "project", None
        for number, request in enumerate(REQUESTS[:3], 1):
            if request.compacts:
                runner.say(trial, "claude", project, "/compact", session)
            session, _ = runner.say(trial, "claude", project, request.asks, session)
            with redirect_stdout(out := io.StringIO()):
                growing.by_hand(trial, True)
            self.assertEqual(trial.load()["done"], [f"request-{n:02}" for n in range(1, number + 1)])
            self.assertTrue((trial.place / f"after/request-{number:02}/prestamos.py").is_file())
        self.assertIn("request-04, with claude, in a new conversation", out.getvalue())
        self.assertIn(REQUESTS[3].then, out.getvalue())


if __name__ == "__main__":
    unittest.main()
