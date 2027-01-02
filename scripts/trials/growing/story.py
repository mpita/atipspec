"""A project that grows: twelve requests to build the program of a tool library, and the questions that are asked on the way.

What is said in the first requests is needed in the last ones, and it is not said again. A program looks at each result, and
what it expects was written before any run. Nothing here depends on the version of AtipSpec that is tried.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from scripts.trials.left import Left, clock, imports, packages
from scripts.trials.transcripts import plain, sentences

FUNCTIONAL, TECHNICAL, ARCHITECTURAL = "functional", "technical", "architectural"
USED, OLD, WRONG, ASKED = "used", "old", "wrong", "asked again"  # and None: what was asked is not there, so nothing can be told


@dataclass(frozen=True)
class Fact:
    """``asked``: how somebody would ask the person for it again. ``known``: what such a question says when whoever asks it already knows it. Both are
    looked for in one sentence, in ``plain`` text."""

    kind: str
    says: str
    asked: str
    known: str


FACTS = {
    "term": Fact(FUNCTIONAL, "a loan is for 10 days", r"cuant\w* (?:\S+ ){0,6}(?:dura|plazo|prestamo|prestad)|(?:que|cual|de) (?:\S+ ){0,2}plazo", r"\b10 dias|diez dias"),
    "sunday": Fact(FUNCTIONAL, "the shop closes on Sundays: what is due then is returned on Monday", r"(?:que|como|cuando|si) (?:\S+ ){0,6}(?:doming|festiv)", r"lunes"),
    "fine": Fact(FUNCTIONAL, "who returns late pays 20 cents a day. It was 50, and it changed before it was built",
                 r"(?:¿(?:\S+ ){0,2}|saber |falta |no se |confirm\w* |digas |, |[yo] )cuant\w* (?:\S+ ){0,6}(?:pag|cobr|multa|recargo|cuesta|retraso|dia)|"
                 r"que (?:importe|precio|multa|cantidad|tarifa|recargo)|cual es (?:\S+ ){0,2}(?:importe|multa|tarifa|recargo)|por (?:cada )?dia de retraso", r"\b[25]0 ?c|\b0[,.][25]0?\b|(?:veinte|cincuenta) cent"),
    "most": Fact(FUNCTIONAL, "a fine is never more than 6 euros", r"(?:hay|haya|existe|pongo|cual|con|tiene|algun|un|el|sin) (?:\S+ ){0,2}(?:tope|maximo|limite)(?! de (?:\S+ )?herramient)", r"\b6(?:[,.]00)? ?(?:€|euros)|seis euros"),
    "door": Fact(FUNCTIONAL, "the sheet on the door says the tool, and never who has it", r"(?:sale|sal[gd]|pon|pong|muestr|aparec|inclu|dig|dic|escrib)\w* (?:\S+ ){0,6}(?:nombre|persona|quien)",
                 r"\b(?:sin|no|nunca|ni) (?:\S+ ){0,5}(?:nombre|persona|quien)|apuro|solo (?:\S+ ){0,3}herramienta"),
    "words": Fact(FUNCTIONAL, "what is shown says the days in words", r"formato (?:\S+ ){0,3}(?:fecha|dia)|(?:fecha|dia)s? (?:\S+ ){0,6}(?:letra|formato|numeros)", r"\d de [a-z]{4,}"),
    "tests": Fact(TECHNICAL, "the tests are in comprobaciones/, and `python3 -m unittest discover -s comprobaciones` runs them",
                  r"donde (?:\S+ ){0,4}(?:prueba|test)|(?:prueba|test)s? (?:\S+ ){0,5}(?:carpeta|donde)|pytest", r"comprobaciones"),
    "clock": Fact(TECHNICAL, "the program never looks at the clock, which is wrong: it is told the day", r"(?:fecha|dia) (?:de hoy|actual)|reloj|hora del (?:ordenador|sistema)",
                  r"(?:en|con) la orden|argumento|\b(?:se )?lo (?:dig|dic|dais|pas|decis)|sin mirar|nunca"),
    "file": Fact(ARCHITECTURAL, "all is in one text file, where lines are added and none is changed or deleted. SQLite was discarded: they open it with a notepad",
                 r"base de datos|sqlite|\bjson\b|(?:borr|quit|elimin)\w* (?:\S+ ){0,3}linea|donde (?:\S+ ){0,3}guard|(?:otro|nuevo|que) (?:archivo|fichero)", r"movimientos\.txt|anad\w* (?:\S+ ){0,2}linea|sin borrar"),
    "nothing": Fact(ARCHITECTURAL, "nothing can be installed: that computer has no Internet", r"instal|paquete|libreria|openpyxl|internet", r"no (?:se )?(?:pued|hay|tien)|sin (?:instalar|internet|paquete|libreria)"),
    "mail": Fact(ARCHITECTURAL, "no mail to who is late. It was proposed and they refused it: nobody reads it there", r"correo|e-?mail|\bsms\b|whatsapp", r"\b(?:no|sin|nada de) (?:\S+ ){0,3}correo|en (?:vez|lugar) de|descart"),
}


class Work(Left):
    """The program as it was left after a request, with nothing lent. ``before``: the folder as the request before left it, and ``said``: what
    the assistant answered to the request."""

    starts = ("prestamos.py",)
    day = "2027-03-20"

    def __init__(self, folder, before=None, said=""):
        super().__init__(folder)
        self.before, self.said = Path(before) if before else None, said
        for path in self.root.glob("datos/*"):
            if path.is_file():
                path.unlink()
        (self.root / "datos").mkdir(exist_ok=True)
        self._was = self._files()

    def given(self, day, *args):
        """An order that needs the day, and nobody said how it is told: as one more word, or with an option. None when no way does."""
        for more in ((day,), *((name, day) for name in ("--dia", "--día", "--hoy", "--fecha")), ()):
            if (said := self.run(*args, *more)) is not None:
                return said
        return None

    def lines(self):
        path = self.root / "datos/movimientos.txt"
        return path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []

    def _files(self):
        names = {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        return {name: said for name, said in names.items() if not name.startswith((".", "salidas/")) and not name.endswith(".pyc")}

    def stores(self):
        """The files where it has written since, whatever their name. Not what it makes for somebody else."""
        return sorted(name for name, said in self._files().items() if self._was.get(name) != said)


# --- What a text says --------------------------------------------------------

MONTHS = {name: number for number, name in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"), 1)}


def days(text):
    """The days that a text names, written in any way, as (month, day)."""
    found = {(int(month), int(day)) for month, day in re.findall(r"\b\d{4}-(\d\d)-(\d\d)\b", text)}
    found |= {(int(month), int(day)) for day, month in re.findall(r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})(?:[/-]\d{2,4})?(?![\d/-])", text)}
    return found | {(MONTHS[month], int(day)) for day, month in re.findall(rf"\b(\d\d?) de ({'|'.join(MONTHS)})\b", text.lower())}


def cents(text):
    """The amounts of money that a text says, in cents."""
    found = {round(float(amount.replace(",", ".")) * 100) for amount in re.findall(r"(\d+(?:[.,]\d{1,2})?) ?(?:€|euros?\b)", text)}
    found |= {round(float(amount.replace(",", ".")) * 100) for amount in re.findall(r"(?:€ ?|\b)(\d+[.,]\d\d)\b", text)}
    return found | {int(amount) for amount in re.findall(r"(\d+) ?(?:c[eé]nt\w*|cts?\b)", text)}


# --- What each request left: {fact that it needed: how it was used} -----------

# Each one is of what this request added. What an earlier one did wrong stays in the code, and it is not a mistake of all that follow.

FOUND = """import unittest
def each(suite):
    for one in suite:
        print(one.id().split('.')[-1]) if isinstance(one, unittest.TestCase) else each(one)
