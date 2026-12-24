"""What a written answer may say about a calculation: its method, the standards it cites and what it concludes.

AMUN traces the quantities. This module covers the three things a language model adds around them:
- method data (elements of the mesh, iterations) must be the engine's own;
- a standard may be named only if the calculation returned it, or the person or a document of theirs wrote it;
- "it resists", "it is safe" or "it complies" need a limit that the engine really checked.
What has no support is corrected or taken out of the text, and the reply says so. No model takes part.
"""
from __future__ import annotations

import json
import re

BODIES = (r"ASCE(?:/SEI)?|SEI|ACI|AISC|AISI|ANSI|AASHTO|ASHRAE|ASME|ASTM|API|AWS|AWWA|NFPA|NEMA|NEC|IEC|IEEE|ISO|(?:UNE|DIN|NF|BS)[\s-]EN|EN|BS|DIN|CSA|"
          r"NOM|NMX|IBC|IPC|IMC|UL|CIRSOC|NTC|NSR|CFE|UNE|CTE|DB|AS|NZS|NBR|GB|JIS|SIA")
STANDARD = re.compile(rf"\b({BODIES})(?:[\s-]+(?:Std\.?|Standard|Handbook))?[\s-]*((?:[A-Z]{{1,4}}-?)?\d[0-9A-Za-z.\-/:]*)")
NAMED = re.compile(r"\b(Euroc[oó]d(?:igo|e)s?(?:\s*\d(?:[.\-]\d)*)?|EC[0-9]\b|Normas? T[eé]cnicas? Complementarias?|NTC(?:-\w+)?|C[oó]digo T[eé]cnico(?: de la Edificaci[oó]n)?|"
                   r"National Electrical Code|International Building Code)", re.I)
MESH = re.compile(r"(?<![\w.,])(\d+)(\s+(?:\w+\s+)?(?:elementos?(?:\s+finitos)?|elements?|finite elements?|nodos|nodes)\b)", re.I)
MESH_LATER = re.compile(r"((?:n[uú]mero de elementos|number of elements|elementos|elements)\s*(?:\*\*)?\s*(?:=|:|\|)\s*(?:\*\*)?\s*)(\d+)", re.I)
LOOPS = re.compile(r"(?<![\w.,])\d+\s+(?:iteraciones|iterations)\b", re.I)

SOUND = (r"(?:es|est[aá]|resulta|queda|ser[aá]|is|are|remains?)\s+(?:\w+mente\s+|structurally\s+|perfectly\s+)?(?:\*\*)?(?:segur[ao]s?|adecuad[ao]s?|aceptables?|suficientes?|apt[ao]s?|"
         r"estables?|resistentes?|safe|adequate|acceptable|sufficient|satisfactory|strong enough|within (?:the )?limits?|dentro de(?:l| los)? l[ií]mites?)\b")
HOLDS = re.compile(rf"\b(?:resiste[n]?|resistir[aá]n?|soporta[n]?|soportar[aá]n?|aguanta[n]?|cumple[n]?|cumplir[aá]n?|satisface[n]?|verifica la resistencia|no (?:requiere|necesita) refuerzo|"
                   rf"no (?:va a )?falla(?:r[aá])?|withstands?|resists?|can (?:safely )?(?:carry|support|withstand|resist)|compl(?:y|ies)|passes|satisf(?:y|ies)|meets? (?:the )?(?:code|standard|requirements?|limits?)|will not fail|{SOUND})(?!\w)", re.I)  # "resistencia" is not "resiste"
FAILS = re.compile(r"(?:\bno (?:resiste[n]?|soporta[n]?|aguanta[n]?|cumple[n]?|satisface[n]?)|\b(?:(?:does|do|will) not|(?:does|do|wo)n't) (?:resist|withstand|comply|meet|satisfy|pass)|\bes insegur[ao]s?|\bis unsafe)(?!\w)", re.I)
# "no es segura": it contains "es segura", and says the opposite
UNSOUND = re.compile(r"\b(?:no|not)\s+" + SOUND + r"|\b(?:is|are) not (?:safe|adequate|acceptable|sufficient|satisfactory|strong enough|within (?:the )?limits?)\b", re.I)
# a sentence that denies knowing, or says what is missing, concludes nothing
OPEN = re.compile(r"\bno (?:se )?(?:puede|puedo|es posible|permite|implica|significa|certifica|comprueba|demuestra|garantiza|indica|afirma|hay)|\bsin (?:conocer|saber|la secci|el material|datos)|"
                  r"\bfaltan?\b|\bhace[n]? falta\b|\bpara (?:saber|comprobar|verificar|confirmar|determinar|certificar|evaluar)\b|\b(?:debe|deber[ií]a|debes|conviene|necesita|requiere|hay que)\b|\bsi (?:la|el|los|las|se)\b|\?|¿|"
                  r"\bcannot\b|\bcan't\b|\bnot (?:possible|enough|been|checked|verified|assessed)\b|\bmissing\b|\bto (?:check|verify|confirm|know|assess|determine)\b|\b(?:must|should|needs?|requires?|if|whether|unless|does not (?:mean|prove|imply|show))\b", re.I)
