"""What a session is given of what the project knows: said as what it is, about what was asked, and in the room that a client takes.

A text that a client cuts is read as if it were whole, and a rule that is not said is not kept. So what is given is measured
here, what does not fit is counted, and only what was said is taken as said."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unicodedata import combining, normalize

from .. import frontmatter
from ..errors import AtipSpecError
from ..gitrepo import conflict
from ..trust import read_regular
from . import drafts
from .workspace import local

# Clients take up to 10,000 characters from a hook, and one of them counts bytes. What is told is made for less than that, in bytes, and
# never leaves more than it takes.
ROOM, TAKEN = 9000, 9900
# Words that say nothing of what a request is about: those that join, those that greet and those that only ask for work.
COMMON = frozenset("""
a about after again all also am an and any are as at be because been before being but by can could did do does doing done each for from get
had has have having he her here him his how i if in into is it its just let like me more most my need no not now of off on once only or other
our out over please really same she should so some still such than that the their them then there these they this those through to too
under until up use very was way we were what when where which while who why will with would yes you your thanks thank hi hello hey ok okay
add change create delete fix implement make move put remove rename replace update want write
al algo alguna alguno algun ante antes aqui asi aun aunque bien bueno cada como con contra cual cuando de del desde donde dos el ella ellas ellos en
entonces entre era eres es esa esas ese eso esos esta estan estar estas este esto estos fue ha hace hacer hacia haga han hasta hay he
incluso la las le les lo los luego mas me mejor mi mientras mis misma mismo mucho muy nada ni nos nosotros nuestra nuestro o os otra otras otro
otros para pero poco por porque pues que quien quiero quieres se sea segun ser si sido sin sobre solo son su sus tambien tan tanto te
tengo tiene tienen todo toda todas todos tu tus un una unas uno unos usa usar va vamos voy y ya yo hola gracias favor buenas buenos dias
agrega agregar anade anadir arregla arreglar borra borrar cambia cambiar crea crear haz implementa implementar mueve mover pon poner quita quitar
renombra necesito necesitamos puedes puede podemos queremos hacemos actualiza actualizar muestra mostrar
ao aos as ate com da das do dos e ela elas ele eles em essa esse esta eu foi isso isto ja la lhe mais mas mesmo meu minha muito na nas nao no nos
nossa nosso num numa o ou para pela pelo pelos por quando que quem quero sao se sem ser seu seus so sua suas tambem te tem temos um uma umas uns
voce voces ola obrigado obrigada adiciona adicionar adicione coloca colocar corrige corrigir criar crie faz faca fazer mude mudar muda preciso remova remover
tira tirar pode podemos ainda agora aqui assim atualiza atualizar mostra
""".split())


def plain(word):
    """A word without its accents, as the search has it."""
    return "".join(letter for letter in normalize("NFD", word.lower()) if not combining(letter))


def telling(text, most=40):
    """How the words of a request that say what it is about begin, each once: "reservas" also finds "reserva", and "roles" a
    "role". All of its words, when none says anything."""
    said = [plain(word) for word in re.findall(r"[^\W_]+", text.lower())]
    found = dict.fromkeys(word.removesuffix("s") if len(word) == 5 else word if len(word) < 6 else word[:max(5, len(word) - 2)] for word in said if word not in COMMON and len(word) > 1)
    return list(found or dict.fromkeys(said))[:most]


def about(text):
    """Whether a message says what it is about: a greeting, a yes or "go on" does not."""
    return any(plain(word) not in COMMON for word in re.findall(r"[^\W_]{2,}", text or ""))


def size(text):
    return len(text.encode("utf-8"))


def fit(text, client, more="\n[CUT: it did not fit. The rest is in .atipspec/ and in atipspec tasks]"):
    """The text, or what this client takes of it: up to the end of a line, that there was more, and how it ends, which is where
    it says what to do or what to ask."""
    counts = len if client == "claude" else size
    if counts(text) <= TAKEN:
        return text
    last = "\n" + text.rstrip("\n").rpartition("\n")[2]
    more += last if counts(last) <= 1000 else ""
    room = TAKEN - counts(more)
    kept = text[:room] if counts is len else text.encode("utf-8")[:room].decode("utf-8", "ignore")
    return (kept.rpartition("\n")[0] or kept) + more


def part(text, width, where):
    """A text whole, or how it begins and where it is whole: at the end of a line if there is one near, or else of a word."""
    text = text.strip("\n")
    if len(text) <= width:
        return text
    head = text[:width]
    line, word = head.rfind("\n"), head.rfind(" ")
    return head[: line if line > width // 2 else word if word > width // 2 else width].rstrip() + f" … (whole: {where})"


NOTE = "\nToo many rules to say each one whole. Read a rule whole before you change what it is about: .atipspec/memory/NAME.json"


def rules(entries, room):
    """The rules in force ({ID: text}) when all of them whole do not fit in ``room`` tokens: how each one begins, as long as
    all fit, and else the first ones. Returns {ID: line} and the IDs that were left out. Whoever reads them is told that they
    are not whole and where they are, so to go on with the work is safe: nothing here takes a rule away."""
    from .context import Budget

    said = {}
    for width in (1600, 1200, 900, 700, 600, 500, 450, 400, 280, 200, 140, 100, 70):
        for key, text in entries.items():
            text = " ".join(text.split())
            said[key] = f"\n- {key}: " + (text if len(text) <= width else text[:width].rsplit(" ", 1)[0] + "…")
        if Budget.estimate(NOTE + "".join(said.values())) <= room:
            return said, []
    kept, used = {}, NOTE + left_out(entries)
    for key, line in said.items():
        used += line
        if Budget.estimate(used) > room:
            break
        kept[key] = line
    return kept, [key for key in entries if key not in kept]


def left_out(keys):
    return f"\n+{len(keys)} more are not said here: read .atipspec/memory/" if keys else ""


def waiting(ws):
    """{page: the file with what is proposed of it}, of the specifications and the decisions where something waits for a person, in the repositories that are here:
    its draft, or its own page when what it says resolves a conflict of Git and nobody accepted it."""
    found = {ref: ref.split(":", 2)[2] for ref in drafts.recorded(ws)}
    for repo in ws.repos:
        try:
            root = ws.repository(repo)
            found.update({f"file:{repo}:{name}": draft for name, draft in drafts.held(root).items()})
        except (OSError, AtipSpecError):
            continue
    return found


def accepted(ws, ref):
    """What a page says as a person accepted it, while something else of it waits, or None when there is none."""
    try:
        said = drafts.agreed(ws, ref)
        return None if said is None else frontmatter.split(said.decode("utf-8", "replace").removeprefix("\ufeff"))[1].strip()
    except (OSError, ValueError, AtipSpecError):
        return None


def proposal(ws, ref, text):
    """What a draft of a decision proposes, as it is told: one that takes it away has the same text as what it takes away."""
    from .specs import shape

    return f"(It proposes that this is no longer decided.)\n{text.strip()}" if shape(ws, ref).get("retired") else text


def yeses(db):
    """The texts of what was decided to which a person said yes in this machine: {page: [the mark of each one, the last yes first]}. What is in
    force is the last one, and a yes that they took back is none."""
    found = {}
    for (body,) in db.execute("SELECT body FROM approvals WHERE decision='approved' AND json_extract(body,'$.given_up') IS NULL AND instr(body,?) "
                              "ORDER BY created DESC,rowid DESC", (f":{drafts.DECISIONS}/",)):
        its = json.loads(body)
        for ref, mark in {**(its.get("spec") or {}), **(its.get("also") or {}).get("spec", {})}.items():
            if not mark.startswith("apart "):  # that one was to something else: see specs.beside
                found.setdefault(ref, []).append(mark)
    return found


def _page(key):
    return f"file:{key.split(':', 3)[1]}:{drafts.DECISIONS}/{key.split(':', 3)[3]}.md"


def _in_force(ws, ref):
    """The mark of what is in force of a page of what was decided, or None when nothing is."""
    from . import specs

    said = drafts.agreed(ws, ref)
    mark = said and specs.mark_of(said.decode("utf-8", "replace"), ref.split(":", 2)[2])
    return None if mark == specs.GONE else mark


def decided(ws, key, state, yes=None):
    """Whether a person's yes to this decision is on record: that of the memory changes only with one, and a page of
    `.atipspec/decisions/` only when the last text of it that they accepted is this one (``yes``: see yeses) or, where guided delivery is followed, when it was
    accepted with the contract and is as it was then. What a page says of itself is no yes: whoever writes it writes that too."""
    if not key.startswith("legacy:"):
        return state == "current"
    if drafts.is_page(ws, ref := _page(key)):
        mark = _in_force(ws, ref)
        return bool(mark) and mark == next(iter((yes or {}).get(ref, ())), None)
    from ..accept import contract_subject, digest_without_status, read_contract_record
    from ..project import Project

    _, repo, _, name = key.split(":", 3)
    try:
        project = Project(Path(ws.repository(repo)))
        found = read_contract_record(project) if (project.dot / "config.yaml").is_file() else None
        path = local(project.dot, f"decisions/{name}.md")
        if not found or not found["content"] or found.get("subject") != contract_subject(project, found["content"]):
            return False
        expected = found["content"].get(project.rel(path))
        if not expected or not path.is_file():
            return False
        meta, _ = frontmatter.split(read_regular(path).decode("utf-8"))
        return meta.get("status") not in ("rejected", "superseded") and expected == digest_without_status(path)
    except (OSError, ValueError, AttributeError, AtipSpecError):
        return False


def of_folder(db, ws, key, pages, most):
    """What was decided about a folder: what is linked to it, to something in it or to a folder that it is in; what names it by its path; and
    then what affects one of ``pages``, the specifications of its code. ([{title, path, agreed}] of the first ``most``, how many more)."""
    from .graph import after, holds

    repo, start = holds(key)
    low, above = f"file:{repo}:{start}", [f"dir:{repo}:{start[:at]}" for at, letter in enumerate(start) if letter == "/"]
    linked = {row[0] for row in db.execute("SELECT source FROM edges WHERE target>=? AND target<? OR target IN (SELECT value FROM json_each(?))", (low, after(low), json.dumps([key, *above])))}
    affecting = {row[0] for row in db.execute("SELECT source FROM edges WHERE type='affects' AND target IN (SELECT value FROM json_each(?))",
                                              (json.dumps([f"legacy:{page.split(':')[1]}:specs:{Path(page).stem}" for page in pages]),))}
    name = start[:-1]
    said = re.compile(rf"(?<![\w./-])(?:\.\.?/)*+{re.escape(name)}" + (r"(?:/|(?![\w/-]|\.\w))" if "/" in name else "/"))  # a link says it from its page; `app` alone is any word
    found = []
    for row in db.execute(f"SELECT id,state,owner,title,substr(body,1,200) AS begins,CASE WHEN instr(body,?) THEN body END AS body FROM nodes WHERE kind IN ({','.join('?' for _ in BINDS)}) "
                          "AND state IN ('current','observed') AND (id GLOB 'mem:*' OR id GLOB 'legacy:*:decisions:*') ORDER BY id", (name, *BINDS)):
        near = row["id"] in linked or bool(name and row["body"] and said.search(row["body"]))
        if near or row["id"] in affecting:
            found.append((not near, row))
    found.sort(key=lambda one: one[0])
    yes = yeses(db) if found else {}
    return [{"title": row["begins"].partition("\n")[0] if row["id"].startswith("mem:") else row["title"], "path": row["owner"].split(":", 2)[2], "agreed": decided(ws, row["id"], row["state"], yes)} for _, row in found[:most]], len(found[most:])


def agreed(db, ref, text):
    """Whether this text of a page of what was decided is the last one that they accepted."""
    from .specs import mark_of

    return text is not None and mark_of(text.decode("utf-8", "replace"), ref.split(":", 2)[2]) == next(iter(yeses(db).get(ref, ())), None)


def left_behind(ws, key, yes):
    """Whether they accepted this text once, and then another one in its place: what they said last is not this."""
    return key.startswith("legacy:") and drafts.is_page(ws, ref := _page(key)) and _in_force(ws, ref) in (yes or {}).get(ref, ())[1:]


def unresolved(ws, row):
    """What is in force of a decision while its page has a conflict of Git that nobody resolved, or None when it has none: both sides are there,
    and nobody here accepted the other one."""
    return accepted(ws, row["owner"]) if row["kind"] == "decision" and conflict(row["body"] or "") else None


# What is decided and binds what comes later, whoever wrote it down. A specification is given apart: it is what was asked.
BINDS = ("constraint", "policy", "decision", "architecture", "business_rule")
DECIDED = """## What is decided in this project

