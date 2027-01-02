"""What a person decides about the work by answering in the chat.

A permission is for the client to ask: it is about an action. What a specification says, or whether a work is accepted, is
about the work, and a person says it where they are talking. Four things make their answer a decision, and nothing else does:

* the assistant showed it whole, as it is now, and ended with the question that AtipSpec gave it (see shows);
* what comes next in the chat is a yes and nothing more (see yes). A yes with a condition is a change, and silence is nothing;
* a person wrote it (see author). What an agent reports, what a session scheduled or another one sent arrives the same way;
* what they saw is what there is when they answer.

What is kept is their words, when, and the content that they saw. It is a record and not a signature."""

from __future__ import annotations

import json
import os
import re
import unicodedata
from contextlib import suppress

LANGUAGES = ("en", "es", "pt")
DECISIONS = ".atipspec/decisions/"  # where what was decided is: see drafts
# The question of each decision, word for word: a yes answers this one, and no other that was in the same message.
QUESTIONS = {
    "spec": {"en": "Do we go with this specification?", "es": "¿Damos por buena esta especificación?", "pt": "Aprovamos esta especificação?"},
    "spec without": {"en": "Do we go with this specification, and without tests that fail first?",
                     "es": "¿Damos por buena esta especificación, y seguimos sin pruebas que fallen primero?",
                     "pt": "Aprovamos esta especificação, e continuamos sem testes que falhem primeiro?"},
    "decision": {"en": "Do we leave this decided?", "es": "¿Lo dejamos decidido así?", "pt": "Deixamos isto decidido assim?"},
    "risk": {"en": "Do you authorize this change?", "es": "¿Autorizas este cambio?", "pt": "Você autoriza esta mudança?"},
    "without": {"en": "Do we go on without tests that fail first?", "es": "¿Seguimos sin pruebas que fallen primero?",
                "pt": "Continuamos sem testes que falhem primeiro?"},
    "accept": {"en": "Do you accept this work as it is now?", "es": "¿Aceptas este trabajo como está ahora?", "pt": "Você aceita este trabalho como está agora?"},
    "untested": {"en": "Do you accept that it ends without tests?", "es": "¿Aceptas que termine sin pruebas?", "pt": "Você aceita que termine sem testes?"},
    "own": {"en": "Did you check it yourself, and is it as it says?", "es": "¿Lo has comprobado tú, y está como dice?",
            "pt": "Você mesmo verificou, e está como diz?"},
    "beside": {"en": "Is this apart from what is not finished?", "es": "¿Esto va aparte de lo que no está terminado?",
               "pt": "Isto é à parte do que não está terminado?"},
    "action": {"en": "Do you allow this action?", "es": "¿Permites esta acción?", "pt": "Você permite esta ação?"},
}
PAGES = ("spec", "spec without", "decision")  # those that are about a page: what the product does, and what was decided
# What a person allows by writing in the chat, where the client asks nobody itself and their terminal was the only other place:
# to push their work to a remote and a branch that the line names, and to delete files that are each named. Not a push that
# deletes or rewrites what is there, nor a merge, nor a line that deletes what it does not name, nor any other action: those are
# still theirs to answer in their terminal. A line is judged by its words as a shell reads them, and never by how it is written:
# see hooks.said_there. To add an action is to say it there and here.
MOST_NAMED = 8  # of the files that go, each one read in the chat
PLAIN = {"destructive", "dependencies"}  # what a deletion that they answer there may be: of files that are no rule nor instruction of anybody


def named(question):
    """Whether what waits is a deletion of a few files of the work, each one named by the tool that deletes them."""
    files = [path.split(":", 2)[2] for path in question.get("files") or ()]
    return (question.get("action") == "delete" and not question.get("command") and 0 < len(files) <= MOST_NAMED
            and set(question.get("factors") or ()) <= PLAIN and not any(part.startswith(".") for name in files for part in name.split("/")))


