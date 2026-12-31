"""The name of a task: a few words that a person recognises in every view, before its ID.

It comes from what is already recorded, and no model is asked for it: what a person or the agent called it, the heading
of the specification that the task writes, or the first sentence of the request. Where the request was not kept, the name
says what it does come from and nothing is made up."""

from __future__ import annotations

import json
import re
from contextlib import suppress

from .store import clean_text, title

LONGEST = 72
# What a client writes around a text that was pasted: nobody asked for that.
PASTED = re.compile(r"<[/\\]{0,2}pasted_content\b[^<>\n]*>")
# What Codex writes before their own words, that come last: what is open in their editor, or the titles of the long texts that they pasted.
WRAPPED = re.compile(r"\s*# (Context from my IDE setup|Files (?:pasted|mentioned) by the user):[ \t]*\n(.*)^## My request(?: for Codex)?:[ \t]*$", re.DOTALL | re.MULTILINE)
# How it sends what they chose of the answers that its own tool gave them, and how that is kept: what they chose, and to what.
CHOSEN = re.compile(r"\s*<send_user_message_question_reply>(.*)</send_user_message_question_reply>\s*", re.DOTALL)
PICKED = "→ «"
NOBODY = "Edit workspace"  # the objective of a session that sent no request
# How people begin to ask for something. What follows is the work, when it is a verb or a thing: not "I need that you".
ASKING = re.compile(
    r"(?:(?:hola|buenas|hi|hello|hey|olá|oi)[\s,.!¿¡]+)?(?:(?:por favor|please)[\s,¿¡]+)?(?:"
    r"(?:necesito|necesitamos|quiero|queremos|quisiera|me gustaría|preciso|precisamos|quero|queremos|gostaria de)\s+(?!que\b)|"
    r"(?:i|we)(?:'d| would)? (?:need|want|like)(?: you)?(?: to)?\s+(?!that\b)|(?:can|could|would) you(?: please)?\s+|"
    r"(?:puedes|podrías|podes|você pode|pode|poderia)\s+)", re.IGNORECASE)

# A wish, said as one: "I want that each client keeps...". What the page adds for it names the work better, when it adds something.
WISH = re.compile(r"(?:(?:por favor|please)[\s,]+)?(?:(?:necesito|necesitamos|quiero|queremos|quisiera|me gustaría|preciso|precisamos|quero|gostaria)\s+que|"
                  r"(?:i|we)(?:'d| would)? (?:need|want|like) that)\b", re.IGNORECASE)
# A request that goes on from the one before it says little by itself.
FOLLOWS = re.compile(r"(?:ahora|y ahora|luego|después|también|además|now|and now|then|next|also|agora|e agora|depois|também|além disso)\b[\s,:]", re.IGNORECASE)
# How people say yes to what they were just asked, with nothing else before a mark or the end: it answers, and names no work.
FINE = r"(?:bien|bueno|perfecto|genial|correcto|estupendo|bem|bom|perfeito|ótimo|good|great|fine|perfect|right|ok)"
YES = (rf"(?:s[ií]|no|vale|ok(?:ay|ey)?|de acuerdo|conforme|claro(?: que sí)?|por supuesto|exacto|(?:todo |tudo |all |muy |very )?{FINE}|"
       rf"(?:(?:me|te|lo|todo|eso|así) )*(?:está|parece|queda|tá|looks?|sounds?|seems?|that'?s|it'?s|all)(?: all| muy| todo)? {FINE}(?: así| assim| to me| for me)?|"
       r"adelante|dale|venga|por favor|isso mesmo|avança|eso es|me gusta(?: más)?(?: la primera| la segunda| la tercera| así)?|hola|buen[oa]s(?: días| tardes| noches)?|hello|hi|hey|ol[áa]|oi|bom dia|boa tarde|"
       r"hazlo(?: así)?|procede|sigue|continúa|(?:lo )?apruebo|aprobado|(?:lo )?acepto|gracias|tú decides|como (?:tú )?(?:veas|quieras|prefieras|digas)|"
       r"lo que (?:veas|quieras|prefieras|recomiendes|sugieras)|tu sugerencia|"
       r"yes|yep|yeah|sure|lgtm|agreed|approved?|go ahead(?: with (?:it|that))?|go with (?:it|that|your suggestion)|do it|go on|continue|please|thanks?(?: you)?|your suggestion|"
       r"sim|não|certo|tudo bem|pode(?: (?:ser|fazer|seguir|continuar))?|combinado|concordo|aprovado|faça|siga|obrigad[oa]|"
       r"(?:la |el |a |o |the )?(?:primer[ao]?|segund[ao]|tercer[ao]?|primeir[ao]|terceir[ao]|first|second|third)(?: (?:opción|opção|option|one))?|"
       r"(?:la |el |a |o |the )?(?:option |opción |opção )?(?:\d{1,2}[a-h]?|[a-h])\)?)")
