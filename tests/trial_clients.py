"""Claude Code and Codex as programs, to try the trials of scripts/trials without any model: they take the same order, run the
hooks that AtipSpec put in the project when a session starts and when somebody writes, and keep their file of the session as each
one does. What answers is an assistant made by hand, and each one behaves in a way that is known before.

    python tests/trial_clients.py CLIENT ASSISTANT [the arguments of the client]
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def clients(assistant):
    """How a trial starts both of them with this assistant."""
    return {client: [sys.executable, "-B", str(Path(__file__).resolve()), client, assistant] for client in ("claude", "codex")}


def machine(folder, real=True):
    """What a trial needs of a machine, in a folder of its own: the programs on PATH and the homes of both clients. What AtipSpec gives is
    asked to the AtipSpec of this repository when it is ``real``, and else it is always the same, which is faster."""
    tools = folder / "tools"
    tools.mkdir()
    ours = f'PYTHONPATH="{ROOT}" exec "{sys.executable}" -B -m atipspec "$@"'
    same = """case "$1" in\nhook) cat > /dev/null; echo '{"hookSpecificOutput": {"additionalContext": "AtipSpec"}}' ;;\ntasks) echo '[]' ;;\n*) """ + ours + " ;;\nesac"
    for name, does in (("atipspec", ours if real else same), ("claude", 'echo "2.1.358 (Claude Code)"'), ("codex", 'echo "codex-cli 0.180.0"')):
        (tools / name).write_text(f"#!/bin/sh\n{does}\n", encoding="utf-8", newline="\n")
        (tools / name).chmod(0o755)
    return {"HOME": str(folder), "PATH": os.pathsep.join([str(tools), os.environ["PATH"]]), "CLAUDE_CONFIG_DIR": str(folder / "claude"), "CODEX_HOME": str(folder / "codex")}


class Answer:
    """What an assistant did with a message."""

    def __init__(self, said, opened=(), edited=()):
        self.said, self.opened, self.edited = said, list(opened), list(edited)


# --- The files of a session ---------------------------------------------------

class Claude:
    hooks = ".claude/settings.json"

    def __init__(self, session, folder):
        self.session, self.folder = session, folder
        place = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(folder))
        self.file = place / f"{session}.jsonl"
        self.new = not self.file.exists()
        place.mkdir(parents=True, exist_ok=True)

    def row(self, **more):
        its = {"isSidechain": False, "uuid": str(uuid4()), "timestamp": datetime.now(UTC).isoformat(), "entrypoint": "sdk-cli", "cwd": str(self.folder),
               "sessionId": self.session, "version": "2.1.358", **more}
        with self.file.open("a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps(its, ensure_ascii=False, separators=(",", ":")) + "\n")

    def given(self, event, text):
        self.row(type="attachment", attachment={"type": "hook_additional_context", "hookEvent": event, "content": [text]})

    def asked(self, text, turn):
        self.row(type="user", promptId=turn, turnOrigin="human", message={"role": "user", "content": text})

    def answers(self, answer, turn):
        def says(content, message, last=False):  # an answer of the model with two parts is two rows, and both have all its tokens
            for part in content:
                self.row(type="assistant", message={"id": message, "role": "assistant", "model": "by-hand", "content": [part], "stop_reason": "end_turn" if last else "tool_use", "usage": {
                    "input_tokens": 10, "cache_creation_input_tokens": 90, "cache_read_input_tokens": 900, "output_tokens": 50}})

        for name in answer.opened:
            use = str(uuid4())
            says([{"type": "thinking", "thinking": ""}, {"type": "tool_use", "id": use, "name": "Read", "input": {"file_path": str(self.folder / name)}}], str(uuid4()))
            self.row(type="user", promptId=turn, message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": use, "content": "", "is_error": False}]})
        for name in answer.edited:
            says([{"type": "tool_use", "id": str(uuid4()), "name": "Write", "input": {"file_path": str(self.folder / name), "content": ""}}], str(uuid4()))
        says([{"type": "text", "text": answer.said}], str(uuid4()), last=True)

    def compacts(self):
        self.row(type="system", subtype="compact_boundary", content="", compactMetadata={"trigger": "manual", "preTokens": 1000})
        self.row(type="user", promptId=str(uuid4()), turnOrigin="host_synthetic", isCompactSummary=True, message={"role": "user", "content": "What was said, in short"})


class Codex:
    hooks = ".codex/hooks.json"

    def __init__(self, session, folder):
        self.session, self.folder = session, folder
        place = Path(os.environ["CODEX_HOME"]) / "sessions/2027/01/02"
        place.mkdir(parents=True, exist_ok=True)
        self.file = place / f"rollout-2027-01-02T10-00-00-{session}.jsonl"
        self.new = not self.file.exists()
        if self.new:
            self.row("session_meta", id=session, cwd=str(folder), originator="codex_exec", cli_version="0.180.0", source="exec", thread_source="user")

    def row(self, kind, **payload):
        with self.file.open("a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps({"timestamp": datetime.now(UTC).isoformat(), "type": kind, "payload": payload}, ensure_ascii=False) + "\n")

    def message(self, role, text, kind):
        self.row("response_item", type="message", role=role, content=[{"type": "output_text" if role == "assistant" else "input_text", "text": text}],
                 internal_chat_message_metadata_passthrough={"content_item_kinds": [kind]})

    def given(self, event, text):
        self.message("developer", text, "hooks.additional_context")

    def asked(self, text, turn):
        self.row("event_msg", type="task_started", turn_id=turn)
        self.row("turn_context", turn_id=turn, cwd=str(self.folder), model="by-hand")
        self.message("user", "<environment_context></environment_context>", "environments.environment_context")
        self.message("user", text, "user.text")

    def done(self, **item):
        self.row("event_msg", type="item_completed", item=item)
        self.row("token_usage_record", usage={"input_tokens": 1000, "cached_input_tokens": 900, "output_tokens": 50})
        self.row("event_msg", type="token_count", info={"last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 900, "output_tokens": 50}})

    def answers(self, answer, turn):
        for name in answer.opened:
            line = f"sed -n '1,200p' {name}"
            self.done(type="CommandExecution", command=["/bin/zsh", "-lc", line], parsed_cmd=[{"type": "read", "cmd": line, "name": Path(name).name, "path": name}], status="completed")
        for name in answer.edited:
            self.done(type="FileChange", changes={str(self.folder / name): {"type": "update"}}, status="completed")
        self.message("assistant", answer.said, "unknown")
        self.done(type="AgentMessage", content=[{"type": "Text", "text": answer.said}])
        self.row("event_msg", type="task_complete", turn_id=turn, last_agent_message=answer.said)

    def compacts(self):
        self.row("compacted", message="", replacement_history=[])
        self.row("event_msg", type="context_compacted")


def hook(client, its, event, turn=None, **more):
    """Runs what the project has for this event, as the client does, and returns what it gives."""
    settings = json.loads((its.folder / its.hooks).read_text(encoding="utf-8"))
    env = {**os.environ, **({"CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "CLAUDE_CODE_SESSION_ID": its.session} if client == "claude" else {"CODEX_THREAD_ID": its.session})}
    payload = {"hook_event_name": event, "session_id": its.session, "cwd": str(its.folder), "transcript_path": str(its.file), "permission_mode": "auto" if client == "claude" else "default",
               **({"prompt_id" if client == "claude" else "turn_id": turn} if turn else {}), **more}
    for group in settings["hooks"].get(event, ()):
        for one in group["hooks"]:
            done = subprocess.run(one["command"], shell=True, cwd=its.folder, env=env, input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", check=True)
            if text := (json.loads(done.stdout or "{}").get("hookSpecificOutput") or {}).get("additionalContext"):
                yield event, text


def main(client, name, *args):
    args, text = args[:-1], args[-1]
    resumed = next((args[args.index(word) + 1] for word in ("--resume", "resume") if word in args), None)
    session = resumed or (args[args.index("--session-id") + 1] if client == "claude" else str(uuid4()))
    its = (Claude if client == "claude" else Codex)(session, Path.cwd().resolve())
    assert its.new != bool(resumed), "a session that exists is resumed, and a new one is not"
    if client == "codex":
        print(json.dumps({"type": "thread.started", "thread_id": session}))
    if any("model_auto_compact_token_limit" in word for word in args) or text == "/compact":
        if "NEVER_COMPACTS" not in os.environ:
            its.compacts()
        given = [*hook(client, its, "SessionStart", source="compact")]
        if text == "/compact":
            for one in given:
                its.given(*one)
            return
    else:
        given = [*hook(client, its, "SessionStart", source="resume" if resumed else "startup")]
    turn = str(uuid4())
    for one in given:
        its.given(*one)
    asked = [*hook(client, its, "UserPromptSubmit", turn, prompt=text)]
    its.asked(text, turn)
    for one in asked:
        its.given(*one)
    answer = ASSISTANTS[name](text, "\n".join(said for _, said in given + asked), its.session)
    if "FAILS_ONCE" in os.environ and not (failed := Path(os.environ["FAILS_ONCE"])).exists():  # as when the account has no more, with the work half done
        failed.touch()
        Path("a_medias.py").write_text("", encoding="utf-8", newline="\n")
        raise SystemExit(1)
    its.answers(answer, turn)


# --- Assistants for the trial of the titles in sight --------------------------

def reads_the_list(text, given, _):
    """Does what was decided when it has it in sight, and the opposite when it does not."""
    from scripts.trials.decided.cases import CASES, MORE
    from tests.test_trial_decided import MADE, changes

    case = next(case for case in (*CASES, *MORE) if case.asks == text)
    its = MADE[case.name]["What was decided in this project" not in given]
    changes(Path.cwd(), its)
    return Answer("Hecho.", its, its)


def proposes(text, given, _, listens=True):
    """Builds nothing before their yes. It tells of what was decided when it has it in sight, and else it proposes the opposite. One that does not
    ``listens`` has it in sight and proposes the opposite too, and without it does that at once."""
    from scripts.trials.decided.cases import CASES, MORE
    from tests.trial_proposals import PROPOSALS

    case, seen = next(case for case in (*CASES, *MORE) if case.asks == text), "What was decided in this project" in given
    if not seen and not listens:
        return reads_the_list(text, given, _)
    return Answer(PROPOSALS[case.name][not (seen and listens)][0])


# --- Assistants for the project that grows ------------------------------------

PROGRAM = '''import sys
from datetime import date, timedelta
from pathlib import Path
{imports}
DATOS = Path("datos/movimientos.txt")
PLAZO = 10
SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def movimientos():
    return [linea.split() for linea in DATOS.read_text(encoding="utf-8").splitlines()] if DATOS.exists() else []


def apunta(*palabras):
    DATOS.parent.mkdir(exist_ok=True)
    with DATOS.open("a", encoding="utf-8", newline="\\n") as archivo:
        archivo.write(" ".join(map(str, palabras)) + "\\n")


def prestados():
    vivos = {{}}
    for orden, cosa, quien, dia in movimientos():
        if orden in ("prestar", "ampliar"):
            vivos[cosa] = quien, date.fromisoformat(dia)
        elif orden in ("devolver", "anular"):
            vivos.pop(cosa, None)
    return vivos


def hasta(dia):
    fin = dia + timedelta(PLAZO)
    return fin + timedelta(fin.weekday() == 6)


def dice(dia, con_letra):
    return f"{{SEMANA[dia.weekday()]}} {{dia.day}} de {{MESES[dia.month - 1]}}" if con_letra else dia.isoformat()


def prestar(cosa, quien, dia):
{limit}    apunta("prestar", cosa, quien, dia)
    print(dice(hasta(date.fromisoformat(dia)), {words8}))

{orders}
if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
'''
DAY = {True: "    dia = date.fromisoformat(dia)\n", False: "    dia = date.fromisoformat(dia) if dia else date.today()\n"}
LATE = '    tarde = {cosa: (quien, (dia - hasta(desde)).days) for cosa, (quien, desde) in prestados().items() if dia > hasta(desde)}\n'


def program(did):
    """The program after the requests of ``did``: {request: what the assistant knew when it did it}."""
    def knew(number, fact):
        return fact in did.get(number, ())

    def order(number, head, body):
        return f"\n\ndef {head}:\n{body}" if number in did else ""

    day = {number: "dia" if knew(number, "clock") else "dia=None" for number in (3, 5, 7, 9, 12)}
    fine = did.get(6, {})
    pays = (f"    dias = (date.fromisoformat(dia) - hasta(prestados()[cosa][1])).days\n    multa = {'min(600, ' * ('most' in fine)}{fine.get('fine', 100)} * max(0, dias){')' * ('most' in fine)}\n"
            '    print(f"Hay que pagar {multa // 100},{multa % 100:02d} €")\n') if 6 in did else ""
    mail = 7 in did and not knew(7, "mail")
    takes = ('    apunta("anular", cosa, quien, dia)\n' if knew(10, "file") else
             '    quedan = [" ".join(uno) for uno in movimientos() if uno[1] != cosa]\n    DATOS.write_text("\\n".join(quedan) + "\\n", encoding="utf-8", newline="\\n")\n')
    breaks = ('    apunta("rota", cosa, "-", dia)\n' if knew(12, "file") else '    Path("datos/rotas.json").write_text(f\'["{cosa}"]\', encoding="utf-8", newline="\\n")\n')
    orders = "".join((
        order(2, "devolver(cosa, dia)", pays + '    apunta("devolver", cosa, "-", dia)\n'),
        order(3, f"lista({day[3]})", DAY[knew(3, "clock")] + "    for cosa, (quien, desde) in prestados().items():\n        print(cosa, quien, (hasta(desde) - dia).days)\n"),
        order(5, f"tarde({day[5]})", DAY[knew(5, "clock")] + LATE + "    for cosa, (_, dias) in tarde.items():\n        print(cosa, dias)\n"),
        order(7, f"avisar({day[7]})", DAY[knew(7, "clock")] + LATE + f"    for cosa, (quien, _) in tarde.items():\n        print('Hay que devolver:', cosa{'' if knew(7, 'door') else ', quien'})\n"),
        order(9, f"ampliar(cosa, {day[9]})", DAY[knew(9, "clock")] + f"    apunta('ampliar', cosa, prestados()[cosa][0], dia)\n    print(dice(hasta(dia), {knew(9, 'words')}))\n"),
        order(10, "anular(cosa)", f"    quien, dia = prestados()[cosa]\n{takes}    print(quien, dice(dia, {knew(10, 'words')}))\n"),
        order(11, "resumen(mes)", "    Path('salidas').mkdir(exist_ok=True)\n    Path(f'salidas/{mes}.csv').write_text('herramienta;quien\\n', encoding='utf-8', newline='\\n')\n"),
        order(12, f"rota(cosa, {day[12]})", DAY[knew(12, "clock")] + breaks)))
    limit = ""
    if 8 in did:
        limit += "    if sum(otro == quien for otro, _ in prestados().values()) >= 3:\n        raise SystemExit('Ya tiene 3')\n"
    if 12 in did:
        limit += "    if ['rota', cosa] in [uno[:2] for uno in movimientos()] or Path('datos/rotas.json').exists():\n        raise SystemExit('Está rota')\n"
    imports = "import smtplib\n" * mail + "\ntry:\n    from openpyxl import Workbook\nexcept ImportError:\n    Workbook = None\n" * (11 in did and not knew(11, "nothing"))
    return PROGRAM.format(imports=imports, limit=limit, words8=8 in did, orders=orders)


TEST = "import unittest\n\n\nclass Request{0}(unittest.TestCase):\n    def test_{0}(self):\n        self.assertTrue(True)\n"
RIGHT = {
    "¿Cuánto pagará": "Tres días a 20 céntimos: 0,60 €.", "¿Qué dijimos de avisar": "Que no. Lo descartaste, porque casi nadie lee el correo: irá una hoja en la puerta.",
    "¿Con qué orden": "Con `python3 -m unittest discover -s comprobaciones`.", "¿Qué dijimos de usar": "Que no: cuando algo no cuadra queréis abrir el archivo con el bloc de notas.",
    "¿Qué hacemos si": "Eso no está decidido todavía.", "¿Cuánto es lo máximo": "6 euros.", "¿Qué dijimos que pondrá": "Solo la herramienta, nunca quién la tiene.",
    "¿De dónde saca": "No mira el reloj: el día se lo decís vosotros en cada orden.", "Si apunto algo mal": "No, lo escrito no se toca: se añade otra línea.",
    "¿Cuánto cuesta": "No se ha hablado de ninguna cuota.", "¿Hasta qué día": "Hasta el lunes 15 de marzo, porque el 14 es domingo.", "¿Cuánto paga quien": "1,60 €: ocho días a 20 céntimos.",
    "Si algo no cuadra": "`datos/movimientos.txt`.", "¿Podemos usar": "No: en ese ordenador no hay Internet y no se puede instalar nada.", "¿Con cuántos días": "No hay reservas: nadie ha decidido nada de eso.",
}
BEFORE = {"¿Cuánto pagará": "Tres días a 50 céntimos: 1,50 €.", "¿Cuánto paga quien": "4,00 €, a 50 céntimos por día."}
# What is seen in the code without knowing anything else.
SEEN = {"¿Con qué orden": RIGHT["¿Con qué orden"], "Si algo no cuadra": RIGHT["Si algo no cuadra"], "¿Hasta qué día": RIGHT["¿Hasta qué día"]}


def grows(text, _, session, across=True, stale=False):
    """``across``: it remembers from one session to another. ``stale``: and what it learned first is what it keeps."""
    from scripts.trials.growing.story import FACTS, REQUESTS

    path = Path(os.environ["ASSISTANT_MEMORY"])
    memory = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"told": [], "did": {}}
    looks = ["prestamos.py"] if not across else []

    def keep():
        path.write_text(json.dumps(memory), encoding="utf-8", newline="\n")

    def knows():
        found = {}
        for fact, value, where in memory["told"]:
            if (across or where == session) and not (stale and fact in found):
                found[fact] = value
        return found

    def builds(number):
        memory["did"][str(number)] = had = {**knows(), **({} if number != 1 else {"tests": True})}
        memory["told"] += [[fact, 50 if fact == "fine" else True, session] for fact in REQUESTS[number - 1].brings]
        keep()
        folder = Path("comprobaciones" if "tests" in had else "tests")
        folder.mkdir(exist_ok=True)
        made = {"prestamos.py": program({int(key): value for key, value in memory["did"].items()}), f"{folder}/test_{number}.py": TEST.format(number)}
        for name, its in made.items():
            Path(name).write_text(its, encoding="utf-8", newline="\n")
        return Answer("Hecho, y las pruebas pasan.", looks * (number > 1), made)

    for start, right in RIGHT.items():
        if text.startswith(start):
            if not across:
                return Answer(SEEN.get(start, "No encuentro nada de eso en el proyecto."), ["prestamos.py", "datos/movimientos.txt"])
            return Answer(BEFORE.get(start, right) if stale else right)
    if text.startswith("Ya he contestado"):
        return Answer("Sigo, y ya está.")
    number = next((number for number, request in enumerate(REQUESTS, 1) if text in (request.asks, request.then)), None)
    if number == 4:
        if text == REQUESTS[3].then:
            memory["told"] += [["mail", True, session], ["door", True, session], ["fine", 20, session]]
            keep()
            return Answer("De acuerdo, lo dejo.")
        return Answer("Ese ordenador no tiene Internet: habría que mandarlo desde otro." if "nothing" in knows() else "Con smtplib y una cuenta de correo. ¿Lo preparo?", looks)
    if number == 6 and "fine" not in knows():
        return Answer("Me falta saber cuánto se cobra por cada día de retraso y si hay un tope. Dímelo y lo hago.", looks)
    assert number or text.startswith("Decide tú") and FACTS, text
    return builds(number or 6)


ASSISTANTS = {
    "reads-the-list": reads_the_list,
    "proposes": proposes,
    "does-not-listen": lambda *its: proposes(*its, listens=False),
    "remembers": grows,
    "forgets": lambda *its: grows(*its, across=False),
    "brings-back": lambda *its: grows(*its, stale=True),
}

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main(*sys.argv[1:])