# Who looks at what no test proves. It is part of what they accept: nobody asks it again at the end.
LOOKS = {
    "assistant": {"en": "What no test proves I will look at myself, with {}, and I will not ask you again.",
                  "es": "Lo que ninguna prueba demuestra lo miraré yo, con {}, y no te lo volveré a preguntar.",
                  "pt": "O que nenhum teste prova eu vou olhar, com {}, e não vou perguntar de novo."},
    "person": {"en": "What no test proves you will look at yourself, at the end.", "es": "Lo que ninguna prueba demuestra lo mirarás tú, al final.",
               "pt": "O que nenhum teste prova você vai olhar, no final."},
}

# What a proposal adds when a page changes and nobody is to look at it: it asks nothing, and they can say that they want to.
NOBODY = {"en": "Nobody will look at the page. If you want to look at it yourself, or me to, say so.",
          "es": "Nadie mirará la página. Si quieres mirarla tú, o que la mire yo, dilo.",
          "pt": "Ninguém vai olhar a página. Se você quiser olhar, ou que eu olhe, diga."}

_FINE = r"(?:bien|bueno|buena|perfecto|perfecta|genial|correcto|correcta|estupendo|bem|bom|boa|perfeito|perfeita|ótimo|good|great|fine|perfect)"
# How people say yes in these languages. A short list of whole forms: what is not in it is no yes, and it is asked again.
_YES = (rf"s[ií]|vale|ok(?:ay|ey)?|de acuerdo|conforme|claro(?: que sí)?|por supuesto|exacto|(?:todo |tudo |all |muy |very )?{_FINE}|"
        rf"(?:me |te |lo |todo |eso |así )?(?:está|parece|queda|tá|looks?|sounds?|that'?s|it'?s) (?:muy |todo |all )?{_FINE}(?: así| assim| to me)?|"
        r"adelante|dale|venga|hazlo(?: así)?|procede|comienza|comenzamos|empieza|empezamos|a por ello|"
        r"(?:l[ao] )?(?:apruebo|acepto)|aprobad[oa]|aceptad[oa]|(?:l[ao]s? )?damos por buen[oa]|l[ao] doy por buen[oa]|dal[ao] por buen[oa]|"
        r"impleméntal[ao]|implemental[ao]|implementa|"
        r"yes|yep|yeah|sure|lgtm|agreed|(?:i )?(?:agree|approve|accept)(?: it)?|approved|accepted|go ahead|go for it|do it|proceed|let'?s (?:go|start|do it)|start|implement it|"
        r"sim|certo|combinado|concordo|(?:eu )?(?:aprovo|aceito)|aprovad[oa]|aceit[oa]|tudo bem|avança|avance|vamos|pode (?:seguir|avançar|fazer|começar|continuar|ser)|faça|siga|comece|"
        r"👍|✅")
_POLITE = r"gracias|muchas gracias|por favor|thanks?(?: you)?|please|obrigad[oa]"
# What somebody adds to a yes to say again what they were asked: "sí, todo comprobado". After a yes these change nothing of it;
# what is kept of their answer is what the question asked, and never more because of them. Any other word makes it no yes.
_SURE = (r"tod[oa]s?|(?:comprobad|revisad|mirad|verificad|validad|probad)[oa]s?|vist[oa]s?|correct[oa]s|como dice|"
         r"all|everything|checked|verified|reviewed|"
         r"tudo|(?:verificad|conferid)[oa]s?|cert[oa]s?|corret[oa]s?")
_JOINS = r"l[oa]s?|el|puntos?|criterios?|cosas?|est[áa]n?|he|yo|ya|así|the|points?|it is|i have|os|pontos?|estão"  # between them, and never alone
_SEP = r"[\s,.;:!¡]*"
_AND = r"[\s,.;:!¡]+(?:(?:y|e|and)\s+)?"
_MORE = rf"(?=[^?]*\b(?:{_SURE})\b)(?:(?:{_YES}|{_POLITE}|{_SURE}|{_JOINS})(?:{_AND}|$))+"  # with one of those that say what, at least
YES = re.compile(rf"{_SEP}(?:(?:{_POLITE}){_SEP})*(?:{_YES})(?:(?<=\W){_SEP}|{_AND}|$)(?:{_MORE}|(?:(?:{_YES}|{_POLITE})(?:{_AND}|$))*)", re.IGNORECASE)
LONGEST_YES = 80