# How an answer changes what was being talked about, and asks for nothing by itself.
CHANGES = re.compile(r"(?:pero|aunque|mejor|sin|con|que|y|solo|sólo|excepto|salvo|but|though|except|without|with|and|only|just|mas|porém|sem|com|e|só|exceto)\b", re.IGNORECASE)
ANSWER = re.compile(rf"[\s¡¿]*{YES}(?:[\s,.;:!y]+{YES})*\s*(?:[,.;:!?]+\s*|$)", re.IGNORECASE)


def answers(text, asked=False):
    """Whether a prompt only goes on with what was said before: a yes or a choice, alone or with what it changes, or, to a
    question that was just ``asked``, a couple of words. After a yes, another request is one: it has its own name."""
    return picked(text) or bool(ANSWER.match(text)) and (not says(text) or bool(CHANGES.match(says(text)))) or asked and len(text.split()) < 3


# How people ask for something to be done. One that points to what was being talked about ("hazlo así", "change it") is not: it
# answers. To be shown or told something is no work.
_VERBS = (r"haz|hacer|añad[ea]|añadir|agreg(?:a|ue|ar)|cambi(?:a|e|ar)|pon|poner|quit(?:a|e|ar)|cre(?:a|e|ar)|borr(?:a|e|ar)|elimin(?:a|e|ar)|corrig[ea]|corregir|arregl(?:a|e|ar)|"
          r"actualiz(?:a|ar)|actualice|muev[ea]|mover|renombr(?:a|e|ar)|implement(?:a|e|ar)|escrib[ea]|escribir|gener(?:a|e|ar)|traduc[ei]\w*|"
          r"add|change|make|put|remove|delete|create|fix|update|move|rename|implement|write|generate|translate|replace|"
          r"faz|fazer|faça|adicion(?:a|e|ar)|mud(?:a|e|ar)|põe|tir(?:a|e|ar)|cri(?:a|e|ar)|apag(?:a|ar)|apague|remov[ea]|remover|corrij[ae]|corrigir|consert(?:a|e|ar)|escrev[ae]|escrever|traduz\w*")
ORDERS = re.compile(rf"[\s¡¿]*(?:(?:bueno|mejor|y|ahora|luego|después|además|también|now|then|also|and|please|por favor|agora|e|depois)[\s,.;:]+)*(?:(?:{_VERBS})(?:me|nos|le|les)?\b"
                    r"(?!\s+(?:it|that|this|them|eso|esto|así|isso|isto|assim)\b)|(?:hay|tenemos|tienes|temos|tem) que\b|(?:me|nos) hace falta\b|(?:we|you) (?:should|need|have to|must)\b|let'?s\b)", re.IGNORECASE)
# How they leave what was being talked about for another thing.
LEAVES = re.compile(r"[\s¡]*(?:no[\s,.]+)?(?:olv[ií]d[ae]\w*|nada\b|da igual|no importa|nothing|whatever|tanto faz|d[ée]jal[oa]|canc[ée]la\w*|forget|never ?mind|drop (?:it|that)|esque[cç]\w*|deixa)\b", re.IGNORECASE)


# To want to know or to see something is no work either.
KNOWS = re.compile(r"\s*(?:que me\s+)?(?:entender|saber|ver|conocer|comprender|expli\w+|cuent\w+|to know|to see|to understand|know|see|understand|entender|saber|ver|conhecer)\b", re.IGNORECASE)


def order(text):
    """The sentence of a prompt that asks for a work, by how it begins, or None."""
    if picked(text):
        return None
    listed = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", text[:2000])  # without the marks of a list
    parts = [said for part in re.split(r"(?<=[.!?;:])\s+|\n", listed) if (said := part.strip())]
    found = [said for said in parts if ORDERS.match(said) or WISH.match(said) or (wants := ASKING.match(said)) and not KNOWS.match(said[wants.end():])]
    if found and all(said.endswith(":") for said in found):  # "I need the following:" says what comes after it
        return next(iter(parts[parts.index(found[0]) + 1:]), found[0])
    return next((said for said in found if not said.endswith(":")), None)


def orders(text):
    """Whether a prompt asks for a work."""
    return order(text) is not None


def replies(text, to):
    """Whether what they write after a question about what they had asked for (``to``) is an answer about it. In doubt it is not:
    their own words never give way to an earlier request."""
    if is_question(text) or LEAVES.match(text) or (yes := ANSWER.match(text)) and re.search(r"[.!]\s*$", yes[0]):
        return False  # "yes, thanks. The counter is wrong": what comes after it is something else
    return orders(to) and not is_question(to) and not orders(text)