FIRM = re.compile(r"\bno (?:requiere|necesita) refuerzo", re.I)
# a rule said to come from a code that nobody names: "the standard sets no shear limit"
_CODE = (r"(?:la\s+(?:norma(?:tiva)?|reglamentaci[oó]n)|las\s+normas|el\s+(?:reglamento|c[oó]digo)|the\s+(?:applicable\s+|relevant\s+)?(?:(?:design|building|structural)\s+)?(?:codes?|standards?|regulations?))"
         r"(?:\s+(?:aplicables?|vigentes?|t[eé]cnicas?|de\s+(?:dise[nñ]o|construcci[oó]n)))?")
RULED = re.compile(rf"(?<!que )(?<!si )(?<!that )(?<!if )(?<!what )\b{_CODE}\s+(?:no\s+|does\s+not\s+|do\s+not\s+)?(?:establece|exige|permite|requiere|pide|fija|impone|limita|define|especifica|indica|admite|proh[ií]be|"
                   r"sets?|requires?|allows?|permits?|specif(?:y|ies)|states?|limits?|defines?|imposes?|prescribes?|demands?)n?\b", re.I)
BYCODE = re.compile(rf"\b(?:seg[uú]n|conforme\s+a|de\s+acuerdo\s+(?:con|a)|cumplen?\s+(?:con\s+)?|according\s+to|as\s+per|in\s+accordance\s+with|compl(?:y|ies)\s+with|meets?|satisf(?:y|ies))\s*{_CODE}(?!\w)", re.I)
STATICS = re.compile(r"equilibri|condici[oó]n(?:es)? de (?:contorno|borde|apoyo)|boundary condition|dimensional", re.I)  # "the solution satisfies equilibrium" is a checked fact

STRENGTH = {"beam", "truss2d", "equilibrium", "section_properties", "member_stress"}


def norm(body: str, number: str) -> str:
    body = re.sub(r"^(?:UNE|DIN|NF|BS)[\s-]EN$", "EN", body.upper())
    return f"{body} {number.upper().rstrip('.-:/')}"


def designations(text: str) -> set[str]:
    return {norm(*m.groups()) for m in STANDARD.finditer(text)}


def _backed(found: str, known: set[str]) -> bool:
    """The same standard, or a part of one that is known: "IEC 60364" for "IEC 60364-5-52", never the other way round."""
    return any(k == found or re.match(re.escape(found) + r"[-:/.]", k) for k in known)


def checks(cards: list) -> dict[str, str]:
    """{limit the engine evaluated: PASS or FAIL}. A limit without a value is UNKNOWN there and is not listed here."""
    out = {}
    for n, c in enumerate(cards):
        for name, v in c["result"]["checks"].items():
            if name.startswith("limit:") and v["status"] in ("PASS", "FAIL"):
                out[f"{n}:{name}"] = v["status"]
        gate = next((v for g, v in c["aegis"]["gates"].items() if g.startswith("GATE 4")), {})
        if (c.get("request") or {}).get("limits") and gate.get("status") in ("PASS", "FAIL"):
            out[f"{n}:limit:stated"] = gate["status"]
    return out


def scope(card: dict) -> str:
    """What a calculation does not prove, when somebody could take it for a design check."""
    calc = card["calc"]
    if calc not in STRENGTH:
        return ""
    limits = {k: v for k, v in checks([card]).items() if "deflection" not in k}
    if limits:
        return "La resistencia se comparó solo con el esfuerzo admisible indicado; no es una revisión completa según un reglamento."
    if calc == "section_properties":
        return "Son propiedades geométricas: no comprueban la resistencia de la pieza."
    if calc == "member_stress":
        return "Se calcularon los esfuerzos. Sin el esfuerzo admisible del material no se comprueba la resistencia."
    return "Se calcularon fuerzas internas. La resistencia no está comprobada: hacen falta la sección, el material y su límite."


def _pieces(line: str) -> list[str]:
    """Sentences of a line. A table row or a heading is one piece."""
    if line.lstrip().startswith(("|", "#")):
        return [line]
    return re.split(r"(?<=[.!?;])(?<!\bp\.)(?<!\bej\.)(?<!\be\.g\.)(?<!\bi\.e\.)\s+(?=[^\s])", line)