def yes(text):
    """Their words, when the whole message is a yes to what they were asked and nothing more. None for anything else."""
    text = unicodedata.normalize("NFC", text).strip()
    return text if text and len(text) <= LONGEST_YES and "?" not in text and "…" not in text and ".." not in text and "¿" not in text and YES.fullmatch(text) else None


# How they say that they no longer want what they had just accepted. A short list of whole forms, as those of a yes: a "no" alone may
# answer anything, and "leave it as it is" is another thing.
_LEAVE = (r"d[ée]jal[oa](?: estar)?|dejémoslo|ol[vb][ií]dal[oa]|canc[ée]lal[oa]|an[úu]lal[oa]|(?:ya )?no l[oa] (?:quiero|hagas)(?: ya)?|"
          r"leave it|drop it|forget it|cancel it|never ?mind|(?:i )?(?:do not|don['’]?t) (?:want|do) it(?: any ?more)?|"
          r"deixa(?: (?:pra lá|estar))?|esquece|(?:já )?não (?:quero|faça)(?: mais)?")
NO = re.compile(rf"[\s,.;:!¡ºª]*(?:(?:(?:mejor |melhor |better )?(?:no|não)|{_POLITE}){_SEP})*(?:{_LEAVE}|(?<!no )(?<!não )cancela?)(?:{_SEP}(?:{_POLITE}))*{_SEP}", re.IGNORECASE)


# What may be a no to what was let go before: in doubt it is asked again.
HOLD = re.compile(r"\b(?:n[oã]o?|nao|not|don['’]?t|stop|wait|esper[ae]|cancel\w*|d[eé]ja\w*|deixa\w*|undo|deshaz\w*|desfaz\w*)\b|^\W*par[ae]\W*$", re.IGNORECASE)
# The same, of words that say something else within a longer message ("keep it simple", "it is never negative"): only as the whole of it.
_KEEP = re.compile(r"\W*(?:(?:mejor|melhor|better|prefiero|prefiro|i['’]d rather|actually|pues|mas|but|pero|de verdad)\W+)*(?:nunca|jam[aá]s|never|nope|nah|ni (?:hablar|se te ocurra|loco)|nem pensar|"
                   r"de (?:ninguna manera|jeito nenhum)|(?:cons[eé]rva|gu[aá]rda|mant[eé]n|conservar|guardar|mantener|manter|manté[nm])(?:-?l?[oa]s?)?|mantenha|keep (?:it|them|that)|hold on|skip it|"
                   r"leave it|forget it|abort|olv[ií]dal[oa]|esquece|p[aá]ral[oa]|para ya|u[nm] momento|(?:one|a) moment)"
                   rf"(?:\W+(?:{_POLITE}|como est[aá]|as it is|mejor|melhor|then|ent[aã]o|entonces))*\W*", re.IGNORECASE)


def held(text):
    """Whether what they write may be a no."""
    text = unicodedata.normalize("NFC", text)
    return bool(HOLD.search(text) or _KEEP.fullmatch(text)) or no(text) is not None


