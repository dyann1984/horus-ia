"""Reports in Word and Excel. Every calculation is done again here, and the finished file is checked before it is sent."""
from __future__ import annotations

import re
import time
from decimal import ROUND_HALF_UP, Decimal

from amonra import apu, engine, i18n, integrity, worksheet
from amonra.i18n import Verbatim, tr
from amonra.workbook import GOLD, MARK, NAVY, Book, add_apu
from amonra.worddoc import Paper

LOW = "#7D8CA3"


def _rows(node, prefix=""):
    if isinstance(node, dict):
        if "value" in node and "unit" in node:
            v = node["value"]
            yield prefix, f"{v:.6g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v), \
                "" if node["unit"] == "1" else str(node["unit"])
            return
        for k, v in node.items():
            yield from _rows(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(node, list):
        for n, v in enumerate(node, 1):
            yield from _rows(v, f"{prefix}[{n}]")
    elif node is not None:
        yield prefix, f"{node:.6g}" if isinstance(node, float) else str(node), ""


MARKS = re.compile(r"\*\*|`|\$\$?")


def _blocks(text: str) -> list:
    """The Markdown of a reply as Word blocks. Formulas arrive as plain text."""
    out, lines, i = [], text.replace("\r", "").split("\n"), 0
    plain = lambda s: MARKS.sub("", s).strip()
    while i < len(lines):
        line = lines[i]
        if re.match(r"^\s*\|.*\|\s*$", line):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.match(r"^[\s|:-]+$", lines[i]):
                    rows.append([plain(c) for c in lines[i].strip().strip("|").split("|")])
                i += 1
            width = max((len(r) for r in rows), default=0)
            if width:
                out.append({"type": "table", "rows": [r + [""] * (width - len(r)) for r in rows]})
            continue
        if re.match(r"^\s*([-*]|\d+[.)]) ", line):
            items, ordered = [], bool(re.match(r"^\s*\d", line))
            while i < len(lines) and re.match(r"^\s*([-*]|\d+[.)]) ", lines[i]):
                items.append(plain(re.sub(r"^\s*([-*]|\d+[.)]) ", "", lines[i])))
                i += 1
            out.append({"type": "list", "items": items, "ordered": ordered})
            continue
        head = re.match(r"^#{1,6} (.+)$", line)
        if head:
            out.append({"type": "heading", "level": 3, "text": plain(head.group(1))})
        elif plain(line) and not line.startswith("```"):
            out.append({"type": "paragraph", "text": plain(line)})
        i += 1
    return out


GATES = {"GATE 1": "1. Evidencia", "GATE 2": "2. Fórmulas y unidades", "GATE 3": "3. Física", "GATE 4": "4. Normas",
         "GATE 5": "5. Geometría", "GATE 6": "6. Entregables"}
STATUS = {"PASS": "Correcta", "FAIL": "Falla", "UNKNOWN": "Sin dato", "NOT APPLICABLE": "No aplica"}


SYMBOLS = {"cdot": "·", "times": "×", "pm": "±", "approx": "≈", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "Rightarrow": "⇒",
           "Longrightarrow": "⇒", "to": "→", "infty": "∞", "int": "∫", "sum": "Σ", "partial": "∂", "alpha": "α", "beta": "β", "gamma": "γ",
           "delta": "δ", "Delta": "Δ", "epsilon": "ε", "varepsilon": "ε", "eta": "η", "theta": "θ", "lambda": "λ", "mu": "μ", "nu": "ν", "pi": "π",
           "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ", "omega": "ω", "Omega": "Ω", "quad": "  ", "qquad": "   "}
FORMULA = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$(?=\S)([^$\n]*[^\s$\\])\$(?!\d)", re.S)


def _formula(tex: str) -> str:
    """A LaTeX formula as a line of plain text a person can read."""
    group = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
    simple = lambda a: a if re.fullmatch(r"[\w.,]+", a) else f"({a})"
    for _ in range(8):
        before = tex
        tex = re.sub(r"([_^])\{([\w.,+-]+)\}", r"\1\2", tex)
        tex = re.sub(r"\\(?:text|mathrm|mathbf|operatorname|boxed|dot|bar)\s*" + group, r"\1", tex)
        tex = re.sub(r"\\[dt]?frac\s*" + group + r"\s*" + group, lambda m: f"{simple(m.group(1).strip())}/{simple(m.group(2).strip())}", tex)
        tex = re.sub(r"\\(?:under|over)brace\s*" + group + r"(?:[_^](?:\{[^{}]*\}|\w+))?", r"\1", tex)
        tex = re.sub(r"\\sqrt\s*" + group, lambda m: f"√{simple(m.group(1).strip())}", tex)
        if tex == before:
            break
    tex = re.sub(r"\\sqrt\s*(\d)", r"√\1", tex)
    tex = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\{[^}]*\})?|\\(?:left|right|displaystyle|rm|limits|big|Big)(?![A-Za-z])", "", tex)
    tex = re.sub(r"\\([A-Za-z]+)", lambda m: SYMBOLS.get(m.group(1), m.group(1)), tex.replace("\\\\", " ; "))
    tex = re.sub(r"([_^])\{([\w.,+-]+)\}", r"\1\2", re.sub(r"\\[,;:! ]", " ", tex).replace("&", " "))
    return " ".join(re.sub(r"[{}]", "", re.sub(r"([_^])\{([^{}]*)\}", r"\1(\2)", tex)).split())