Report as a finding whatever the change does against one of these, even if it works. Where no yes of a person is on record, say it."""


def decisions(db, ws, files, asked, room=6000):
    """For whoever reviews a change: the rules in force and what was decided, first what is about these files or what was asked.
    All of it when it fits, as nobody but them can tell that a change goes against a sentence; else, how many are left. What
    this work or another one that is open wrote there is told as that and takes the place of nothing, also when they allowed it: what they
    allowed is the change of a file, and it may say something else now."""
    from .graph import search
    from .tracking import open_tasks

    proposed, drafted, yes = {ref for task in open_tasks(db, limit=200) for ref in task.get("changed") or []}, waiting(ws), yeses(db)
    rows = {row["id"]: row for row in db.execute(
        f"SELECT id,kind,state,scope,owner,title,body FROM nodes WHERE kind IN ({','.join('?' for _ in BINDS)}) AND state IN ('current','observed') "
        "AND (id GLOB 'mem:*' OR id GLOB 'legacy:*:decisions:*') ORDER BY kind NOT IN ('constraint','policy'),id", BINDS)}
    repos = {"repo:" + ref.split(":")[1] for ref in files} | {"repo:root", "repo:" + ws.config["knowledge"]}  # where what is of all of them is
    replaced = {target for target, owner in db.execute(
        "SELECT e.target,n.owner FROM edges e JOIN nodes n ON n.id=e.source WHERE e.type='supersedes' AND n.state='current'") if owner not in proposed}
    rows = {key: row for key, row in rows.items() if key not in replaced and (not str(row["scope"]).startswith("repo:") or row["scope"] in repos)}
    linked = {row[0] for ref in files for row in db.execute(
        "SELECT source FROM edges WHERE target=? OR (target>=? AND target<?)", (ref, ref + "#", ref + "$"))}
    found = {hit["id"] for hit in search(db, asked[:8000], limit=40, request=True)} if asked.strip() else set()
    first = sorted(rows, key=lambda key: (rows[key]["kind"] not in ("constraint", "policy"), key not in linked, key not in found))
    said, left = [], []
    for key in first:
        row = rows[key]
        _, repo, path = row["owner"].split(":", 2)
        where, body, waits, open_ = f"{repo}:" * (len(ws.repos) > 1) + path, row["body"], row["owner"] in drafted, False
        if waits:  # the index has the draft in the place of its page: what is in force is what they accepted
            where, body = (where, before) if (before := accepted(ws, row["owner"])) is not None else (where.replace(path, drafted[row["owner"]]), body)
        elif open_ := (before := unresolved(ws, row)) is not None:
            body = before
        text = body.strip() if key.startswith("mem:") else re.sub(r"(?m)^#+ *", "", body).strip() or row["title"]
        line = f"- {part(' '.join(text.split()), 500, where)} ({where}" + (
            ("; proposed, and nobody accepted it yet" if before is None else "; a change of it is proposed, and nobody accepted it yet") if waits else
            "" if (given := decided(ws, key, row["state"], yes)) and key.startswith("legacy:") else  # they accepted that text, whatever work wrote it
            "; they accepted it once, and then another text in its place" if left_behind(ws, key, yes) else
            "; written by a work that is still open" if row["owner"] in proposed else "" if given else "; no yes of a person is on record") + (
            "; a conflict of Git is open in it: this is what was in force here" * open_) + ")"
        if (room := room - size(line)) < 0:
            left.append(key)
        else:
            said.append(line)
    return f"{DECIDED}\n\n" + "\n".join([*said, *([f"- +{len(left)} more: read .atipspec/memory/ and .atipspec/decisions/"] if left else [])]) if said else ""