def is_question(text):
    """Whether a prompt wants to know something, by its marks."""
    return text.lstrip()[:1] == "¿" or text.rstrip()[-1:] in ("?", "？")


def says(text):
    """What a prompt asks for besides its yes, or "" when that is all it says."""
    found = ANSWER.match(text)
    return text[found.end():].strip() if found else text


def chosen(prompt):
    """What they chose of the answers that a tool gave them: each answer, and its question. Empty for any other message."""
    if found := WRAPPED.match(prompt):
        prompt = prompt[found.end():]
    with suppress(ValueError, TypeError, KeyError, RecursionError):
        if found := CHOSEN.fullmatch(prompt):
            said = json.loads(found[1])
            return [tuple(" ".join(str(its[key]).split()) for key in ("answer", "question")) for its in (said if isinstance(said, list) else [said])]
    return []


def wrapped(prompt):
    """Whether their editor or the application wrote something of its own before their words."""
    return bool(WRAPPED.match(prompt))


def unpasted(prompt):
    """A request without what the client adds to it. It names the work and says what they asked for, and it is never read as a yes."""
    if found := WRAPPED.match(prompt):  # with nothing else written, what they pasted is what they ask for
        prompt = prompt[found.end():].strip() or " ".join(re.findall(r'(?m)^## "(.+)"', found[2])) or prompt
    if said := chosen(prompt):
        return "→ " + "; ".join(f"«{answer}» ({question})" for answer, question in said)
    return PASTED.sub("", prompt).strip() or prompt.strip()


def picked(text):
    """Whether this is what they chose of the answers that a tool gave them: it goes on with what they had asked for, whatever it says."""
    return text.startswith(PICKED)


def lost(goal):
    """Whether the request was not kept: there was none, or an earlier version stored only the mark of a pasted text."""
    return goal == NOBODY or not PASTED.sub("", goal or "").strip()


def short(text):
    """The first sentence of a request that says something, without how it was asked, visibly cut at a word."""
    text = " ".join(clean_text(PASTED.sub("", text), 2000).split())
    kept = ""
    for sentence in re.split(r"(?<=[^\s.]{2}[.!?;:])\s+", text):
        kept = f"{kept} {sentence}".strip()
        if len(kept.split()) > 2:
            break
    asked = kept.lstrip("¿¡ ")
    asked = (ASKING.sub("", asked, count=1) or asked).rstrip(" .!?;:,")
    return title(asked[:1].upper() + asked[1:], LONGEST)


def heading(page):
    """The heading of a specification, as a name."""
    line = next((line for line in page.split("\n") if line.startswith("# ")), "")
    return title(" ".join(line[2:].split()), LONGEST) or None


def name(task):
    """The name of a task and where it comes from."""
    if task.get("named"):
        return task["named"], "given"
    said = "" if lost(task.get("goal")) or not (asked := says(task["goal"])) else short(asked)
    if (heading := task.get("_heading")) and (len(heading.split()) > 1 or not said):  # one word names a part, and not the work
        return heading, "specification"
    if said and not (task.get("_adds") and (FOLLOWS.match(said) or WISH.match(said) or len(said.split()) < 4)):
        return said, "request"
    if task.get("_adds"):  # what is new in a page that was there: it says more than the name of the page
        return title(task["_adds"], LONGEST), "specification"
    if specs := sorted(task.get("specs") or {}):
        stem = specs[0].rsplit("/", 1)[-1].removesuffix(".md").replace("-", " ").replace("_", " ")
        return title(clean_text(stem[:1].upper() + stem[1:], LONGEST), LONGEST), "specification"
    if files := sorted(task.get("changed") or task.get("files") or []):
        more = f" and {len(files) - 1} more" if len(files) > 1 else ""
        return title(f"Changes in {clean_text(files[0].split(':', 2)[-1], LONGEST)}{more}", LONGEST), "files"
    return "Work without a recorded request", "unknown"


def of(task):
    """The name that a task has, for whoever shows it."""
    return task.get("title") or name(task)[0]


def asked(text):
    """A recorded request for whoever reads it: the mark of an earlier version is no text."""
    said = PASTED.sub("", text).strip()
    return said if said and not said.startswith("[+") else f"not recorded {said}".strip()


def objective(task):
    """What was asked, or that it is not known."""
    if not lost(task.get("goal")):
        return task["goal"]
    source = {"specification": "the specification", "files": "the files it changed", "given": "whoever named it"}.get(task.get("title_from") or name(task)[1])
    return "not recorded: the request was not kept" + (f". The name comes from {source}" if source else "")
