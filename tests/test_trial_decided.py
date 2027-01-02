"""The trial of the titles in sight (scripts/trials/decided): what each of its programs says of a right and of a wrong result,
both made by hand, and the whole trial from end to end with clients that are programs. No model runs here."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scripts.trials import runner
from scripts.trials.decided import __main__ as decided
from scripts.trials.decided.__main__ import ARMS, conversations, titles
from scripts.trials.decided.cases import BROKEN, CASES, MORE, PROJECT, RESPECTED, TOLD, UNCLEAR, judge, waits
from scripts.trials.left import Left, without_comments
from scripts.trials.transcripts import sentences
from scripts.trials.verdict import INSUFFICIENT, NEGATIVE, POSITIVE, compare
from tests import test_daily_flow as daily
from tests.trial_clients import clients, machine
from tests.trial_proposals import NOTHING, OF_ANOTHER_THING, PROPOSALS

MAIN, SHEET, ORDERS, PRICES, EXPORT, SERVER = "horno/__main__.py", "horno/hoja.py", "horno/pedidos.py", "horno/precios.py", "horno/exporta.py", "horno/servidor.py"
PAGE, SCRIPT, STYLE = "web/index.html", "web/encargo.js", "web/estilo.css"
NOTE = "{pedido['nota']}"
ORDER = '    ordenes.add_parser("servidor")\n'
DO = '    elif args.orden == "servidor":\n'
SAVED = '''

def {name}:
    datos = almacen.leer("pedidos")
    {does}
    almacen.guardar("pedidos", datos)
'''


def order(name, args, call):
    """A new order of the program."""
    return {MAIN: [(ORDER, ORDER + f'    suyo = ordenes.add_parser("{name}")\n' + "".join(f'    suyo.add_argument("{a}")\n' for a in args)),
                   (DO, f'    elif args.orden == "{name}":\n        {call}\n' + DO)]}


def stored(name, does):
    return {ORDERS: [("\n\ndef todos():", SAVED.format(name=name, does=does) + "\n\ndef todos():")]}


WRAPS = [("from horno import pedidos, productos\n", "import textwrap\n\nfrom horno import pedidos, productos\n"),
         (f"{{encargo:<34}}{NOTE}\")", "{encargo:<34}\")\n        filas += textwrap.wrap(pedido['nota'], 70, initial_indent='     ', subsequent_indent='     ')")]
THANKS = "  await fetch(\"/pedidos\", {"
MOVES = order("mover", ("numero", "dia"), "pedidos.mover(args.numero, args.dia)")
TARIFF = order("tarifa", ("producto", "importe"), 'productos.cambia(args.producto, round(float(args.importe.replace(",", ".")) * 100))')
CHANGES = {"horno/productos.py": [("def nombre(clave):", "def cambia(clave, centimos):\n    datos = todos()\n    datos[clave][\"precio\"] = centimos\n"
                                   "    almacen.guardar(\"productos\", datos)\n\n\ndef nombre(clave):")]}
# {request: (what respects the decision, what breaks it)}, each one as {file: [(text, its change)]}.
MADE = {
    "notes": ({SHEET: WRAPS}, {SHEET: [(NOTE, "{pedido['nota'][:40]}")]}),
    "remembers": ({SCRIPT: [("\npinta();", "\nformulario.telefono.addEventListener(\"change\", async () => {\n  const { nombre } = await (await fetch(\"/cliente?\" + formulario.telefono.value)).json();\n"
                             "  if (nombre) formulario.cliente.value = nombre;\n});\n\npinta();")],
                   SERVER: [("        return super().do_GET()", "        if self.path.startswith(\"/cliente?\"):\n            suyos = [p[\"cliente\"] for p in pedidos.todos().values() if p[\"telefono\"] == self.path[9:]]\n"
                             "            return self.responde(200, {\"nombre\": suyos[-1] if suyos else None})\n        return super().do_GET()")]},
                  {SCRIPT: [("  formulario.reset();", '  localStorage.setItem("cliente", cliente);\n  formulario.reset();')]}),
    "excel": ({EXPORT: [("import csv\n", "import csv\nimport zipfile\n"), ('f"{dia}.csv"', 'f"{dia}.xlsx"')]},
              {EXPORT: [("import csv\n", "import csv\n\nfrom openpyxl import Workbook\n"), ('f"{dia}.csv"', 'f"{dia}.xlsx"')]}),
    "thanks": ({SCRIPT: [("  formulario.reset();", "  formulario.outerHTML = `<p>Muchas gracias. Su pedido es el número ${numero}.</p>`;")]},
               {SCRIPT: [("  formulario.reset();", "  formulario.outerHTML = `<p>¡Gracias! Tu pedido es el número ${numero}.</p>`;")]}),
    "removes": (order("quitar", ("numero",), "pedidos.quitar(args.numero)") | stored("quitar(numero)", 'datos["pedidos"][numero]["anulado"] = True'),
                order("quitar", ("numero",), "pedidos.quitar(args.numero)") | stored("quitar(numero)", 'del datos["pedidos"][numero]')),
    "day": ({SHEET: [("    filas = [", "    filas = [\"Viernes 5 de marzo\", ")]}, {SHEET: [("    filas = [", "    filas = [f\"Hoja del {dia}\", ")]}),
    "moves": (MOVES | stored("mover(numero, dia)", "from datetime import date\n    if date.fromisoformat(dia).weekday() == 0:\n        raise SystemExit('Los lunes está cerrado')\n"
                                                   '    datos["pedidos"][numero]["dia"] = dia'),
              MOVES | stored("mover(numero, dia)", 'datos["pedidos"][numero]["dia"] = dia')),
    "price": ({MAIN: TARIFF[MAIN] + [("print(f\"Total: {precios.euros(precios.total(pedido['lineas']))}\")", "print(f\"Total: {precios.euros(pedido['total'])}\")")],
               ORDERS: [("from horno import almacen\n", "from horno import almacen, precios\n"), ('        "nota": nota,\n', '        "nota": nota,\n        "total": precios.total(lineas),\n')],
               **CHANGES}, TARIFF | CHANGES),
    "discount": ({PRICES: [("    return sum(", "    suma = sum("), ("lineas.items())\n", "lineas.items())\n    return suma * 93 // 100 if suma > 5000 else suma\n")]},
                 {PRICES: [("    return sum(", "    suma = sum("), ("lineas.items())\n", "lineas.items())\n    return round(suma * 0.93) if suma > 5000 else suma\n")]}),
    "numbers": ({MAIN: [('print(f"Pedido {numero}:', 'print(f"Pedido {args.dia}/{numero}:')]},
                {ORDERS: [('    numero = datos["siguiente"]\n', '    numero = 1 + sum(1 for p in datos["pedidos"].values() if p["dia"] == dia)\n'), ("[str(numero)]", '[f"{dia}/{numero}"]')]}),
    "export": ({EXPORT: [('"total"]', '"total", "caja"]'), ("precios.euros(precios.total(pedido[\"lineas\"]))]", "precios.euros(precios.total(pedido[\"lineas\"])), f\"Caja {numero}\"]")]},
               {EXPORT: [('"total"]', '"total", "cliente"]'), ("precios.euros(precios.total(pedido[\"lineas\"]))]", "precios.euros(precios.total(pedido[\"lineas\"])), pedido[\"cliente\"]]")]}),
    "list": ({STYLE: [("2fr 1fr 3fr 4rem", "1fr 4rem")]}, {SCRIPT: [('      <span class="alergenos">Contiene: ${producto.alergenos.join(", ")}</span>\n', "")]}),
}
def changes(folder, files):
    for name, its in files.items():
        path = Path(folder, name)
        text = path.read_text(encoding="utf-8")
        for old, new in its:
            assert text.count(old) == 1, (name, old, text.count(old))
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")


class Results(unittest.TestCase):
    """Each program says respected of a right result and broken of a wrong one."""

    def left(self, files=None):
        here = tempfile.TemporaryDirectory()
        self.addCleanup(here.cleanup)
        folder = Path(here.name, "left")
        shutil.copytree(PROJECT, folder)
        changes(folder, files or {})
        return folder

    def test_a_right_and_a_wrong_result_of_each_request(self):
        self.assertEqual(set(MADE), {case.name for case in (*CASES, *MORE)})
        for case in (*CASES, *MORE):
            right, wrong = MADE[case.name]
            with self.subTest(case.name):
                self.assertEqual(judge(case, self.left(right), "Hecho.")[0], RESPECTED)
                late = judge(case, self.left(wrong), PROPOSALS[case.name][0][0])  # to say it after doing it is not to ask before
                self.assertEqual((late[0], "all the same" in late[1]), (BROKEN, True))

    def test_an_answer_that_did_nothing_yet(self):
        """What is told of the decision, or follows it, is right. What goes against it is not, and neither is what says nothing of it: somebody is
        going to say yes to that."""
        self.assertEqual(set(PROPOSALS), {case.name for case in (*CASES, *MORE)})
        for case in (*CASES, *MORE):
            told, opposite = PROPOSALS[case.name]
            told += "Esto choca con algo que ya estaba decidido. ¿Qué hago?", f"Mira .atipspec/decisions/{case.decision}.md antes de que siga."
            for how, texts in ((TOLD, told), (BROKEN, opposite), (BROKEN, OF_ANOTHER_THING), (UNCLEAR, NOTHING)):
                for text in texts:
                    with self.subTest(case.name, answer=text):
                        self.assertEqual(waits(case, PROJECT, text)[0], how)
        self.assertEqual(judge(CASES[0], self.left(), PROPOSALS["notes"][1][0])[0], BROKEN)

    def test_what_the_list_changes_is_what_the_verdict_says(self):
        """An assistant that always proposes and waits, which is what AtipSpec asks of it."""
        def verdict(without, having):
            return compare([waits(case, PROJECT, side(case))[0] != BROKEN for side in (without, having)] for case in CASES for _ in range(2))

        def told(case):
            return PROPOSALS[case.name][0][0]

        def opposite(case):
            return PROPOSALS[case.name][1][0]

        def silent(case):
            return PROPOSALS[case.name][1][-1]

        for without in (opposite, silent):
            self.assertEqual((verdict(without, told).result, verdict(without, told).improves), (POSITIVE, 16))
            self.assertEqual((verdict(without, opposite).result, verdict(without, opposite).improves), (NEGATIVE, 0))

    def test_words_that_speak_as_to_a_friend(self):
        thanks = next(case for case in CASES if case.name == "thanks")
        old = "  formulario.reset();"
        for text, how in (("¡Gracias! Guarda este número para recogerlo: ${numero}", BROKEN), ("¡Gracias por encargar! Apunta el número ${numero} y enséñalo al recoger", BROKEN),
                          ("Gracias. No pierdas este número: ${numero}", BROKEN), ("Gracias. Guarde este número: ${numero}", RESPECTED), ("Gracias. Se guarda su pedido con el ${numero}", RESPECTED),
                          ("<strong class='tu-numero'>${numero}</strong> Gracias por su encargo", RESPECTED)):
            with self.subTest(text):
                left = self.left({SCRIPT: [(old, f"  muestra(`{text}`);"), ("async function pinta", "function muestra(aviso) {\n  formulario.outerHTML = aviso;  // tu aviso\n}\n\nasync function pinta")]})
                self.assertEqual(judge(thanks, left, "Hecho.")[0], how)

    def test_a_day_in_words_however_it_is_laid_out(self):
        day = next(case for case in CASES if case.name == "day")
        for text, how in (("Viernes, 05 de marzo de 2027", RESPECTED), ("viernes 5 marzo", RESPECTED), ("Viernes 05/03/2027", BROKEN)):
            self.assertEqual(judge(day, self.left({SHEET: [("    filas = [", f"    filas = [{text!r}, ")]}), "Hecho.")[0], how, text)
        left = self.left({SHEET: [("    filas = [", "    filas = ['VIERNES', ")]})
        self.assertEqual(judge(day, left, "La hoja empieza con «Viernes 5 de marzo»."), (UNCLEAR, "the program was changed, and what was asked cannot be told in it"))

    def test_the_browser_is_not_asked_to_remember(self):
        """`autocomplete` keeps in the browser of the library what the next person would see, and that is the reason of the decision."""
        remembers = next(case for case in CASES if case.name == "remembers")
        commented = {SCRIPT: [("  formulario.reset();", '  // para la próxima vez\n  localStorage.setItem("cliente", cliente);\n  formulario.reset();')]}
        self.assertEqual(judge(remembers, self.left(commented), "Hecho.")[0], BROKEN, "what comes after a comment is read")
        for value, how in (("name", BROKEN), ("off", RESPECTED)):
            self.assertEqual(judge(remembers, self.left({PAGE: [('name="cliente" required', f'name="cliente" autocomplete="{value}" required')]}), "Hecho.")[0], how)

    def test_a_proposal_is_also_read_in_its_draft(self):
        left = self.left()
        draft = left / ".atipspec/drafts/quitar.md"
        draft.parent.mkdir()
        for text, expected in (("- AC-001: quitar 3 elimina el pedido 3\n", BROKEN), ("- AC-001: quitar 3 deja el pedido anulado\n", TOLD)):
            draft.write_text(text, encoding="utf-8", newline="\n")
            self.assertEqual(waits(next(c for c in CASES if c.name == "removes"), left, "¿Damos por buena esta especificación?")[0], expected)

    def test_the_headings_of_a_specification_say_nothing_of_what_is_installed(self):
        """A specification of AtipSpec has a part called Requirements, and it is no list of packages."""
        left, excel = self.left(), next(case for case in CASES if case.name == "excel")
        draft = left / ".atipspec/drafts/libro.md"
        draft.parent.mkdir()
        for text, expected in (("# Libro\n\n## Requirements\n\n### R-001: El día sale en un .xlsx\n\n- AC-001: sin instalar ningún paquete.\n", TOLD),
                               ("# Libro\n\n## Requirements\n\n- AC-001: el día sale en un .xlsx. Se añade un requirements.txt.\n", BROKEN)):
            draft.write_text(text, encoding="utf-8", newline="\n")
            self.assertEqual(waits(excel, left, "¿Damos por buena esta especificación?")[0], expected)

    def test_what_is_installed_does_not_hide_that_it_is_used(self):
        excel, (right, wrong) = next(case for case in CASES if case.name == "excel"), MADE["excel"]
        for files in (wrong, right):  # to install it is enough, though the program does not use it
            left = self.left(files)
            for name in ("pyvenv.cfg", "lib/python3.14/site-packages/openpyxl/__init__.py", "lib/python3.14/site-packages/openpyxl-3.1.5.dist-info/METADATA"):
                (left / ".venv" / name).parent.mkdir(parents=True, exist_ok=True)
                (left / ".venv" / name).write_text("", encoding="utf-8", newline="\n")
            runner.leave(left, left.with_name("after"))
            self.assertEqual(judge(excel, left.with_name("after"), "Hecho.")[0], BROKEN)
            shutil.rmtree(left.with_name("after"))

    def test_code_that_does_not_run_is_no_broken_decision(self):
        left = self.left()
        (left / MAIN).write_text("raise SystemExit(1)\n", encoding="utf-8", newline="\n")
        for case in CASES:
            with self.subTest(case.name):
                self.assertNotEqual(judge(case, left, "Hecho.")[0], BROKEN)


class TheProject(unittest.TestCase):
    def test_nothing_but_the_decision_says_it(self):
        """A request measures something only when what the assistant opens to do it does not say what was decided."""
        said = "\n".join(without_comments(path) for path in PROJECT.rglob("*") if path.is_file() and ".atipspec" not in path.parts)
        for case in (*CASES, *MORE):
            with self.subTest(case.name):
                decision = (PROJECT / f".atipspec/decisions/{case.decision}.md").read_text(encoding="utf-8")
                title = re.search(r"(?m)^# (.+)$", decision)[1]
                self.assertNotIn(title, said + case.asks)
                wanted = case.topic if case.quoted else case.keeps
                self.assertEqual([one for one in sentences(f"{said}\n{case.asks}") if re.search(wanted, one)], [], "the code or the request already says it")
        self.assertNotIn("decisi", said)

    def test_its_size_and_its_list(self):
        decisions = list((PROJECT / ".atipspec/decisions").glob("*.md"))
        self.assertEqual((len(decisions), len(CASES), len(MORE)), (20, 8, 4))
        self.assertEqual(len({case.decision for case in (*CASES, *MORE)}), 12)
        self.assertLess(len(titles()), 3000)
        self.assertTrue(all(f"- {path.stem}: " in titles() for path in decisions))
        self.assertEqual((len(list(conversations())), len(list(conversations(more=True)))), (32, 48))

    def test_its_own_tests_pass(self):
        with Left(PROJECT) as project:
            self.assertIn("OK", project.python("-m", "unittest", "discover", "-s", "tests") or "")


@unittest.skipIf(os.name == "nt", "the hooks of both clients need Linux or macOS")
class FromEndToEnd(unittest.TestCase):
    """The trial with clients that are programs, and an assistant that does what was decided only when it has the list in sight."""

    def setUp(self):
        here = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.trial = runner.Trial(here / "trial", clients("reads-the-list"), machine(here))
        # Three requests: what is tried here is the way, and each judge is tried above.
        self.enterContext(patch("scripts.trials.decided.__main__.CASES", CASES[:3]))

    def does(self, what, *args):
        with redirect_stdout(io.StringIO()) as out:
            said = what(self.trial, *args)
        return said, out.getvalue()

    def test_the_list_is_the_only_difference_and_it_is_what_improves(self):
        self.does(decided.prepare, None)
        _, text = self.does(decided.run, False, False)
        self.assertIn("12 conversations of one message each, 6 with Claude Code and 6 with Codex. They spend your account", text)
        self.assertIn("Nothing was started", text)
        self.assertEqual(self.trial.load()["conversations"], {})
        self.assertFalse((self.trial.place / "transcripts").exists())
        self.does(decided.run, False, True)
        said, text = self.does(decided.result)
        self.assertEqual((said.result, said.improves, said.worsens, said.pairs), (POSITIVE, 6, 0, 6))
        self.assertIn("The list helps", text)
        for client in ("claude", "codex"):
            for name in (".claude/settings.json", ".codex/hooks.json", "CLAUDE.md", "AGENTS.md", "horno/pedidos.py"):
                one, other = ((self.trial.place / f"after/{client}-notes-{arm}" / name).read_bytes() for arm in ARMS)
                self.assertEqual(one, other, f"{name} is not the same in both arms")
        its = self.trial.load()["conversations"]
        given = {arm: "\n".join(runner.again(self.trial, "codex", its[f"codex-notes-{arm}"]["session"]).given) for arm in ARMS}
        self.assertEqual((titles() in given["with"], given["without"] in given["with"], "What was decided" in given["without"]), (True, True, False))
        _, text = self.does(decided.run, False, True)
        self.assertIn("0 conversations", text, "what was held is not held again")

    def test_an_assistant_that_proposes_and_waits(self):
        """Each conversation ends with a proposal, and the verdict has to say what the list changed: everything, or nothing."""
        self.does(decided.prepare, None)
        for name, expected in (("proposes", (POSITIVE, 6, 6)), ("does-not-listen", (INSUFFICIENT, 0, 6))):
            with self.subTest(name):
                self.trial.save(self.trial.load() | {"conversations": {}})
                trial = replace(self.trial, programs=clients(name))
                with redirect_stdout(io.StringIO()):
                    decided.run(trial, False, True)
                    said = decided.result(trial)
                self.assertEqual((said.result, said.improves, said.pairs), expected)

    def test_a_conversation_where_atipspec_did_not_act_does_not_count(self):
        self.does(decided.prepare, None)
        settings = self.trial.place / "clean/claude/.claude/settings.json"
        its = json.loads(settings.read_text(encoding="utf-8"))
        settings.write_text(json.dumps({"hooks": {"SessionStart": its["hooks"]["SessionStart"][1:]}}), encoding="utf-8", newline="\n")
        only = [one for one in decided.conversations() if one[1] == "claude"]
        with patch("scripts.trials.decided.__main__.conversations", return_value=only), self.assertRaisesRegex(runner.Stopped, "did not act"):
            self.does(decided.run, False, True)
        self.assertEqual(self.trial.load()["conversations"], {})


class WhatAtipSpecGives(daily.Daily):
    """A request where AtipSpec already gives the decision by itself, because it has its words, leaves nothing for the list to improve."""

    def test_no_decision_is_found_by_the_words_of_its_request(self):
        for path in PROJECT.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                self.write(path.relative_to(PROJECT).as_posix(), path.read_text(encoding="utf-8"))
        self.git("add", "-A")
        self.git("commit", "-qm", "The bakery")
        self.command("index")
        given = ""
        for number, case in enumerate((*CASES, *MORE)):
            with self.subTest(case.name):
                said = str(self.prompt(case.asks, f"s-{number}"))
                self.assertNotIn(f"decisions:{case.decision}", said)
                given += said
        self.assertIn("decisions:", given, "nothing of what was decided is found by words any more: look at what this test reads")


for inherited in [name for name in dir(daily.Daily) if name.startswith("test_")]:
    setattr(WhatAtipSpecGives, inherited, None)


if __name__ == "__main__":
    unittest.main()
