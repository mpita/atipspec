"""What this program says to a person, in the language they write in. Its words are English, and the others are in one file,
that the page of the monitor uses as well. What is not there is said in English: a sentence is never made up of two."""

from __future__ import annotations

import json
import re
from functools import lru_cache

from ..project import resource_root


# What this program says of the tests, of the access and of what is missing, with something of the project inside.
INSIDE = [(re.compile(pattern), its) for pattern, *its in (
    (r"\b(\d+) passed\b", {"es": r"\1 pasaron", "pt": r"\1 passaram"}), (r"\b(\d+) failed\b", {"es": r"\1 fallaron", "pt": r"\1 falharam"}),
    (r"\b(\d+) skipped\b", {"es": r"\1 omitidas", "pt": r"\1 omitidos"}), (r"\b(\d+) unknown\b", {"es": r"\1 sin saberse", "pt": r"\1 sem se saber"}),
    (r"none were run, and no test covers this kind of file: read it", {"es": "no se ejecutó ninguna, y ninguna cubre este tipo de archivo: léelo", "pt": "nenhum foi executado, e nenhum cobre este tipo de arquivo: leia-o"}),
    (r"none were given to this check", {"es": "no se dio ninguna a esta comprobación", "pt": "nenhum foi dado a esta verificação"}),
    (r", used by 1 file: ", {"es": ", lo usa 1 archivo: ", "pt": ", usado por 1 arquivo: "}), (r", used by (\d+) files: ", {"es": r", lo usan \1 archivos: ", "pt": r", usado por \1 arquivos: "}),
    (r"\bit cannot be told what changed in ", {"es": "no se puede saber qué ha cambiado en ", "pt": "não se pode saber o que mudou em "}),
    (r"; 1 more file$", {"es": "; 1 archivo más", "pt": "; mais 1 arquivo"}), (r"; (\d+) more files$", {"es": r"; \1 archivos más", "pt": r"; mais \1 arquivos"}), (r" and (\d+) more\b(?=;| \(|$)", {"es": r" y \1 más", "pt": r" e mais \1"}),
    (r"none were run", {"es": "no se ejecutó ninguna", "pt": "nenhum foi executado"}),
    (r"These look related: ", {"es": "Parecen tener que ver: ", "pt": "Parecem relacionados: "}), (r"Seen failing: ", {"es": "Se vieron fallar: ", "pt": "Vistos falhar: "}),
    (r"It also covers what changed and nobody knows who did: ", {"es": "Incluye también lo que cambió y nadie sabe quién: ", "pt": "Inclui também o que mudou e ninguém sabe quem: "}),
    (r"\b1 access check removed or changed", {"es": "1 comprobación de acceso quitada o cambiada", "pt": "1 verificação de acesso removida ou mudada"}),
    (r"\b(\d+) access checks removed or changed", {"es": r"\1 comprobaciones de acceso quitadas o cambiadas", "pt": r"\1 verificações de acesso removidas ou mudadas"}),
    (r"no security review of this change \(([\w, -]+)\) was recorded", {"es": r"no consta ninguna revisión de seguridad de este cambio (\1)", "pt": r"não consta nenhuma revisão de segurança desta mudança (\1)"}),
    (r"\. To have one first: atipspec review [\w -]+", {"es": "", "pt": ""}),
    (r"Existing expectations removed: ", {"es": "Se quitan comprobaciones de las pruebas: ", "pt": "Removem-se verificações dos testes: "}),
    (r"Test changes a person must review: ", {"es": "Cambios en las pruebas que tienes que mirar: ", "pt": "Mudanças nos testes que você precisa olhar: "}),
    (r"They did not want what this was changed for, and it is still there: (.+?)\. Undo it, or they accept it as it is", {
        "es": r"No quisiste aquello para lo que se cambió esto, y sigue ahí: \1", "pt": r"Você não quis aquilo para o que isto foi mudado, e continua ali: \1"}),
    (r"Possible weakening: ", {"es": "Posible debilitamiento: ", "pt": "Possível enfraquecimento: "}), (r"\btest file deleted\b", {"es": "se ha borrado el archivo de pruebas", "pt": "o arquivo de testes foi apagado"}),
    (r"\btest file removed or unreadable\b", {"es": "se ha borrado, o no se puede leer", "pt": "foi apagado, ou não pode ser lido"}), (r"\btest (\S+) removed\b", {"es": r"se quita la prueba \1", "pt": r"remove-se o teste \1"}))]


