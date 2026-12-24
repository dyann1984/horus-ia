"""Reads a few well-known problems straight from the text, so that HORUS can solve them without a language model.

It is deliberately strict: a problem is solved only when its pattern is complete and EVERY quantity of the text has a
place in it. A leftover number, a negation or a second reading means "not read", never a guess.
"""
from __future__ import annotations

import re
import unicodedata

from amonra import english

NUMBER = r"(?<![\w.,])(\d+(?:[.,]\d+)?)"
UNITS = {"kn/m": "kN/m", "n/m": "N/m", "kn": "kN", "n": "N", "mm": "mm", "cm": "cm", "metros": "m", "metro": "m", "m": "m",
         "voltios": "V", "volts": "V", "v": "V", "kv": "kV", "amperios": "A", "amperes": "A", "a": "A"}
QUANTITY = re.compile(NUMBER + r"\s*(" + "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True)) + r")(?![\w/·*^])")


def fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def _value(raw: str) -> float | None:
    if "," in raw and len(raw.split(",")[1]) == 3:
        return None  # 1,500 may be one and a half or fifteen hundred
    return float(raw.replace(",", "."))


def _quantities(text: str):
    """[(value, unit)] of the text, or None when some number has no unit this module knows."""
    out = [(_value(m.group(1)), UNITS[m.group(2)]) for m in QUANTITY.finditer(text)]
    if any(v is None for v, _ in out) or len(re.findall(r"\d+(?:[.,]\d+)?", QUANTITY.sub(" ", text))):
        return None
    return out


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def beam(text: str) -> dict | None:
    if not _has(text, r"\bviga\b", r"\bbeam\b", r"\bvoladizo\b", r"\bmensula\b", r"\bcantilever\b") or \
            _has(text, r"\bno\b", r"\bsin\b", r"continua", r"dos vanos", r"triangular", r"parcial", r"momento de \d", r"peso propio"):
        return None
    q = _quantities(text)
    if q is None or len(q) != 2:
        return None
    lengths = [x for x in q if x[1] in ("m", "cm", "mm")]
    spread = [x for x in q if x[1] in ("kN/m", "N/m")]
    point = [x for x in q if x[1] in ("kN", "N")]
    free = _has(text, r"voladizo", r"mensula", r"cantilever", r"empotrada en un extremo")
    simple = _has(text, r"simplemente apoyada", r"biapoyada", r"apoyada en (sus|los|ambos)( dos)? extremos", r"simply supported")
    if len(lengths) != 1 or free == simple:
        return None
    (n, u) = lengths[0]
    L = f"{n:g} {u}"
    middle = _has(text, r"\bcentro\b", r"mitad", r"midspan", r"\bcentral\b")
    end = _has(text, r"extremo libre", r"en la punta", r"free end", r"\btip\b")
    if len(spread) == 1:
        if middle or end:
            return None
        load, said = {"type": "udl", "w": f"{spread[0][0]:g} {spread[0][1]}"}, ("carga uniforme", f"{spread[0][0]:g} {spread[0][1]}")
    elif len(point) == 1 and ((simple and middle and not end) or (free and end and not middle)):
        x = n / 2 if simple else n
        load = {"type": "point", "x": f"{x:g} {u}", "P": f"{point[0][0]:g} {point[0][1]}"}
        said = ("carga puntual " + ("en el centro" if simple else "en el extremo libre"), f"{point[0][0]:g} {point[0][1]}")
    else:
        return None
    supports = [{"x": f"0 {u}", "type": "pin"}, {"x": L, "type": "roller"}] if simple else [{"x": f"0 {u}", "type": "fixed"}]
    return {"calc": "beam", "inputs": {"L": L, "supports": supports, "loads": [load]},
            "read": [["apoyos", "simplemente apoyada" if simple else "en voladizo"], ["longitud", L], list(said)]}