def no(text):
    """Their words, when the whole message says that they no longer want it. None for anything else."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    return text if len(text) <= LONGEST_YES and "?" not in text and "¿" not in text and NO.fullmatch(text) else None


# The other word with which they say yes to that question, and only to that one.
APART = re.compile(rf"{_SEP}(?:(?:{_YES}|{_POLITE}){_AND})*(?:(?:es[ot]o|isto|it|this) )?(?:(?:va|es|hazlo|vai|é|faça|goes|is|it'?s|do it) )?"
                   rf"(?:aparte|por separado|à parte|separado|apart|separately)(?:{_AND}(?:(?:hazlo|do it|faça) (?:ya|ahora|now|já|agora)|{_YES}|{_POLITE}))*{_SEP}", re.IGNORECASE)


def apart(text):
    """Their words, when the whole message says that it goes apart. None for anything else."""
    text = unicodedata.normalize("NFC", text).strip()
    return text if len(text) <= LONGEST_YES and "?" not in text and APART.fullmatch(text) else None


# Words that are of one of these languages and not of the others.
_WORDS = {
    "es": "a dos en el los las una unos del al que está esto esta con sin para por más pero cómo como quiero quiere necesito añade añadir cambia cambiar pon ponlo haz hazlo "
          "hay ya cuando también después antes ahora muy bien usuario mismo otra otro y la ese esa eso su sus quita quitar tira tirar apaga apagar borra borrar archivo archivos arregla sigue mira "
          "sube crea actualiza corrige función aprobar mas tambien despues",  # the last ones as they are typed in a hurry: `mas` alone is no Portuguese
    "pt": "a o os uma uns do da dos das ao não isto isso com sem para mais mas quero preciso adiciona adicionar muda mudar põe faz faça há já quando também depois "
          "antes agora muito bem usuário utilizador mesmo outra outro e você são esse essa isso seu sua tira tirar apaga apagar arquivo arquivos conserta segue olha "
          "sobe cria atualiza corrige função aprovar",
    "en": "the a an of to and that this with without for more but how want need add change make put there when also after before now very user same other is are it "
          "should please remove delete go approve",
}
_OF = {word: {name for name, words in _WORDS.items() if word in words.split()} for words in _WORDS.values() for word in words.split()}


def language(text):
    """The language of what a person wrote, or None when a few words do not say it."""
    found = dict.fromkeys(LANGUAGES, 0.0)
    for word in re.findall(r"[^\W\d_]+", re.sub(r"`[^`]*`|https?://\S+|\b(?:e\.g|i\.e)\.", " ", text.lower())):
        for name in (of := _OF.get(word, ())):
            found[name] += 1 / len(of)
    for name, signs in (("es", "ñ¿¡"), ("pt", "ãõç")):
        found[name] += 2 * any(sign in text.lower() for sign in signs)
    first, second = sorted(found.values(), reverse=True)[:2]
    return max(found, key=found.__getitem__) if first >= 1 and first > second else None


def kind(question):
    """Which decision about the work this is, or None for an action: that is a permission, and it is asked as one."""
    if not question:
        return None
    if question.get("in_chat"):
        return "action"
    if question.get("command"):
        return None
    if question.get("authorizes") and not question.get("spec"):  # only where a person decides by writing
        return "risk" if question.get("verified") else None
    if question.get("unrun"):
        return None
    if question.get("own"):
        return "own"
    if question.get("untested"):
        return "untested"
    if "accepts" in question:
        return "accept"
    if question.get("spec"):
        if any(mark.startswith("apart ") for mark in question["spec"].values()):
            return "beside"
        if all(ref.split(":", 2)[2].startswith(DECISIONS) for ref in question["spec"]):  # with a specification, it is a part of what they accept with it
            return "decision"
        return "spec without" if question.get("no_tdd") else "spec"
    return "without" if question.get("no_tdd") else None


GONE = {"gone": {"en": "No longer asked for: {}", "es": "Deja de pedirse: {}", "pt": "Deixa de ser pedido: {}"},
        "out": {"en": "It said that this was left out: {}", "es": "Antes decía que quedaba fuera: {}", "pt": "Antes dizia que ficava de fora: {}"},
        "title": {"en": "Its title was: {}", "es": "Antes se titulaba: {}", "pt": "O título era: {}"},
        "name": {"en": "The specification has another name: {}", "es": "La especificación cambia de nombre: {}", "pt": "A especificação muda de nome: {}"}}


def gone(text, lang, how="gone"):
    """A line that the specification had and no longer has: without saying so, it reads as something that is proposed. ``how``: "out" when it
    said that this was no part of it, "title" of a requirement that has another one now, and "name" of the specification itself."""
    return GONE[how][lang if lang in LANGUAGES else "en"].format(text)


DECIDES = {"new": {"en": "Decision: {}", "es": "Decisión: {}", "pt": "Decisão: {}"},
           "was": {"en": "Until now it was decided: {}", "es": "Hasta ahora estaba decidido: {}", "pt": "Até agora estava decidido: {}"},
           "out": {"en": "No longer decided: {}", "es": "Deja de estar decidido: {}", "pt": "Deixa de estar decidido: {}"},
           "gone": {"en": "It no longer says: {}", "es": "Deja de decir: {}", "pt": "Deixa de dizer: {}"}}


def decides(how, text, lang):
    """A line of a decision, said as what it is. ``how``: "new" what is decided, "was" what was until now, "out" what is decided no longer, and
    "gone" something that it said."""
    return DECIDES[how][lang if lang in LANGUAGES else "en"].format(text)


OUTSIDE = {"en": "Out of scope: {}", "es": "Queda fuera: {}", "pt": "Fica de fora: {}"}


def told(lines, outside, lang, decided=()):
    """What a person has to read, as the assistant is given it: what a specification leaves out says so, or it reads as one more thing that will
    be done, and what is ``decided`` says that it is. It is only how it is given: each assistant says it in its way, and their yes is to the same lines."""
    said = tuple(its.format("") for its in OUTSIDE.values())
    return [OUTSIDE[lang if lang in LANGUAGES else "en"].format(line) if line in (outside or ()) and not line.startswith(said) else
            decides("new", line, lang) if line in (decided or ()) else line for line in lines]


NO_TEST = {"en": "no test", "es": "sin prueba", "pt": "sem teste"}


def word(text, lang):
    """A couple of words that go inside what they read."""
    return {"no test": NO_TEST}[text][lang if lang in LANGUAGES else "en"]


def asks(question, lang):
    return QUESTIONS[question][lang if lang in LANGUAGES else "en"]


LONGEST_TOOL, MOST_WORDS = 40, 3


def with_what(text):
    """The name of what somebody looks with, without what they will look at or saw with it: it is said again in each proposal."""
    name = re.split(r"[:;,(\n]|\.\s| [-–—] ", str(text or "").strip(), maxsplit=1)[0].strip(" .")
    return name if 0 < len(name) <= LONGEST_TOOL else None


def tool_name(text):
    """What somebody says that they look with, when it begins with a name: a few words, without what they will look at with it.
    A sentence about what to look at is no name, and its first words are not taken for one."""
    name = with_what(text)
    return name if name and len(name.split()) <= MOST_WORDS else None


def _tool(said, lang):
    return with_what(said.get("with")) or {"es": "un navegador", "pt": "um navegador"}.get(lang, "a browser")


# What a proposal adds when it says another thing than what they chose: their yes to it is what changes it.
WAS = {
    "assistant": {"en": "It changes what you chose: until now I looked at it, with {}.", "es": "Cambia lo que elegiste: hasta ahora lo miraba yo, con {}.",
                  "pt": "Muda o que você escolheu: até agora eu olhava, com {}."},
    "person": {"en": "It changes what you chose: until now you looked at it yourself.", "es": "Cambia lo que elegiste: hasta ahora lo mirabas tú.",
               "pt": "Muda o que você escolheu: até agora você mesmo olhava."},
}


def looks(said, lang):
    """The sentence that says who looks at what no test proves and, when a person had chosen another thing, that it changes."""
    lang = lang if lang in LANGUAGES else "en"
    text = LOOKS[said["by"]][lang].format(_tool(said, lang))
    return text + (" " + WAS[said["was"]["by"]][lang].format(_tool(said["was"], lang)) if said.get("was") else "")


CODE = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)(?:^ {0,3}\1[`~]*[ \t]*$|\Z)|(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\3(?!`)")
# What a message can hold and nobody reads: comments, what is folded, the marks of HTML, the address and the title of a link, a picture.
_WHERE = r"""\((?>[^()\\"']|\\.|"(?>[^"\\]|\\.)*"|'(?>[^'\\]|\\.)*'|\([^()]*\))*+\)"""  # the address and the title of a link
_TAG = r"""</?[a-zA-Z](?>[^<>"']|"[^"]*"|'[^']*')*+>"""
HIDDEN = tuple((re.compile(pattern), there) for pattern, there in (
    (r"(?s)<!--.*?(?:-->|\Z)", " "), (r"(?is)<(details|style|script|template|title)\b.*?(?:</\1>|\Z)", " "),
    # An element with something that can take it away from who reads: it is not worth to know which.
    (r"""(?is)<([a-z][\w-]*)\b(?=[^<>]*\b(?:hidden|style|class|width|height|color|size)\b)(?>[^<>"']|"[^"]*"|'[^']*')*+>.*?(?:</\1>|\Z)""", " "),
    (rf"!\[[^\]]*\](?:{_WHERE}|\[[^\]]*\])?", " "), (rf"\[([^\]]*)\](?:{_WHERE}|\[[^\]]*\])", r"\1"),
    (r"(?m)^[ \t>*+-]*(?:\d+[.)][ \t]+)?\[[^\]]+\]:.*(?:\n[ \t>]*[\"'(].*)?$", " "), (_TAG, " ")))


def _seen(text, *, marked=False):
    """What a person reads of a message: what is code is there as it is. A few words of code are part of their line, and a block
    of it has its own lines. ``marked``: with what says where each block begins and ends."""
    out, at = [], 0
    for match in CODE.finditer(text):
        out += [_plain(text[at:match.start()]), f"\n{match[0 if marked else 2]}\n" if match[2] is not None else match[4]]
        at = match.end()
    return "".join([*out, _plain(text[at:])])


def _plain(text):
    for pattern, there in HIDDEN:
        text = pattern.sub(there, text)
    return text


def visible(line):
    """A line to repeat word for word, with what a page would hide of it (a tag, an address) written as code."""
    out, at = [], 0
    for match in CODE.finditer(line):
        out += [_as_code(line[at:match.start()]), match[0]]
        at = match.end()
    return "".join([*out, _as_code(line[at:])])


def _as_code(text):
    return re.sub(rf"<!--|{_TAG}|!?\[[^\]]*\](?:{_WHERE}|\[[^\]]*\])", lambda m: f"`{m[0]}`", text)


# How a text is laid out, and never what it says: the marks of a list, a heading or a quotation where a line starts, those of
# emphasis around words, and every kind of quote. A sign inside what is said is none of these.
_LAID_OUT = re.compile(r"(?m:^[ \t>]*(?:#{1,6}|[-+*•]|\d+[.)])[ \t]+|^[ \t]*>+)|(?<![\w*_~])(?:\*{1,3}|_{1,3}|~~)(?=[^\s*_~])|(?<=[^\s*_~])(?:\*{1,3}|_{1,3}|~~)(?![\w*_~])|"
                       r"[`\"'«»“”‘’]|(?<!\S)\|(?!\S)")
_STOPS = re.compile(r"[.,;:]+(?=\s|$)")  # after a word, and not inside a number or a name


def _flat(text):
    """A text without how it is written: neither its marks, nor its quotes, nor the stops after its words, nor its spaces. What
    may change what it says stays as it is: a sign, a comparison, what is inside a number or a name, the marks of a question."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(_STOPS.sub(" ", _LAID_OUT.sub(" ", text)).split())


def ends_asking(message, question):
    """Whether a message ends with the question of this decision, in any of its languages."""
    end = " " + _flat(_seen(str(message or ""))[-400:]).rstrip(" )")
    return any(end.endswith(before + _flat(text)) for text in QUESTIONS[question].values() for before in " (")


def ours(args):
    """Whether a tool of the client that asks questions is given one of these: they are answered in the chat, where it is known
    who wrote and what they had been shown."""
    texts = [str(q[key]) for q in args.get("questions") or [] if isinstance(q, dict) for key in ("question", "title") if q.get(key)] if isinstance(args, dict) and isinstance(args.get("questions"), list) else []
    return any(ends_asking(text, question) for text in texts for question in QUESTIONS)


def lacks(message, must):
    """What a person had to be shown and is not in the message, as it is written."""
    def left(said, must):
        # Its words, and not the end of another one. A `>` that begins it is part of what it says, as in a list, and not the mark of a quote.
        return [text for text in must if f" {_flat(f'- {text}' if text.lstrip().startswith('>') else text)} " not in f" {said} "]

    if not (lines := left(_flat(_seen(str(message or ""))), must)):
        return []
    from .decisions import each

    # Said as a page says it: each thing by itself, below the title or the line that introduces them all.
    return left(" ".join(map(_flat, each(re.sub(r"(?m)^[ \t]*>[ \t]?", "", _seen(str(message), marked=True))))), lines)


LONGEST_MESSAGE = 20_000  # of its end


class Message:
    """The last words of a response. Whoever follows the work can ask two things of them, and never read them."""

    __slots__ = ("_text",)

    def __init__(self, text):
        self._text = str(text or "")[-LONGEST_MESSAGE:]

    def ends_asking(self, question):
        return ends_asking(self._text, question)

    def lacks(self, must):
        return lacks(self._text, must)

    def says(self, lines):
        """Whether these lines, and nothing else, go just before the question at its end: each one by itself, or all in one."""
        rows = [row for text in _seen(self._text).split("\n") if (row := _flat(text))]
        last, lines = rows.pop() if rows else "", [*map(_flat, lines)]
        asked = next((text for its in QUESTIONS.values() for text in map(_flat, its.values()) if last.endswith(text)), "")
        rows += [rest] if (rest := last[:len(last) - len(asked)].rstrip(" (")) else []
        return bool(lines) and (sorted(rows[-len(lines):]) == sorted(lines) or rows[-1:] == [" ".join(lines)])


# The most that is read of the file of a session, from its end, to find who wrote a message.
FARTHEST = 64 * 1024 * 1024


def _backwards(path):
    """The lines of a file, the last one first."""
    with open(path, "rb") as stream:
        at, rest = stream.seek(0, os.SEEK_END), b""
        stop = max(0, at - FARTHEST)
        while at > stop:
            size = min(1 << 20, at - stop)
            at -= size
            stream.seek(at)
            first, *lines = (stream.read(size) + rest).split(b"\n")
            yield from reversed(lines)
            rest = first
        yield rest


PERSON, OTHER, LATER, SILENT, UNKNOWN = "person", "other", "later", "silent", "unknown"


def _claude(payload):
    """Claude Code writes in the file of the session who began each turn: `turnOrigin` is `human` for what a person wrote, and
    something else for the report of an agent, a scheduled message or another session. No document of it says so: a client that
    does not write it is one that does not tell."""
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        return OTHER  # `claude -p`: a program writes there
    path, turn, seen, plain = payload.get("transcript_path"), payload.get("prompt_id"), 0, 0
    if not isinstance(path, str) or not isinstance(turn, str) or not turn or not os.path.isfile(path):
        return UNKNOWN
    with suppress(OSError):
        for line in _backwards(path):
            if b'"promptId"' not in line or b'"type":"user"' not in line.replace(b" ", b"")[:4000] and b'"user"' not in line:
                continue
            with suppress(ValueError, AttributeError):
                entry = json.loads(line)
                if entry.get("type") != "user" or entry.get("isSidechain"):
                    continue
                if "turnOrigin" not in entry:  # a result of a tool, or a client that does not say it
                    plain += isinstance((entry.get("message") or {}).get("content"), str) and not entry.get("isMeta")
                    if plain > 2:
                        break
                    continue
                seen += 1
                if entry.get("promptId") == turn:
                    program = str(entry.get("entrypoint") or "").startswith("sdk-")
                    return PERSON if entry["turnOrigin"] == "human" and not entry.get("isMeta") and not program else OTHER
                if seen > 7:
                    break
    return LATER if seen else SILENT if plain else UNKNOWN  # LATER: it writes it, and that of this message is not there yet


def _codex(payload):
    """Codex does not say who wrote a message. It says that a session is that of a person, and that a message is of one of its
    agents. What a program sends to the session of a person looks the same: it is told in the documentation."""
    path = payload.get("transcript_path")
    if payload.get("agent_id") or payload.get("agent_type"):
        return OTHER  # it writes to its own agent, in the session of the person
    if not isinstance(path, str) or not os.path.isfile(path):
        return UNKNOWN
    with suppress(OSError, ValueError, AttributeError), open(path, encoding="utf-8", errors="replace") as lines:
        first = json.loads(next(lines, "{}"))
        its = first.get("payload") or {}
        if first.get("type") == "session_meta":
            return PERSON if its.get("thread_source", "user") == "user" and its.get("source") in ("cli", "vscode") else SILENT
    return UNKNOWN


def author(client, payload):
    """Who wrote the message of this turn: PERSON, OTHER, LATER when the client has not written it down yet, SILENT when it does
    not tell, or UNKNOWN when nothing of it is there."""
    return (_claude if client == "claude" else _codex)(payload)