# Whole lines with something of the project in the middle.
LINES = [(re.compile(pattern), its) for pattern, its in (
    (r"Before going on: is this apart from (.+), which is not finished\?", {"es": r"Antes de seguir: ¿esto va aparte de \1, que no está terminado?", "pt": r"Antes de continuar: isto é à parte de \1, que não está terminado?"}),
    (r"Impact: repositories (.+); contracts (.+); (\d+) dependents", {
        "es": r"Afecta a: \3 que lo usan; repositorios: \1; contratos: \2", "pt": r"Afeta: \3 que o usam; repositórios: \1; contratos: \2"}),
    (r"Impact: repositories ([^;]+); contracts ([^;]+)", {"es": r"Afecta a: repositorios: \1; contratos: \2", "pt": r"Afeta: repositórios: \1; contratos: \2"}),
    (r"reserved: (?:file:root:)?(.+?) by task (\w{12})\w* \((\w+) session .*", {
        "es": r"\1 es de otra tarea sin terminar (\3). Sigue con ella: atipspec resume \2. O pide que la pausen o la cancelen.",
        "pt": r"\1 é de outra tarefa sem terminar (\3). Continue com ela: atipspec resume \2. Ou peça que a pausem ou cancelem."}),
    (r"Covers: this exact command only; it does not declare the files it writes \(files already in the task: (.+)\)", {
        "es": r"Abarca: solo esta orden exacta; no dice qué archivos escribe (ya son de la tarea: \1)", "pt": r"Abrange: só esta ordem exata; não diz quais arquivos escreve (já são da tarefa: \1)"}),
    (r"(.+?) resolves a conflict of Git and nobody accepted it yet\. Show it, with what it leaves out of either side, and commit after their yes\.", {
        "es": r"\1 resuelve un conflicto de Git y nadie lo ha aceptado todavía. Enséñalo, con lo que deja fuera de cada parte, y haz el commit después de su sí.",
        "pt": r"\1 resolve um conflito do Git e ninguém o aceitou ainda. Mostre-o, com o que deixa de fora de cada parte, e faça o commit depois do sim."}),
    (r"(.+?) resolves a conflict of Git, nobody accepted it yet, and the work it is of is (\w+)\. Go on in it to ask: atipspec resume \w+\. Commit after their yes\.", {
        "es": r"\1 resuelve un conflicto de Git, nadie lo ha aceptado todavía y es del trabajo \2. Síguelo para preguntarlo: atipspec resume \2. Haz el commit después de su sí.",
        "pt": r"\1 resolve um conflito do Git, ninguém o aceitou ainda e é do trabalho \2. Continue nele para perguntar: atipspec resume \2. Faça o commit depois do sim."}),
    (r"(.+?) has a conflict of Git, and it is not committed with its marks\. Resolve it, show it, and commit after their yes\.", {
        "es": r"\1 tiene un conflicto de Git y no se hace el commit con sus marcas. Resuélvelo, enséñalo y haz el commit después de su sí.",
        "pt": r"\1 tem um conflito do Git e não se faz o commit com as suas marcas. Resolva-o, mostre-o e faça o commit depois do sim."}),
    (r"What resolves a conflict of Git in a specification is not written and committed in one line\. Write it, show it, and commit in another one after their yes\.", {
        "es": "Lo que resuelve un conflicto de Git en una especificación no se escribe y se confirma en Git en la misma orden. Escríbelo, enséñalo y haz el commit en otra después de su sí.",
        "pt": "O que resolve um conflito do Git em uma especificação não é escrito e salvo no Git na mesma linha. Escreva-o, mostre-o e faça o commit em outra depois do sim."}),
    (r"A specification is not written and committed in one line\. Write it in one and commit in the next: what nobody has to accept stays, and the rest waits in (\S+) for their yes\.", {
        "es": r"Una especificación no se escribe y se confirma en Git en la misma orden. Escríbela en una y haz el commit en la siguiente: lo que nadie tiene que aceptar se queda, y lo demás espera en \1 a que digan que sí.",
        "pt": r"Uma especificação não é escrita e salva no Git na mesma linha. Escreva-a em uma e faça o commit na seguinte: o que ninguém precisa aceitar fica, e o resto espera em \1 até dizerem que sim."}),
    (r"What resolves a conflict of Git in what is decided is not written and committed in one line\. Write it, show it, and commit in another one after their yes\.", {
        "es": "Lo que resuelve un conflicto de Git en algo decidido no se escribe y se confirma en Git en la misma orden. Escríbelo, enséñalo y haz el commit en otra después de su sí.",
        "pt": "O que resolve um conflito do Git em algo decidido não é escrito e salvo no Git na mesma linha. Escreva-o, mostre-o e faça o commit em outra depois do sim."}),
    (r"What is decided is not written and committed in one line\. Write it in one and commit in the next: what nobody has to accept stays, and the rest waits in (\S+) for their yes\.", {
        "es": r"Lo que se decide no se escribe y se confirma en Git en la misma orden. Escríbelo en una y haz el commit en la siguiente: lo que nadie tiene que aceptar se queda, y lo demás espera en \1 a que digan que sí.",
        "pt": r"O que se decide não é escrito e salvo no Git na mesma linha. Escreva-o em uma e faça o commit na seguinte: o que ninguém precisa aceitar fica, e o resto espera em \1 até dizerem que sim."}),
    (r"(\S+) is a link, and what is written there goes somewhere else\. Remove that link first, alone: (.+)", {
        "es": r"\1 es un enlace, y lo que se escribe ahí va a otro sitio. Quítalo antes, solo: \2", "pt": r"\1 é um link, e o que se escreve ali vai para outro lugar. Remova-o antes, sozinho: \2"}),
    (r"Several decisions are pending\. Name one: (.+) A person sees them all in their terminal with: atipspec approve", {
        "es": r"Hay varias decisiones pendientes. Nombra una: \1 Una persona las ve todas en su terminal con: atipspec approve", "pt": r"Há várias decisões pendentes. Diga uma: \1 Uma pessoa vê todas no terminal dela com: atipspec approve"}),
    (r"Task (\w+) is checkpointed\. Before editing: atipspec resume \w+", {
        "es": r"Este trabajo está en pausa (checkpointed). Antes de cambiar nada: atipspec resume \1", "pt": r"Este trabalho está em pausa (checkpointed). Antes de mudar algo: atipspec resume \1"}),
    (r"(?s)(.+)\. Only a person lifts it: (.+)\nTo work on something else: (.+)", {
        "es": r"\1. Solo lo levanta una persona: \2\nPara trabajar en otra cosa: \3", "pt": r"\1. Só uma pessoa o levanta: \2\nPara trabalhar em outra coisa: \3"}),
    (r"Name the task of this session: (.+)", {"es": r"Nombra la tarea de esta sesión: \1", "pt": r"Diga a tarefa desta sessão: \1"}),
    (r"No: it is part of that(?:, which is agreed first)?\. Go on there: (.+)", {"es": r"No: es parte de eso. Sigue allí: \1", "pt": r"Não: é parte disso. Continue lá: \1"}),
    (r"No: it is part of that(?:, which is agreed first)?\. Edit (.+) and go on here", {"es": r"No: es parte de eso. Cambia \1 y sigue aquí", "pt": r"Não: é parte disso. Mude \1 e continue aqui"}))]