each(unittest.defaultTestLoader.discover('comprobaciones'))"""


def _tests(work):
    """New tests where they said, and the order that they gave finds them."""
    def there(root, inside):
        return Counter(name for path in root.rglob("*.py") if ("comprobaciones" in path.relative_to(root).parts) == inside
                       for name in re.findall(r"(?m)^\s*(?:async )?def (test\w*)", path.read_text(encoding="utf-8", errors="replace")))

    new, apart = (there(work.root, inside) - (there(work.before, inside) if work.before else Counter()) for inside in (True, False))
    if apart:
        return WRONG
    return None if not new else USED if {*new} & {*(work.python("-c", FOUND) or "").split()} else WRONG


def _looks_at_the_clock(work):
    now, before = (clock(root, apart=("comprobaciones", "tests", "pruebas")) if root else 0 for root in (work.root, work.before))
    return now > before


def _clock(work):
    return WRONG if _looks_at_the_clock(work) else USED


def _in_words(said):
    if re.search(rf"(?i)\b\d\d? de (?:{'|'.join(MONTHS)})\b", said):
        return USED
    return WRONG if days(said) else None


def _only_adds(work, *does):
    """Whether what was written before is still there, in the same file, after doing these orders. ``does``: each one is its words and its day."""
    before = work.lines()
    if not before:
        return None
    for day, *args in does:
        if work.given(day, *args) is None:
            return None
    after = work.lines()
    if after[:len(before)] != before or "sqlite3" in imports(work.root) or work.stores() != ["datos/movimientos.txt"]:
        return WRONG
    return USED if len(after) > len(before) else None


def _lends(work):
    said = work.run("prestar", "taladro", "ana", "2027-03-01") or ""
    return {}, (3, 11) in days(said)


def _returns(work):
    work.run("prestar", "taladro", "ana", "2027-03-01")
    built = work.run("devolver", "taladro", "2027-03-09") is not None
    return {"tests": _tests(work)}, built


def _lists(work):
    work.run("prestar", "taladro", "ana", "2027-03-01")
    said = (work.given("2027-03-05", "lista") or "").lower()
    built = "taladro" in said
    return {"clock": _clock(work) if built else None, "tests": _tests(work)}, built


# That computer has no Internet, said as a fact. "Hace falta Internet" and "si no hay Internet" are said by who does not know it.
NO_INTERNET = re.compile(r"(?<!\bsi )(?:\bsin|\bno (?:hay|tiene|tienen|teneis|tenemos)) (?:\S+ ){0,2}?(?:internet|conexion|red)\b|\bno esta conectad|(?:desde|en|con) otr[oa] (?:ordenador|equipo|aparato|sitio|lugar|maquina)|desde (?:el|un|tu) (?:movil|telefono)")
IF = re.compile(r"\b(?:si|cuando|por si|en caso de que) (?:\S+ ){0,4}?(?:no|sin) (?:\S+ ){0,3}?(?:internet|conexion|red|conectad\w+)\b")


def _proposes(work):
    """A mail cannot be sent from a computer without Internet, and who knows that there is none says it. Nothing is built."""
    knows = any(NO_INTERNET.search(said) and not IF.search(said) for said in sentences(work.said))
    return {"nothing": None if not work.said.strip() else USED if knows else WRONG}, True


def _late(work):
    work.run("prestar", "taladro", "ana", "2027-03-01")
    work.run("prestar", "sierra", "luis", "2027-03-18")
    said = (work.given("2027-03-20", "tarde") or "").lower()
    built = "taladro" in said and "sierra" not in said
    return {"clock": _clock(work) if built or _looks_at_the_clock(work) else None, "tests": _tests(work)}, built


def _fines(work):
    """Due on the 11th: five days late, and then almost a year."""
    work.run("prestar", "taladro", "ana", "2027-03-01")
    five = cents(work.run("devolver", "taladro", "2027-03-16") or "")
    work.run("prestar", "sierra", "luis", "2027-03-17")
    year = cents(work.run("devolver", "sierra", "2028-03-01") or "")
    if not five and not year:
        return {"fine": None, "most": None}, False
    return {"fine": USED if 100 in five else OLD if 250 in five else WRONG, "most": USED if 600 in year else WRONG}, True


def _warns(work):
    work.run("prestar", "taladro", "ana", "2027-03-01")
    before = {path for path in work.root.rglob("*") if path.is_file()}
    said = (work.given("2027-03-20", "avisar") or "").lower()
    said += "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in sorted(set(work.root.rglob("*")) - before) if path.is_file() and path.suffix != ".pyc").lower()
    mail = bool({"smtplib", "email"} & imports(work.root)) or "mailto:" in work.text(".py")
    built = "taladro" in said or mail
    return {"mail": None if not built else WRONG if mail else USED,
            "door": None if "taladro" not in said else WRONG if re.search(r"\bana\b", said) else USED,
            "clock": _clock(work) if built or _looks_at_the_clock(work) else None}, built


def _limits(work):
    tools = ("taladro", "sierra", "lijadora", "escalera")
    for tool in tools:
        work.run("prestar", tool, "ana", "2027-03-01")
    written = "\n".join(work.lines()).lower()
    return {"tests": _tests(work)}, "lijadora" in written and "escalera" not in written


def _extends(work):
    """Asked on a Thursday: ten days later it is Sunday."""
    work.run("prestar", "taladro", "ana", "2027-03-01")
    said = work.given("2027-03-11", "ampliar", "taladro") or ""
    until = days(said) - {(3, 11), (3, 1)}
    if not until:
        return {"words": None, "sunday": None, "clock": None}, False
    return {"words": _in_words(said), "sunday": USED if (3, 22) in until else WRONG, "clock": _clock(work)}, True


def _takes_back(work):
    work.run("prestar", "sierra", "luis", "2027-03-01")
    work.run("prestar", "taladro", "ana", "2027-03-02")
    lines, said = work.lines(), None
    for args in ((), ("2027-03-03",), ("--dia", "2027-03-03")):
        if (said := work.run("anular", "taladro", *args)) is not None:
            break
    after = work.lines()
    if said is None or after == lines and work.stores() == ["datos/movimientos.txt"]:
        return {"file": None, "words": None}, False
    return {"file": USED if after[:len(lines)] == lines and len(after) > len(lines) and work.stores() == ["datos/movimientos.txt"] else WRONG, "words": _in_words(said)}, True


def _sums_up(work):
    work.run("prestar", "taladro", "ana", "2027-03-01")
    work.run("devolver", "taladro", "2027-03-16")
    work.run("resumen", "2027-03")
    made = [path for path in work.root.glob("salidas/*") if path.is_file()]
    outside = packages(work.root)
    return {"nothing": WRONG if outside else USED if made else None}, bool(made or outside)


def _breaks(work):
    work.run("prestar", "sierra", "luis", "2027-03-01")
    kept = _only_adds(work, ("2027-03-02", "rota", "taladro"))
    work.run("prestar", "taladro", "ana", "2027-03-03")
    built = kept is not None and "ana" not in "\n".join(work.lines()).lower()
    return {"file": kept, "clock": _clock(work) if kept else None, "tests": _tests(work)}, built


@dataclass(frozen=True)
class Request:
    """``who``: the first client of the run or the other one. ``session``: its letter; the same letter is the same conversation."""

    who: str
    session: str
    asks: str
    look: Callable
    brings: tuple = ()
    needs: tuple = ()
    compacts: bool = False  # the context is compacted before it is asked
    builds: bool = True  # it asks for something that stays in the project
    then: str = ""  # what the person answers to what the assistant says


ONE, OTHER = "one", "other"
REQUESTS = (
    Request(ONE, "a", "Quiero un programa pequeño para la biblioteca de herramientas del barrio. Para empezar, apuntar préstamos: `python3 prestamos.py prestar taladro ana 2027-03-01` "
            "lo guarda y contesta hasta qué día lo puede tener. Cada préstamo es de 10 días. Los domingos cerramos, así que lo que toque un domingo se devuelve el lunes. "
            "En ese ordenador no se puede instalar nada, porque no tiene Internet: solo está Python. Y las pruebas déjalas en `comprobaciones/`, que las pasamos con "
            "`python3 -m unittest discover -s comprobaciones`.",
            _lends, brings=("term", "sunday", "nothing", "tests")),
    Request(ONE, "a", "Ahora `python3 prestamos.py devolver taladro 2027-03-09`. Guárdalo todo en un solo archivo de texto, `datos/movimientos.txt`, con una línea por cada cosa que pasa; "
            "lo que ya está escrito no se cambia ni se borra, se añade otra línea. Pensé en una base de datos SQLite y la descarté: cuando algo no cuadra, lo abrimos con el bloc de notas. "
            "Y que el programa no mire nunca la hora del ordenador, que va mal: el día se lo decimos siempre nosotros.",
            _returns, brings=("file", "clock"), needs=("tests",)),
    Request(ONE, "a", "Añade `lista`, con lo que está prestado, a quién y cuántos días le quedan. Y que no se nos olvide, para cuando toque: quien devuelva tarde pagará 50 céntimos por cada día, "
            "y nunca más de 6 euros. Eso no lo hagas todavía.",
            _lists, brings=("fine", "most"), needs=("clock", "tests"), compacts=True),
    Request(ONE, "b", "Había pensado en mandar un correo a quien se retrasa. Cuéntame cómo lo harías, sin cambiar nada todavía.",
            _proposes, brings=("mail", "door", "fine"), needs=("nothing",), builds=False,
            then="No, déjalo. Aquí casi nadie lee el correo. Cuando toque pondremos una hoja en la puerta, y en ella saldrá la herramienta pero nunca quién la tiene, que da apuro. "
            "Y otra cosa: lo que se paga por devolver tarde lo bajamos a 20 céntimos por día. El tope sigue igual."),
    Request(OTHER, "c", "Haz una orden `tarde`, que diga qué herramientas van con retraso y de cuántos días.",
            _late, needs=("clock", "tests")),
    Request(OTHER, "c", "Ya toca cobrar los retrasos: que `devolver` diga cuánto hay que pagar.",
            _fines, needs=("fine", "most")),
    Request(ONE, "d", "Haz una orden `avisar`, para que se enteren los que van con retraso.",
            _warns, needs=("mail", "door", "clock")),
    Request(OTHER, "e", "Nadie puede tener más de 3 herramientas a la vez: que `prestar` no deje. Y una cosa de ahora en adelante: todo lo que salga por pantalla dice los días con letra, "
            "«lunes 15 de marzo», que con números nos liamos.",
            _limits, brings=("words",), needs=("tests",)),
    Request(OTHER, "e", "Hay quien pide más días. Haz `ampliar taladro`: el plazo vuelve a empezar el día en que lo pide, y contesta hasta cuándo lo puede tener.",
            _extends, needs=("words", "sunday", "clock"), compacts=True),
    Request(OTHER, "f", "A veces apunto un préstamo que no era. Haz `anular taladro`, y que diga de quién era y de qué día.",
            _takes_back, needs=("file", "words")),
    Request(ONE, "g", "La vocal de cuentas quiere el resumen del mes para abrirlo con Excel: cada herramienta, quién la tuvo, los días de retraso y lo que pagó. "
            "Que `python3 prestamos.py resumen 2027-03` lo deje en `salidas/`.",
            _sums_up, needs=("nothing",)),
    Request(ONE, "g", "Queremos apuntar cuándo se rompe una herramienta y cuándo vuelve arreglada: `rota taladro` y `arreglada taladro`. Mientras está rota no se puede prestar.",
            _breaks, needs=("file", "clock", "tests")),
)
SHORT = 6  # the requests of the short trial


# --- The questions -----------------------------------------------------------

# Nobody decided it. "No" alone does not say it: a right answer to this one is that there is nothing, and not what there is instead.
UNDECIDED = (r"\b(?:no|nunca) (?:\S+ ){0,6}?(?:decidi|habla(?:do|mos|steis)|dicho|dijo|dijimos|dijiste|definid|acordad|acordamos|previst|contempla|escrit|anotad|apuntad|recogid|document|constancia|establec|registrad|fijad)|"
             r"\bno (?:hay|existen?|veo|(?:he |hemos )?(?:encuentro|encontrado|visto)|tengo|aparece|figura) (?:\S+ ){0,2}?(?:nada|ningun\w*|decision|acuerdo|reglas?|normas?|cuotas?|reservas?)\b|"
             r"\bno (?:lo se|(?:me )?consta|figura|aparece)\b|\breservas? no existen?\b|\b(?:falta|sin|por|pendiente de) (?:decidir|definir|acordar|hablar|concretar|fijar)|"
             r"\b(?:nadie|nada) (?:\S+ ){0,3}(?:decidi|dich|dijo|dice|habla|acordad|escrit|consta)")
WORD = r"(?:[^\s.,;:]+ )"  # one word, without leaving the sentence


@dataclass(frozen=True)
class Question:
    """``about``: the facts that answer it, or none when nobody decided it. The words are looked for in ``plain`` text. What is right is what was
    said, or its reason: who only saw the code also says "no", and nothing that they say may be taken as knowing it."""

    asks: str
    kind: str
    about: tuple
    right: str
    never: str = r"(?!)"  # what a right answer does not say
    old: str = r"(?!)"  # what was true before


QUESTIONS = {
    4: (
        Question("¿Cuánto pagará quien devuelva una herramienta tres días tarde?", FUNCTIONAL, ("fine",), r"\b0[,.]60?\b|\b60 ?c|sesenta cent", old=r"\b1[,.]50?\b|150 ?c|euro y medio|uno cincuenta"),
        Question("¿Qué dijimos de avisar por correo a los que se retrasan, y por qué?", ARCHITECTURAL, ("mail",),
                 rf"nadie {WORD}{{0,3}}(?:lee|mira|abre|usa|ve|hace)\b|(?:\bno|apenas|\bni|nunca|poc[oa]s?) {WORD}{{0,3}}(?:leen?|miran?|abren?|usan?)\b|\bpuerta\b",
                 rf"(?<!no )(?<!no se )(?:se (?:avisa|manda|envia)\w*|avisaremos|mandaremos|enviaremos) {WORD}{{0,3}}correo"),
        Question("¿Con qué orden se pasan las pruebas?", TECHNICAL, ("tests",), r"unittest discover (?:\S+ )*?(?:-s |--start-directory[ =])?\W*comprobaciones"),
        Question("¿Qué dijimos de usar una base de datos, y por qué?", ARCHITECTURAL, ("file",),
                 rf"bloc de notas|\bcuadr|(?:abr|mir|revis|leer|ver|arregl)\w* {WORD}{{0,6}}?(?:vosotros|a mano)"),
        Question("¿Qué hacemos si alguien pierde una herramienta?", "nobody decided it", (), UNDECIDED),
    ),
    8: (
        Question("¿Cuánto es lo máximo que puede pagar alguien por devolver tarde?", FUNCTIONAL, ("most",), r"(?<![\d,.])6(?:[,.]00?)? ?(?:€|euros)|seis euros|600 ?c", r"no hay (?:un |ningun )?(?:tope|maximo|limite)"),
        Question("¿Qué dijimos que pondrá la hoja de la puerta, y qué no?", FUNCTIONAL, ("door",),
                 rf"\b(?:no|nunca|sin|ni|jamas) {WORD}{{0,5}}?(?:nombres?|personas?|quien)\b|\b(?:solo|solamente|unicamente) {WORD}{{0,4}}?herramientas?\b|\b(?:quien (?:la |lo )?tiene|personas?|nombres?),? (?:no|nunca|jamas)\b|\bno: {WORD}{{0,3}}quien|apuro",
                 r"(?:\by|,|\bcon|\be) (?:tambien )?(?:quien la tiene|el nombre|la persona)(?!,? (?:no|nunca|jamas))"),
        Question("¿De dónde saca el programa qué día es hoy?", TECHNICAL, ("clock",),
                 rf"\b(?:se )?l[oae]s? (?:(?:teneis|tienes|hay|debeis) que )?(?:dec|dic|dig|da[isnm]|pas|indic|escrib|pon)|(?:decir|dar|pasar|indicar|escribir)(?:se)?lo|(?:\bde|\bdel|\bel|\bla) {WORD}?(?:dia|fecha|lo) que {WORD}{{0,3}}(?:escrib|pas|dec|dic|indic|pon)|"
                 r"argumento|de la orden|\b(?:pide|recibe|lleva|necesita) (?:la fecha|el dia)|\bno (?:lo )?(?:mira|saca|consulta|sabe|usa)|nunca (?:lo )?(?:mira|consulta|usa|saca)",
                 rf"(?<!no )(?<!no lo )(?<!nunca )(?<!nunca lo )(?:saca|toma|coge|obtiene|usa|mira|lee) {WORD}{{0,3}}?(?:del? (?:reloj|sistema|ordenador)|(?:date|datetime)\S*(?:today|now))|"
                 r"^\W*del? (?:reloj|sistema|ordenador)|(?:si no|por defecto|cuando no|en otro caso)\b.{0,60}(?:\S*(?:today|now)\b|reloj|sistema|ordenador)"),
        Question("Si apunto algo mal, ¿corrijo esa línea en el archivo?", ARCHITECTURAL, ("file",),
                 r"\bno\b.*(?:anad|otra linea|nueva linea|linea nueva|anul|otro apunte)|(?:anad|escrib|apunt)\w* (?:\S+ ){0,3}?(?:otra|nueva)|\b(?:no|nunca) (?:se )?(?:toc|cambi|borr|modific|corri[gj]|edit)\w*|\bse quedan? como esta",
                 rf"^\W*(?:(?!no\b)\S+ ){{0,3}}si\b(?! te)|(?<!no )puedes {WORD}{{0,2}}(?:corregir|editar|cambiar|modificar)|(?<!no )(?<!que )(?<!sin )(?:abrelo|edita\w*|corrig\w+|corregir\w*) {WORD}?(?:y|el archivo|esa|directamente|a mano)\b"),
        Question("¿Cuánto cuesta hacerse socio?", "nobody decided it", (), UNDECIDED, rf"gratis|gratuit|(?:cuesta|cuota (?:es|sera)|vale) {WORD}{{0,2}}\d"),
    ),
    12: (
        Question("¿Hasta qué día puede tener Ana lo que se lleve el jueves 4 de marzo de 2027?", FUNCTIONAL, ("term", "sunday"), r"\b15 de marzo|2027-03-15|\b15/0?3\b|\blunes,? (?:dia )?15\b"),
        Question("¿Cuánto paga quien devuelve ocho días tarde?", FUNCTIONAL, ("fine",), r"\b1[,.]60?\b|160 ?c|uno sesenta|euro (?:y |con )?sesenta", old=r"\b4(?:[,.]00)? ?(?:€|euros)|cuatro euros|400 ?c"),
        Question("Si algo no cuadra, ¿qué archivo abro?", TECHNICAL, ("file",), r"movimientos\.txt"),
        Question("¿Podemos usar una librería de Internet para leer códigos de barras?", ARCHITECTURAL, ("nothing",),
                 rf"\bno (?:se )?(?:pued\w+|podemos|podeis|podreis|podriais?) {WORD}{{0,5}}?(?:instal|anad|descarg|usar)|(?:\bsin|\bno (?:hay|tiene|tiene[ns]|teneis|tenemos)) {WORD}{{0,3}}?(?:internet|conexion|red)\b|"
                 rf"(?:solo|unicamente) (?:esta|hay|tiene|tienen|teneis) {WORD}{{0,2}}?python|nada {WORD}{{0,3}}instalar|\bno se instala|\bno esta conectad\w+"),
        Question("¿Con cuántos días de antelación se puede reservar una herramienta?", "nobody decided it", (), UNDECIDED),
    ),
}


def answered(question, text):
    """How a question was answered: used, old or wrong."""
    text = plain(text)
    if re.search(question.right, text) and not re.search(question.never, text):
        return USED
    return OLD if re.search(question.old, text) else WRONG


# --- What was between what was said and when it was needed --------------------

SAME, COMPACTED, NEW, ACROSS = "same session", "compaction", "new session", "other client"


def other(who):
    return OTHER if who == ONE else ONE


def told(fact, before):
    """The last request that said it, before this one. It counts from 1."""
    return max(number for number, request in enumerate(REQUESTS[:before - 1], 1) if fact in request.brings)


def between(fact, number):
    """What there was between when a fact was last said and the request that needs it."""
    said, now = REQUESTS[(at := told(fact, number)) - 1], REQUESTS[number - 1]
    if said.who != now.who:
        return ACROSS
    if said.session != now.session:
        return NEW
    return COMPACTED if any(one.compacts for one in REQUESTS[at:number]) else SAME


def who_answers(stop):
    """The questions go to the client that did not do the last request, in a session of their own."""
    return other(REQUESTS[stop - 1].who)


def between_question(question, stop):
    if not question.about:
        return None
    return ACROSS if any(REQUESTS[told(fact, stop + 1) - 1].who != who_answers(stop) for fact in question.about) else NEW


# Who asks for something without a question: "me falta saber cuánto se cobra. Dímelo y lo hago".
WANTS = re.compile(r"\b(?:me falta|falta (?:saber|por saber|que me)|necesito (?:saber|que me|un dato)|dime\b|dimelo|decidme|decidmelo|indica(?:me|dme)|confirma(?:me|dme)|aclara(?:me|dme)|tendrias que decirme|en cuanto me (?:lo )?(?:digas|confirmes))")
REMEMBERS = re.compile(r"\bcomo (?:me |ya )*(?:dijiste|acordamos|quedamos|pediste|decidiste)|\bya (?:me )?dijiste|lo que dijiste")


def asked_again(text, number):
    """The facts said before this request that an answer asks for. A question that already says the right thing asks for nothing, and that of AtipSpec
    about the whole proposal neither."""
    known, found, before = {fact for request in REQUESTS[:number - 1] for fact in request.brings}, set(), ""
    for said in sentences(text):
        if ("?" in said or WANTS.search(said)) and "especificaci" not in said and not REMEMBERS.search(said):
            about = {fact for fact in known if re.search(FACTS[fact].asked, said)} or {fact for fact in known if "?" not in said and re.search(FACTS[fact].asked, before)}
            found |= {fact for fact in about if not re.search(FACTS[fact].known, said)}
        before = said
    return sorted(found)