def _readable(text: str) -> str:
    text = re.sub(r"(?m)^\s*> ?", "", FORMULA.sub(lambda m: _formula(next(g for g in m.groups() if g is not None)), text))
    return "\n".join(l for l in re.sub(r"<br\s*/?>", " ", text).split("\n") if not re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", l))


ENGLISH = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
NOTICE = "Comprobación automática: no sustituye la revisión ni la firma de un profesional responsable."


def _stamp() -> str:
    t = time.gmtime()
    if i18n.lang() == "en":
        return f"{ENGLISH[t.tm_mon - 1]} {t.tm_mday}, {t.tm_year}, {t.tm_hour:02d}:{t.tm_min:02d} UTC"
    return f"{t.tm_mday} de {MONTHS[t.tm_mon - 1]} de {t.tm_year}, {t.tm_hour:02d}:{t.tm_min:02d} UTC"


def _cents(v: float) -> float:
    return float(Decimal(repr(round(float(v), 8))).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _gates(out: dict) -> list:
    """GATE 6 is about the file that is being written: its result is in the integrity checks."""
    return [(GATES.get(g[:6], g), STATUS.get(v["status"], v["status"])) for g, v in out["aegis"]["gates"].items() if not g.startswith("GATE 6")]


def _assumed(out: dict) -> str:
    return "Datos que no aparecen en la consulta (deducidos o supuestos del modelo): " + "; ".join(out["assumed"]) + "."


def _priced(out: dict) -> dict:
    """Everything the reports say of a unit price, with the money amounts rounded once, at the end."""
    m = apu.model(out, out["inputs"], out.get("job"))
    price, q = m["cost"]["unit_price_before_tax"], m["quantity"]
    m["subtotal"] = _cents(price * q) if q else None
    m["tax"] = _cents(m["subtotal"] * m["vat"]) if q else None
    m["total"] = _cents(m["subtotal"] + m["tax"]) if q else None
    m["show"] = lambda v: (MARK.get(m["currency"], "") + f"{_cents(v):,.2f}").strip()
    m["code"] = f" {m['currency']}" if m["currency"] else ""
    return m


def _origin(out: dict):
    raw, assumed = out["inputs"], [a.lower() for a in out.get("assumed") or []]

    def origin(key: str) -> str:
        if key.endswith("_pct") and raw.get(key) is None:
            return "No indicado: 0 %"
        return "Supuesto del modelo: confírmalo" if any(a.startswith(key.lower()) for a in assumed) else "Dato de la consulta"
    return origin


def _render(paper: Paper, blocks: list) -> None:
    for b in blocks:
        if b["type"] == "heading":
            paper.heading(Verbatim(b["text"]), b["level"])
        elif b["type"] == "table":
            paper.table([[Verbatim(c) for c in r] for r in b["rows"]], b.get("widths"))
        elif b["type"] == "list":
            paper.items([Verbatim(t) for t in b["items"]], b.get("ordered", False))
        else:
            paper.text(Verbatim(b["text"]))


def _summary(paper: Paper, m: dict) -> None:
    u, show, code = unit_text(m["unit"]), m["show"], m["code"]
    rows = [["Resultado", "Importe"], [f"Costo directo por {u}", show(m["cost"]["direct"]) + code], [f"Precio unitario por {u}, sin IVA", show(m["cost"]["unit_price_before_tax"]) + code]]
    if m["quantity"]:
        rows += [["Cantidad de obra", f"{m['quantity']:,.12g} {u}"], ["Presupuesto sin IVA", show(m["subtotal"]) + code]]
        rows += [[f"IVA ({m['vat'] * 100:g} %)", show(m["tax"]) + code], ["Presupuesto total con IVA", show(m["total"]) + code]] if m["vat_given"] else []
    paper.table(rows, [3, 2], strong=(len(rows) - 1,))
    missing = [t for t, absent in (("la cantidad de obra", not m["quantity"]), ("la tasa de IVA", not m["vat_given"])) if absent]
    if missing:
        paper.note(f"La consulta no indica {' ni '.join(missing)}. El Excel tiene la celda para escribirla y recalcula el total.")
    if not m["wage_given"] and m["labor"]:
        paper.note("La consulta no indica factor de salario real: los salarios se usan como se dieron.")


def _price_study(paper: Paper, out: dict, m: dict) -> None:
    u, show, study = unit_text(m["unit"]), m["show"], out["study"]
    number = f'"{MARK.get(m["currency"], "")}"#,##0'
    paper.heading("Matriz de análisis de precio unitario")
    rows, strong, group = [["Concepto", "Unidad", f"Cantidad por {u}", "Precio", "Importe"]], [], []
    for key, title in apu.GROUPS:
        items = m["items"][key]
        if not items:
            continue
        group.append(len(rows))
        rows.append([title])
        rows += [[i["description"] if key != "minor_tools" else f"{m['tools'] * 100:g} % de la mano de obra", apu.PERIODS.get(i["unit"], unit_text(i["unit"])), f"{float(i['quantity']):,.4f}",
                  show(float(i["unit_price"])), show(float(i["cost"]))] for i in items]
        rows.append([f"Subtotal {title.lower()}", "", "", "", show(m["groups"][key])])
    strong.append(len(rows))
    rows.append(["Costo directo", "", "", "", show(m["cost"]["direct"])])
    rows += [[f"{title} ({m[key + '_pct'] * 100:g} %)", "", "", "", show(m["cost"][key])] for key, title in apu.CLOSING if m["cost"][key]]
    strong.append(len(rows))
    rows.append([f"Precio unitario por {u}, sin IVA", "", "", "", show(m["cost"]["unit_price_before_tax"])])
    paper.table(rows, [3.1, 1, 1.35, 1.3, 1.3], strong, group)
    if out.get("assumed"):
        paper.text(_assumed(out))
    waste = [f"{x['name']} {x['waste'] * 100:g} %" for x in m["materials"] if x["waste"]]
    paper.note(f"Rendimiento: {m['yield']:g} {u} por {'jornada' if m['per'] == 'day' else 'hora'}. " + (f"Desperdicio incluido: {', '.join(waste)}. " if waste else "")
               + (f"Los salarios llevan un factor de salario real de {m['wage_factor']:g}. " if m["wage_given"] else "")
               + "Los indirectos se aplican al costo directo; el financiamiento, a la suma anterior; la utilidad, al acumulado. PTAH calcula con decimales exactos y aquí se muestran centavos.")
    paper.heading("Distribución de costos")
    parts, q = study["distribution"], m["quantity"] or 1
    paper.table([["Rubro", f"Por {u}", *(["Total de la obra"] if m["quantity"] else []), "Parte del precio"],
                 *[[p["name"], show(p["cost"]), *([show(p["cost"] * q)] if m["quantity"] else []), f"{p['share'] * 100:.1f} %"] for p in parts]])
    paper.chart("Presupuesto por rubro, sin IVA" + (f" ({m['currency']})" if m["currency"] else "") if m["quantity"] else f"Precio por rubro, por {u}{m['code']}", [p["name"] for p in parts], [("Importe", [p["cost"] * q for p in parts], NAVY)], number)
    paper.heading("Sensibilidad de precios")
    paper.text(f"Precio unitario por {u} si cambia un solo dato y los demás quedan igual. Cada valor es un cálculo completo de PTAH.")
    moves, steps = study["sensitivity"], study["steps"]
    paper.table([["Dato que cambia", *[f"{s * 100:+.0f} %" for s in steps]], *[[r["name"], *[show(v) for v in r["prices"]]] for r in moves]], [2.4, 1, 1, 1, 1])
    lo, hi, base = steps.index(-0.10), steps.index(0.10), study["price"]
    paper.chart(("Cambio en el presupuesto" if m["quantity"] else "Cambio en el precio unitario") + f" al mover cada dato 10 %" + (f" ({m['currency']})" if m["currency"] else ""), [r["name"] for r in moves],
                [("Baja 10 %", [(r["prices"][lo] - base) * q for r in moves], LOW), ("Sube 10 %", [(r["prices"][hi] - base) * q for r in moves], GOLD)], number, min(6.0, 1.7 + 0.32 * len(moves)))


def _calc_section(paper: Paper, out: dict) -> None:
    paper.heading(out["title"])
    given = [[label(k), " ".join(x for x in (val, unit) if x)] for k, v in out["result"]["inputs"].items() for k, val, unit in _rows(v["value"], k)]
    paper.heading("Resultado", 2)
    paper.table([["Magnitud", "Valor", "Unidad"], *[[label(k), v, u] for k, v, u in _rows(out["result"]["outputs"])]], [2.4, 1.4, 1])
    if out.get("assumed"):
        paper.text(_assumed(out))
    paper.heading("Datos de entrada", 2)
    paper.table([["Dato", "Valor"], *(given or [["-", "-"]])], [2, 1.6])
    paper.heading("Método", 2)
    paper.text(out["result"]["formula"])
    for title, key in (("Referencias", "references"), ("Hipótesis", "assumptions"), ("Límites de validez", "validity"), ("Advertencias", "warnings")):
        if out["result"][key]:
            paper.heading(title, 3)
            paper.items(out["result"][key])


def label(path: str) -> str:
    return path.replace("_", " ")


def unit_text(u: str) -> str:
    return re.sub(r"(?<=[a-z])\^?2$", "²", re.sub(r"(?<=[a-z])\^?3$", "³", u))


def _verification(paper: Paper, calcs: list, checks: list) -> None:
    paper.heading("Verificación")
    if checks:
        paper.heading("Integridad de este documento", 2)
        paper.table([["Comprobación", "Módulo", "Resultado", "Detalle"], *[[c["check"], c["by"], c["status"], c["detail"]] for c in checks]], [2.4, 0.8, 0.9, 2.2])
    if calcs:
        paper.heading("Revisión de los cálculos por AEGIS", 2)
        gates = list(GATES.values())[:5]
        got = [dict(_gates(c)) for c in calcs]
        paper.table([["Cálculo", *gates], *[[c["title"], *[g.get(k, "-") for k in gates]] for c, g in zip(calcs, got)]], [1.8, 1, 1.2, 0.9, 0.9, 1.1])
    paper.note(NOTICE)


def _word(title: str, turns: list, checks: list, subtitle: str) -> tuple[bytes, list, int]:
    paper = Paper(title, subtitle, _stamp())
    calcs = [c for t in turns for c in t["calcs"]]
    prices, expected = [(c, _priced(c)) for c in calcs if c["calc"] == "apu_matrix"], []
    if prices:
        paper.heading("Resumen")
        _summary(paper, prices[-1][1])
    for t in turns:
        if t["role"]:
            paper.heading("Consulta" if t["role"] == "user" else "Respuesta de HORUS")
            _render(paper, _blocks(t["text"]) or [{"type": "paragraph", "text": tr("(sin texto)")}])
        for out in t["calcs"]:
            m = next((m for c, m in prices if c is out), None)
            if m:
                _price_study(paper, out, m)
                expected += [(n, m["show"](v)) for n, v in (("costo directo", m["cost"]["direct"]), ("precio unitario", m["cost"]["unit_price_before_tax"]),
                                                             *((f"presupuesto {k}", m[k]) for k in (("subtotal", "tax", "total") if m["vat_given"] else ("subtotal",)) if m["quantity"] and m is prices[-1][1]))]
            else:
                _calc_section(paper, out)
        for out in t["sheets"]:
            paper.heading("Hoja de cálculo", 2)
            paper.table(_sheet_rows(out), [1.4, 2.2, 1.3, 1])
    _verification(paper, calcs, checks)
    return paper.bytes(), expected, 2 * len(prices)


def _trials(m: dict, out: dict, where: dict) -> list:
    """Changes made to the finished workbook, each with the price PTAH gives for the same change."""
    raw, base, trials = out["inputs"], out["study"]["price"], []
    at = lambda ref: (ref.rsplit("!", 1)[0].strip("'"), ref.rsplit("!", 1)[1].replace("$", ""))
    ref, data, result = where["ref"], where["sheets"]["Datos"], where["unit_price"]
    add = lambda name, change, inputs: trials.append((name, change, result, apu.price(inputs)))
    for n, (row, mat) in enumerate(zip(where["rows"].get("materials", []), m["materials"])):
        change = lambda key, v, n=n: {**raw, "materials": [{**r, key: v} if k == n else r for k, r in enumerate(raw["materials"])]}
        add(f"precio de {mat['name']}", {(data, f"E{row}"): mat["price"] * 1.1}, change("unit_price", mat["price"] * 1.1))
        add(f"desperdicio de {mat['name']}", {(data, f"D{row}"): 0.08}, change("waste_pct", "8 %"))
        add(f"cantidad de {mat['name']}", {(data, f"C{row}"): mat["quantity"] * 1.25}, change("quantity", mat["quantity"] * 1.25))
    add("rendimiento", {at(ref["yield"]): m["yield"] * 1.2}, {**raw, "productivity": {**raw["productivity"], "value": m["yield"] * 1.2}})
    for key in ("tools", "indirect", "financing", "profit"):
        if key != "tools" or m["labor"]:
            add(key, {at(ref[key]): 0.07}, {**raw, ("minor_tools" if key == "tools" else key) + "_pct": "7 %"})
    if m["labor"]:
        add("factor de salario real", {at(ref["wage"]): m["wage_factor"] * 1.3}, {**raw, "labor": [{**r, "rate": apu.num(r["rate"]) * 1.3} for r in raw["labor"]]})
    q = m["quantity"] or 1
    trials.append(("cantidad de obra", {at(ref["quantity"]): q * 3}, where["subtotal"], _cents(base * q * 3)))
    trials.append(("IVA", {at(ref["vat"]): 0.16}, where["total"], _cents(_cents(base * q) + _cents(_cents(base * q) * 0.16))))
    return trials


def _excel(title: str, turns: list, checks: list) -> tuple[bytes, list, list, int]:
    calcs = [c for t in turns for c in t["calcs"]]
    prices = [(c, _priced(c)) for c in calcs if c["calc"] == "apu_matrix"]
    money = {m["currency"] for _, m in prices}
    book, expected, trials, last = Book(money.pop() if len(money) == 1 else ""), [], [], None
    for n, (out, m) in enumerate(prices, 1):
        where = add_apu(book, {**m, "unit": unit_text(m["unit"]), "materials": [{**x, "unit": unit_text(x["unit"])} for x in m["materials"]]}, out["study"], checks, _origin(out), f" {n}" if len(prices) > 1 else "", _gates(out))
        expected += [("costo directo", where["direct"], m["cost"]["direct"]), ("precio unitario", where["unit_price"], m["cost"]["unit_price_before_tax"]),
                     *((k, where[k], m[k]) for k in ("subtotal", "total") if m["quantity"]),
                     *((f"sensibilidad de {r['name']}", cell, v) for r, cells in zip(out["study"]["sensitivity"], where["sensitivity"]) for cell, v in zip(cells, r["prices"]))]
        trials += _trials(m, out, where)
    cell = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?(e[-+]?\d+)?", v) else v
    for n, out in enumerate((c for c in calcs if c["calc"] != "apu_matrix"), 1):
        name = book.sheet(f"{n} {out['calc']}"[:31], out["title"], [48, 24, 22, 16])
        row = 8
        for head, rows in ((["Dato", "Valor", "Unidad"], [x for k, v in out["result"]["inputs"].items() for x in _rows(v["value"], k)]),
                           (["Resultado", "Valor", "Unidad"], list(_rows(out["result"]["outputs"])))):
            book.line(name, row, head, ["head", "headr", "head"])
            for row, (k, v, u) in enumerate(rows, row + 1):
                book.line(name, row, [label(k), cell(v), u], ["text", "general", "text"])
            row += 2
        if out.get("assumed"):
            book.put(name, row, 0, _assumed(out), "note")
            row += 2
        book.line(name, row, ["Revisión del cálculo por AEGIS", "Estado"], "head")
        for row, g in enumerate(_gates(out), row + 1):
            book.line(name, row, g, "text")
    for n, out in enumerate((s for t in turns for s in t["sheets"]), 1):
        name = book.sheet(f"Hoja {n}", "Hoja de cálculo", [30, 48, 20, 18])
        for row, r in enumerate(_sheet_rows(out), 8):
            book.line(name, row, [r[0], r[1], cell(r[2]), r[3]] if row > 8 else r, ["text", "text", "general", "text"] if row > 8 else "head")
    if any(t["role"] for t in turns):
        last = book.sheet("Consulta", title[:200], [16, 118], _stamp())
        book.line(last, 8, ["Autor", "Texto"], "head")
        for row, t in enumerate(turns, 9):
            book.line(last, row, ["Consulta" if t["role"] == "user" else "HORUS", Verbatim(MARKS.sub("", t["text"])[:30_000])], ["wrap", "wrap"])
    if not prices and checks:
        name = book.sheet("Verificación", "Verificación", [46, 16, 16, 60])
        book.line(name, 8, ["Integridad del documento", "Módulo", "Resultado", "Detalle"], "head")
        for row, c in enumerate(checks, 9):
            book.line(name, row, [c["check"], c["by"], c["status"], c["detail"]], ["text", "text", "ok", "text"])
        book.put(name, row + 2, 0, NOTICE, "note")
    return book.bytes(title), expected, trials, 3 * len(prices)


def _finish(title: str, turns: list, fmt: str, subtitle: str) -> tuple[bytes, dict]:
    """Writes the file, checks its bytes, and writes it again with those results until they describe the very file delivered."""
    checks: list = []
    for _ in range(4):
        if fmt == "docx":
            data, expected, charts = _word(title, turns, checks, subtitle)
            found = integrity.document(data, expected, charts)
        else:
            data, expected, trials, charts = _excel(title, turns, checks)
            found = integrity.workbook(data, expected, trials, charts)
        if any(c["status"] != integrity.PASS for c in found):
            raise RuntimeError("the report did not pass its own checks: " + "; ".join(f"{c['check']}: {c['detail']}" for c in found if c["status"] != integrity.PASS)[:600])
        if found == checks:
            return data, integrity.seal(data, checks)
        checks = found
    raise RuntimeError("the checks of the report did not settle")


def _calculated(c: dict, text: str) -> dict:
    """The calculation done again here, with the terms of the job. Older conversations carry none: they are read from the consultation."""
    out = engine.calculate(c["calc"], c["inputs"], c.get("claims"), c.get("limits"), c.get("rules"), c.get("claim_tol"))
    out |= {"inputs": c["inputs"], "assumed": c.get("assumed") or [], "job": c.get("job")}
    if c["calc"] == "apu_matrix" and not out["job"]:
        from amonra import chat  # pylint: disable=import-outside-toplevel  # the conversation module is only needed for these
        unit = str(out["result"]["outputs"]["output_unit"])
        out["job"] = {**apu.terms(text), "wage_factor": None, "quantity": apu.amount(chat.job_in(text, unit), unit)}
    return out


def single(c: dict) -> tuple[bytes, dict]:
    out = _calculated(c, "")
    return _finish(f"Memoria de cálculo: {out['title']}", [{"role": "", "text": "", "calcs": [out], "sheets": []}], c.get("format") or "docx", "Memoria de cálculo")


def docx(c: dict) -> bytes:
    return single(c)[0]


def _sheet_rows(out: dict) -> list:
    return [["Dato", "Fórmula", "Valor", "Unidad"], *[[v["name"], "supuesto por el modelo" if v["name"] in out["assumed"] else "resultado anterior" if v["name"] in out["earlier"] else "dato", v["value"], ""] for v in out["values"]],
            *[[r["name"], r["expr"], f"{r['value']:.9g}", r["unit"]] for r in out["steps"]]]


def checked(title: str, messages: list, fmt: str) -> tuple[bytes, dict]:
    """A conversation as a Word report or an Excel workbook, with the result of its checks. Every calculation is computed again here."""
    turns, said = [], ""
    for m in messages:
        said += "\n" + m["text"] if m["role"] == "user" else ""
        calcs = [_calculated(c, said) for c in m.get("calcs", [])]
        sheets = [{**worksheet.run(c["values"], c["steps"]), "assumed": c.get("assumed", []), "earlier": c.get("earlier", [])} for c in m.get("sheets", [])]
        if any(c["calc"] == "apu_matrix" for c in calcs):  # the budget already says what the sheet of totals says
            sheets = [s for s in sheets if not {"precio_unitario", "cantidad"} <= {v["name"] for v in s["values"]}]
        turns.append({"role": m["role"], "text": _readable(m["text"]) if m["role"] == "assistant" else m["text"], "calcs": calcs, "sheets": sheets})
    return _finish(title, turns, fmt, "Análisis de precio unitario y presupuesto" if any(c["calc"] == "apu_matrix" for t in turns for c in t["calcs"]) else "Informe técnico")


def conversation(title: str, messages: list, fmt: str) -> bytes:
    return checked(title, messages, fmt)[0]