def ac_power(text: str) -> dict | None:
    if not _has(text, r"\bpotencia\b", r"\bpower\b") or _has(text, r"\bno\b", r"caida"):
        return None
    phases = 3 if _has(text, r"trifasic", r"three.phase") else 1 if _has(text, r"monofasic", r"single.phase") else None
    pf = re.search(r"(?:factor de potencia|power factor|\bfp\b|\bpf\b|cos ?(?:phi|fi))\s*(?:de|=|of|:)?\s*(0[.,]\d+|1(?:[.,]0+)?)(?![\d.,])", text)
    if not phases or not pf:
        return None
    q = _quantities(text[:pf.start()] + " " + text[pf.end():])
    volts = [x for x in q or [] if x[1] in ("V", "kV")]
    amps = [x for x in q or [] if x[1] == "A"]
    if len(q or []) != 2 or len(volts) != 1 or len(amps) != 1:
        return None
    f, V, I = float(pf.group(1).replace(",", ".")), f"{volts[0][0]:g} {volts[0][1]}", f"{amps[0][0]:g} A"
    return {"calc": "ac_power", "inputs": {"phases": phases, "V": V, "I": I, "pf": f},
            "read": [["sistema", "trifásico" if phases == 3 else "monofásico"], ["voltaje", V], ["corriente", I], ["factor de potencia", f"{f:g}"]]}


SPAN = re.compile(r"\s*(?:entre|de|desde|from|between)?\s*(?:x\s*=\s*)?(-?\d+(?:\.\d+)?)\s*(?:y|a|hasta|to|and)\s*(?:x\s*=\s*)?(-?\d+(?:\.\d+)?)\s*[.?]?\s*$")
ALSO = re.compile(r"\s*,?\s+(?:y|and)\s+(?:halla|encuentra|calcula|muestra|find|calculate|compute|show)\s+(?:sus|las|los|la|su|its|the)\s+"
                  r"(?:raices|extremos|integral|roots|zeros|extremes|integral)\s*[.?]?\s*$")  # the study always gives them
VERB = re.compile(r"^\s*(?:grafica|graficar|dibuja|traza|plot|integra|integrar|estudia|analiza|raices de|calcula las raices de)\s*"
                  r"(?:la funcion|la expresion|la curva|the function)?\s*(?:[fy]\s*(?:\(x\))?\s*=)?\s*(.+)$")


def curve(text: str) -> dict | None:
    """'Grafica x^2 - 4 entre -5 y 5'. The interval is -10 to 10 when the text gives none, and the reply says so."""
    m = VERB.match(text.strip())
    if not m:
        return None
    body, a, b, given = ALSO.sub("", m.group(1)), -10.0, 10.0, False
    head, sep, tail = body.rpartition(" entre ")
    if not sep:
        head, sep, tail = body.rpartition(" between ")
    span = SPAN.match(tail) if sep else None
    if sep:
        if not span:
            return None
        body, a, b, given = head, float(span.group(1)), float(span.group(2)), True
    body = body.strip().rstrip(".?")
    return {"expression": body, "a": a, "b": b, "given": given} if re.search(r"\bx\b|\dx\b", body) else None


def read(problem: str) -> dict | None:
    """{calc, inputs, read} for the one reading that fits, or None."""
    text = " ".join(fold(problem).replace("kn·m", "kn*m").split())
    found = [r for r in (beam(text), ac_power(text)) if r]
    return found[0] if len(found) == 1 else None


def read_curve(problem: str) -> dict | None:
    return curve(" ".join(fold(problem.replace("−", "-").replace("π", "pi")).split()))


# ---------------------------------------------------------------- unit prices
FIG = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
CODE = r"(?:MXN|USD|EUR|COP|CLP|PEN|ARS|BRL|GBP|CAD)"
UNIT = r"([A-Za-zñ]+[²³23]?)"
PERIOD = r"(jornada|jornal|d[ií]a|hora)"
MATERIAL = re.compile(rf"^(.+?)\s*[:,]?\s+{FIG}\s*{UNIT}\s+(?:a|x|@)\s+\$?{FIG}\s*{CODE}?\s*(?:/|por)\s*{UNIT}(?:\s*,?\s*con\s+{FIG}\s*%\s+de\s+desperdicio)?$", re.I)
WORKER = re.compile(rf"^{FIG}\s+(.+?)\s+a\s+\$?{FIG}\s*{CODE}?\s*(?:/|por)\s*{PERIOD}(?:\s+cada\s+un[oa])?$", re.I)
PACE = re.compile(rf"^rendimiento\s*:?\s*(?:de\s+)?{FIG}\s*{UNIT}\s*(?:/|por)\s*{PERIOD}$", re.I)
SHARES = (("minor_tools_pct", r"herramienta\s+menor"), ("indirect_pct", r"(?:costos\s+)?indirectos"), ("financing_pct", r"financiamiento"), ("profit_pct", r"utilidad"))
SHARE = r"\s*:?\s*(?:de\s+|del\s+)?" + FIG + r"\s*%(?:\s+de\s+la\s+mano\s+de\s+obra)?"
HEADS = re.compile(r"^(?:(?:por\s+cada|para\s+cada)\s+" + UNIT + r"|(materiales)(?:\s+por\s+[^:]{1,12})?|(cuadrilla|mano\s+de\s+obra)|(equipo|maquinaria))\s*:\s*", re.I)
TERMS = re.compile(rf"^(?:factor\s+(?:de\s+)?salario\s+real(?:\s*\(\s*FSR\s*\))?|F\.?S\.?R\.?|FASAR|I\.?V\.?A\.?)\s*:?\s*(?:de\s+|del\s+)?{FIG}\s*%?$", re.I)
GRADE = re.compile(r"\d")