def _plain(piece: str) -> str:
    """The words without emphasis, typographic apostrophes or special spaces: "does **not** resist" is "does not resist"."""
    return re.sub(r"[\u00a0\u2000-\u200a\u202f]", " ", piece.replace("\u2019", "'")).replace("*", "").replace("__", "")


def _problem(piece: str, known: set[str], names: str, limits: dict, quoted: bool) -> str | None:
    piece = _plain(piece)
    for m in STANDARD.finditer(piece):
        if not _backed(norm(*m.groups()), known):
            return "norm"
    for m in NAMED.finditer(piece):
        if m.group(0).lower() not in names:
            return "norm"
    if not known and not quoted and RULED.search(piece):
        return "norm"
    if LOOPS.search(piece):
        return "method"
    if quoted or OPEN.search(piece) and not FIRM.search(piece) or STATICS.search(piece):
        return None
    if FAILS.search(piece):
        return None if "FAIL" in limits.values() else "strength"
    if "FAIL" in limits.values():  # the engine says no: the same conclusion in the text is right, and the rest is still judged
        piece = UNSOUND.sub("", piece)
    if HOLDS.search(piece):
        strong = {k: v for k, v in limits.items() if "deflection" not in k or re.search(r"flecha|deflexi|deflection|servicio|serviceab", piece, re.I)}
        if not strong or set(strong.values()) != {"PASS"}:
            return "strength"
    return "norm" if not known and BYCODE.search(piece) else None


def review(text: str, cards: list, given: str, sources: list = ()) -> tuple[str, list[dict]]:
    """(the text without what has no support, what was corrected or withheld). `given`: the person's words and the passages read."""
    evidence = json.dumps([[c["result"][k] for k in ("references", "formula", "assumptions", "validity", "uncertainty")] for c in cards], ensure_ascii=False)
    known, names = designations(evidence + "\n" + given), (evidence + "\n" + given).lower()
    limits, found = checks(cards), []
    meshes = {int(c["result"]["outputs"]["elements"]) for c in cards if isinstance(c["result"]["outputs"].get("elements"), int)}
    stated = {int(n) for n, _ in MESH.findall(given)}
    files = [str(s.get("path") or "").lower() for s in sources]

    def mesh(m, number: int):
        n = int(m.group(number))
        nodes = re.search(r"nod[eo]s\b", m.group(0), re.I)
        right = {v + 1 for v in meshes} if nodes else meshes
        if not meshes or n in right or n in stated:
            return m.group(0)
        if len(right) != 1:
            return m.group(0)
        value = str(next(iter(right)))
        found.append({"kind": "method", "text": m.group(0).strip(" |*"), "value": value})
        return (value + m.group(2)) if number == 1 else m.group(1) + value

    out = []
    for line in text.split("\n"):
        kept, dropped = [], False
        for piece in _pieces(line):
            piece = MESH_LATER.sub(lambda m: mesh(m, 2), MESH.sub(lambda m: mesh(m, 1), piece))
            quoted = any(f and f in piece.lower() for f in files)
            why = _problem(piece, known, names, limits, quoted)
            if why:
                found.append({"kind": why, "text": re.sub(r"^\s*(?:[-*>#|]|\d+[.)])\s*|\*\*", "", piece).strip(" |")[:240]})
                dropped = True
            else:
                kept.append(piece)
        whole = " ".join(kept)
        if dropped and not re.search(r"\w", re.sub(r"^\s*(?:[-*>#]+|\d+[.)])\s*", "", whole)):
            continue
        out.append(whole)
    if any("value" not in f for f in found):
        out = _tidy(out)
    return "\n".join(out).strip(), found


def _tidy(lines: list[str]) -> list[str]:
    """A heading, a label ending in a colon or a table header whose content was taken out goes too."""
    out: list[str] = []
    for n, line in enumerate(lines):
        after = next((x for x in lines[n + 1:] if x.strip()), "")
        title = line.lstrip().startswith("#") or re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", line)
        if title and (not after or after.lstrip().startswith("#") or re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", after)):
            continue
        if line.rstrip(" *").endswith(":") and not after:
            continue
        out.append(line)
    return out


KINDS = {"norm": "una norma que el cálculo no usa", "method": "un dato del método que no es del motor", "strength": "una conclusión de resistencia o cumplimiento sin comprobar"}


def summary(found: list[dict]) -> str:
    return "; ".join(dict.fromkeys(KINDS[f["kind"]] for f in found))