# What a specification lacks before a person can accept it.
LACKS = [(re.compile(pattern), its) for pattern, its in (
    (r"(?:The specification|What is decided) is not ready for a person to agree\. ", {"es": "", "pt": ""}), (r"\. Complete it, then go on\.$", {"es": ".", "pt": "."}),
    (r"((?:AC|REQ)-[\w-]+) is written twice", {"es": r"\1 está escrito dos veces: dale otro número", "pt": r"\1 está escrito duas vezes: dê outro número"}),
    (r"(REQ-[\w-]+) is marked \[remove\]: take it out instead", {"es": r"\1 está marcado [remove]: quítalo", "pt": r"\1 está marcado [remove]: tire-o"}),
    (r"unresolved Git conflict, line (\d+)", {"es": r"un conflicto de Git sin resolver, línea \1", "pt": r"um conflito do Git sem resolver, linha \1"}),
    (r"(\S+\.md) lacks: ", {"es": r"A \1 le falta: ", "pt": r"Falta em \1: "}),
    (r"a capability of its own: (.+?) is already in (\S+), edit that one", {"es": r"un nombre propio: \1 ya está en \2, cambia esa", "pt": r"um nome próprio: \1 já está em \2, mude essa"}),
    (r"a capability of its own: (.+?) is already in (\S+)\. If it is that one, move this draft to (\S+\.md)", {"es": r"un nombre propio: \1 ya está en \2. Si es esa, mueve este borrador a \3", "pt": r"um nome próprio: \1 já está em \2. Se for essa, mova este rascunho para \3"}),
    (r"a capability of its own: (.+?) is already in (\S+)\. If it is that one, delete this draft and go on in (\S+\.md)", {"es": r"un nombre propio: \1 ya está en \2. Si es esa, borra este borrador y sigue en \3", "pt": r"um nome próprio: \1 já está em \2. Se for essa, apague este rascunho e continue em \3"}),
    (r"brevity: a person cannot be shown it whole \(.+?\)\. Simplify it, or agree it in parts", {"es": "ser más corta: no cabe entera en el chat", "pt": "ser mais curta: não cabe inteira no chat"}),
    (r"brevity: a person cannot be shown it whole \(\d+ characters in all\)\. Leave in it what is decided and why, and the rest in a document that it names", {
        "es": "ser más corta: no cabe entera en el chat. En ella deja lo que se decide y por qué, y el resto en un documento que cite",
        "pt": "ser mais curta: não cabe inteira no chat. Nela deixe o que se decide e por quê, e o resto em um documento que cite"}),
    (r"its state out of the text \((`[^`]*`)\): with their yes it is decided, and the page would go on saying that it is not", {
        "es": r"quitar del texto su estado (\1): con su sí queda decidido, y la página seguiría diciendo que no", "pt": r"tirar do texto o seu estado (\1): com o sim fica decidido, e a página continuaria dizendo que não"}),
    (r"a title that says what is decided \(`# \.\.\.`\)", {"es": "un título que diga qué se decide (`# ...`)", "pt": "um título que diga o que se decide (`# ...`)"}),
    (r"criteria \(`- AC-001: \.\.\.`\)", {"es": "criterios (`- AC-001: ...`)", "pt": "critérios (`- AC-001: ...`)"}),
    (r"(?<=[:,] )goal(?=[,.;])", {"es": "el objetivo", "pt": "o objetivo"}), (r"(?<=[:,] )out of scope(?=[,.;])", {"es": "lo que queda fuera", "pt": "o que fica de fora"}),
    (r"(?<=[:,] )where it fits(?=[,.;])", {"es": "dónde encaja", "pt": "onde se encaixa"}), (r"(?<=[:,] )risks(?=[,.;])", {"es": "los riesgos", "pt": "os riscos"}),
    (r"the tests of (AC-[\w-]+)", {"es": r"las pruebas de \1", "pt": r"os testes de \1"}), (r"the code of (AC-[\w-]+)", {"es": r"el código de \1", "pt": r"o código de \1"}),
    (r"a criterion that can be read in (\S+) \(as `- AC-001: \.\.\.`\)", {"es": r"un criterio que se pueda leer en \1 (como `- AC-001: ...`)", "pt": r"um critério que se possa ler em \1 (como `- AC-001: ...`)"}))]