def apu(text: str) -> dict | None:
    """The inputs of a unit price when every clause of the statement is one this module knows; None otherwise."""
    text = english.price(text)
    m = re.search(r"\bpor\s+(m[²³23]|ml|m|kg|pza|pieza|ton|lote)(?![\w²³])", text, re.I)
    if not m or not re.search(r"precio\s+unitario|\bAPU\b", text, re.I):
        return None
    flat = lambda u: u.lower().replace("²", "2").replace("³", "3")
    number = lambda t: float(t.replace(",", ""))
    out, rows, group, started = {"output_unit": flat(m.group(1))}, {"materials": [], "labor": [], "equipment": []}, None, False
    for sentence in re.split(r"(?<=[^\d])\.\s+|(?<=\d)\.\s+(?=[A-ZÁÉÍÓÚ])|\n+", text.strip().rstrip(".")):
        sentence = sentence.strip()
        head = HEADS.match(sentence)
        if head:
            started, sentence = True, sentence[head.end():]
            group = "labor" if head.group(3) else "equipment" if head.group(4) else "materials"
            if head.group(1) and flat(head.group(1)) != out["output_unit"]:
                return None
        shares = [(k, re.search(p + SHARE, sentence, re.I)) for k, p in SHARES]
        if any(x for _, x in shares):
            rest = sentence
            for k, x in shares:
                if x:
                    if k in out:
                        return None
                    out[k], rest = number(x.group(1)), rest.replace(x.group(0), " ")
            parts = [p for p in re.split(r",|;|\by\b", rest) if p.strip()]
            if any(not TERMS.match(p.strip()) for p in parts):
                return None
            continue
        if not sentence or TERMS.match(sentence) or all(TERMS.match(p.strip()) for p in re.split(r"\s+[ey]\s+|,\s+", sentence)):
            continue
        pace = PACE.match(sentence)
        if pace:
            if "productivity" in out or flat(pace.group(2)) != out["output_unit"]:
                return None
            out["productivity"] = {"value": number(pace.group(1)), "per": "hour" if pace.group(3).lower() == "hora" else "day"}
            continue
        if not started:  # the request itself: it may size the job, not price it
            if re.search(CODE + r"|\$|%", sentence):
                return None
            continue
        if not head:
            return None
        for part in (p.strip() for p in re.split(r";|,\s+(?=\d+\s+[^\W\d])|\s+y\s+(?=\d+\s+[^\W\d])", sentence)):
            row = (MATERIAL if group == "materials" else WORKER).match(part)
            if not row:
                return None
            if group == "materials":
                name, qty, unit, cost, per, waste = row.groups()
                if flat(unit) != flat(per) or GRADE.search(name):
                    return None
                rows[group].append({"description": name[0].upper() + name[1:], "unit": flat(unit) if unit != "L" else unit, "quantity": number(qty), "unit_price": number(cost),
                                    **({"waste_pct": number(waste)} if waste else {})})
            else:
                count, name, rate, per = row.groups()
                rows[group].append({"description": name[0].upper() + name[1:], "quantity": number(count), "rate": number(rate), "rate_per": "hour" if per.lower() == "hora" else "day"})
    crew = rows["labor"] + rows["equipment"]
    if not (crew or rows["materials"]) or crew and "productivity" not in out or any(r["rate_per"] != out["productivity"]["per"] for r in crew):
        return None
    out.setdefault("productivity", {"value": 1, "per": "day"})
    return {**out, **{k: v for k, v in rows.items() if v}}