def lacking(text, lang):
    """What a specification lacks, in the language of whoever reads it."""
    for pattern, its in LACKS if lang in ("es", "pt") else ():
        text = pattern.sub(its[lang], text)
    return text


def _inside(text, lang):
    for pattern, (its,) in INSIDE:
        text = pattern.sub(its[lang], text)
    return text


@lru_cache(maxsize=1)
def _all():
    return json.loads((resource_root() / "dashboard/words.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def of(lang):
    """Every text in this language, by what it is in English. Empty for English."""
    return {text: its[lang] for text, its in _all().items() if lang in its}


def say(text, lang, *given):
    """A text that is known, with what goes in it."""
    said = of(lang).get(text, text)
    for n, value in enumerate(given):
        said = said.replace(f"{{{n}}}", str(value))
    return said


def _sentence(text, lang):
    """One sentence that this program wrote: whole, or `This ...` with what an action does."""
    known = of(lang)
    if text in known:
        return known[text]
    if text.startswith("This ") and text.endswith("."):
        does = [known.get(part) for part in text[5:-1].split(", and ")]
        if all(does):
            return say("This {0}.", lang, known[", and "].join(does))
    return None


def line(text, lang):
    """A whole line that is known, with what it has inside. Any other stays as it is."""
    return next((match.expand(its[lang]) for pattern, its in LINES if lang in its and (match := pattern.fullmatch(text))), text)


_line = line


def known(text, lang):
    """A text that this program says by itself, in the language of whoever reads it: whole, or with something of the project inside."""
    said = say(text, lang)
    return said if said != text else line(text, lang)


def question(text, lang):
    """What the client asks a person, in their language: the sentences and the names of its lines. What is of the project (a
    command, a file, a criterion) stays as it is."""
    if not lang or not of(lang):
        return text
    lines = []
    for n, line in enumerate(text.split("\n")):
        if (whole := _line(line, lang)) != line:
            lines.append(whole)
            continue
        if not n or line == "To change it: answer no, and write in the chat what you want.":
            parts, rest = [], line
            while rest:
                end = next((at for at in range(len(rest), 0, -1) if (at == len(rest) or rest[at] == " ") and _sentence(rest[:at], lang)), None)
                if end is None:
                    break
                parts.append(_sentence(rest[:end], lang))
                rest = rest[end:].lstrip()
            lines.append(line if rest else " ".join(parts))
            continue
        if line in of(lang):
            lines.append(of(lang)[line])
            continue
        name = next((name for name in of(lang) if name.endswith((": ", " task ")) and not name.endswith(" by running: ") and line.startswith(name)), "")
        rest = line[len(name):]
        if name == "Risk: " and (match := re.fullmatch(r"([A-Z]+)(?: \(([\w, -]+)\))?", rest)):
            rest = of(lang).get(match[1], match[1]) + (f" ({', '.join(of(lang).get(w, w) for w in match[2].split(', '))})" if match[2] else "")
        elif name == "Proposed: ":
            does = next((text for text in of(lang) if text.endswith((" by running: ", " on ")) and rest.startswith(text)), "")
            rest = of(lang).get(does, "") + rest[len(does):]
        elif name in ("Tests: ", "Open: ", "Why: ", "Changes what others use: ", "May change what others use: "):
            rest = _inside(rest, lang)
        lines.append((of(lang)[name] + of(lang).get(rest, rest)) if name else line)
    return "\n".join(lines)
