"""Reads the data a person wrote, and repairs how a model copied them, without ever inventing one."""
from __future__ import annotations

import json
import math
import re
import unicodedata

from amonra import apu, engine, reader, worksheet
from amonra.dialog.review import VALUE, _load, _plain, _quantities, priced
from amun.selfcheck import evidence as ptah_evidence
from ptah.units import Quantity, UnitError, as_q

MISSING = re.compile(r"(\w+): a unit is required \(expected ([^)]+)\)")
BARE = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*$")
BLANK = {"", "?", "-", "n/a", "na", "none", "null", "unknown", "desconocido", "desconocida"}
COUNTED = re.compile(r"^\s*(-?\d[\d,]*(?:\.\d+)?)\s*(?:años?|years?|yrs?|(?:MXN|USD|EUR|COP|CLP|PEN|ARS|BRL|GBP|CAD)(?:\s*/\s*(?:año|year|yr))?)\s*$", re.I)


def tidy_inputs(node):
    """What the model writes for "not given" is left out, and "10 años", "8 %" (of a percentage) or "319890 MXN" become the plain
    numbers PTAH takes there. No value changes."""
    if isinstance(node, list):
        return [tidy_inputs(v) for v in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for k, v in node.items():
        if v is None or isinstance(v, str) and v.strip().lower() in BLANK:
            continue
        if isinstance(v, str):
            m = COUNTED.match(v) or (re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*%\s*$", v) if k.endswith("_pct") else None)
            v = float(m.group(1).replace(",", "")) if m else v
            v = int(v) if isinstance(v, float) and v.is_integer() else v
        out[k] = tidy_inputs(v)
    return out


def complete_units(calc: str, inputs):
    """Adds a unit only where it is not a guess: to a zero, or to a number the same request already gives with that kind of
    unit. Anything else stays as it came, and PTAH refuses it."""
    def walk(node):
        for k, v in (node.items() if isinstance(node, dict) else enumerate(node)):
            if isinstance(v, (dict, list)):
                yield from walk(v)
            else:
                yield node, k, v
    if not isinstance(inputs, dict):
        return inputs
    inputs = json.loads(json.dumps(inputs))
    for _ in range(12):
        try:
            engine.calculate(calc, inputs)
            return inputs
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            m = MISSING.search(str(exc))
        if not m:
            return inputs
        key, unit, changed = m.group(1), m.group(2), False
        given = {}
        for _, _, v in walk(inputs):
            if isinstance(v, str) and not BARE.match(v):
                try:
                    as_q(v, unit)
                    number, _, own = v.strip().partition(" ")
                    given[float(number)] = own
                except (UnitError, ValueError):
                    continue
        for node, k, v in list(walk(inputs)):
            if k != key or isinstance(v, bool) or not (isinstance(v, (int, float)) or isinstance(v, str) and BARE.match(v)):
                continue
            if float(v) == 0 and node is inputs:
                del node[k]  # an optional property sent as zero was not given; a required one is asked for again
                changed = True
            elif float(v) == 0 or float(v) in given:
                node[k], changed = f"{v} {given.get(float(v)) or unit}", True
        if not changed:
            return inputs
    return inputs


PER = {**dict.fromkeys(("jornada", "jornal", "día", "dia", "shift", "jor", "jor."), "day"), **dict.fromkeys(("hora", "h", "hr"), "hour")}
FIGURE = re.compile(r"^\s*\$?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:MXN|USD|EUR|COP|CLP|PEN|ARS|BRL|GBP|CAD|%)?\s*(?:/|por\s+)?\s*([^\s\d/%]*[²³23]?)\s*$", re.I)


def plain_row(row: dict) -> dict:
    """A row whose figures came with their unit ("2450 MXN/m3", "850 MXN/jornada", "0.12 m3"), as the bare numbers PTAH takes."""
    for key in ("quantity", "unit_price", "rate", "waste_pct"):
        m = FIGURE.match(row[key]) if isinstance(row.get(key), str) else None
        if not m or re.fullmatch(r"\s*\d+(?:\.\d+)?\s*", row[key]):
            continue
        row[key], unit = m.group(1).replace(",", "") + (" %" if key == "waste_pct" and "%" in row[key] else ""), m.group(2)
        if unit and key == "rate" and unit.lower() in PER:
            row.setdefault("rate_per", unit)
        elif unit and key in ("quantity", "unit_price") and "rate" not in row:
            row["unit"] = row.get("unit") or unit
    return row


def tidy_apu(inputs: dict, given: str) -> dict:
    """The words of the trade in PTAH's terms: "jornada" is a day, and a material without unit takes the one the visitor wrote next to
    its quantity. The quantity itself is not repeated in the description. No value changes."""
    per = lambda v: PER.get(str(v).strip().lower(), v)
    out = dict(inputs)
    pace = out.get("productivity")
    if pace is not None and not (isinstance(pace, dict) and pace.get("per")):  # "15 m²/jornada", or a figure whose period the visitor wrote
        flat = str(pace.get("value")) if isinstance(pace, dict) else str(pace)
        n = re.search(r"\d+(?:\.\d+)?", flat.replace(",", ""))
        rate = r"\s*[^\s\d/]*[²³\d]?\s*(?:por|/|al|a la)\s*(jornada|jornal|d[ií]a|hora|h)\b"
        m = n and (re.search(rate, flat, re.I) or re.search(rf"rendimiento[^.;]{{0,60}}?(?<![\d.]){re.escape(n.group(0))}{rate}", given, re.I))
        if m:
            out["productivity"] = {"value": n.group(0), "per": m.group(1)}
    if isinstance(out.get("productivity"), dict) and "per" in out["productivity"]:
        out["productivity"] = {**out["productivity"], "per": per(out["productivity"]["per"])}
        m = re.match(r"\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*[^\d\s]", str(out["productivity"].get("value")))
        if m:  # "15 m²/day"
            out["productivity"]["value"] = m.group(1).replace(",", "")
    for group in ("materials", "labor", "equipment"):
        rows = []
        for row in out.get(group) or []:
            if isinstance(row, dict):
                row, name = plain_row(dict(row)), str(row.get("description") or "")
                number = re.escape(str(row.get("quantity") or ""))
                if "rate_per" in row:
                    row["rate_per"] = per(row["rate_per"])
                if group == "materials" and number:
                    near = rf"(?<![\d.,]){number}\s*([A-Za-z%][\w/%]*[²³]?)(?!\w)"
                    m = re.search(near, name) or re.search(near, given)
                    if m and not row.get("unit"):
                        row["unit"] = m.group(1)
                    name = re.sub(near + r"\s*$", "", name).strip() or name
                elif number:
                    name = re.sub(rf"^{number}\s+(?=\D)", "", name) or name
                if name:
                    row["description"] = name[0].upper() + name[1:]
            rows.append(row)
        if rows:
            out[group] = rows
    return out


def split_job(raw, given: str = ""):
    """(arguments PTAH takes, amount of work): the amount belongs to the job, not to the price of one unit."""
    try:
        args = json.loads(raw)
        inputs = _load(args["inputs"])
        if args.get("calc") != "apu_matrix":
            return raw, None
        job = inputs.get("job_quantity")
        inputs = reader.apu(given) or tidy_apu(inputs, given)  # a statement read whole is used as written, not as the model copied it
        inputs.pop("job_quantity", None)
        job = job or args.get("job_quantity", None)
        args.pop("job_quantity", None)
        return json.dumps({**args, "inputs": inputs}, ensure_ascii=False), job
    except (ValueError, TypeError, KeyError, AttributeError):
        return raw, None


def job_in(text: str, u: str):
    """The amount of work the visitor wrote, when only one quantity can be it: not a yield, a price or the quantity of one unit."""
    try:
        dims = tuple(Quantity(1.0, u.replace("²", "^2").replace("³", "^3")).dims)
    except (UnitError, ValueError):
        return None
    plain, found = _plain(text), {}
    for m in VALUE.finditer(plain):
        after = plain[m.end():m.end() + 24]
        if re.match(r"\s*(?:/|por\b|al\b|cada\b|per\b|(?:a|@|x|×)\s*\$?\s*\d)", after) or re.search(r"(?:rendimiento|yield)[^.;,]*$", plain[:m.start()], re.I):
            continue
        q = next(iter(_quantities(m.group(0))), None)
        if q and q[2] == dims and q[1] != 1:
            found[round(q[1], 9)] = m.group(0).strip()
    return next(iter(found.values())) if len(found) == 1 else None


def real_wages(raw, given: str):
    """(arguments with the real wage factor the visitor stated applied to their base wages, that factor or None)."""
    try:
        args = json.loads(raw)
        factor = apu.terms(given)["wage_factor"]
        if args.get("calc") != "apu_matrix" or not factor or factor == 1:
            return raw, None
        said = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", _plain(given))]
        inputs, done = apu.with_wage_factor(_load(args["inputs"]), factor, said)
        return (json.dumps({**args, "inputs": inputs}, ensure_ascii=False), factor) if done else (raw, None)
    except (ValueError, TypeError, KeyError, AttributeError):
        return raw, None


def job_total(content: str, job, given: str, vat: float | None = None) -> dict | None:
    """Unit price times amount of work, with units. None when they do not match: the model then has to ask or convert."""
    try:
        o = json.loads(content)["result"]["outputs"]
        codes = set(worksheet.MONEY.findall(given))
        money, u = codes.pop() if len(codes) == 1 else "", str(o["output_unit"])
        amount = f"{job} {u}" if isinstance(job, (int, float)) or re.fullmatch(r"[\d.,\s]+", str(job)) else str(job)
        parts = (("directo", "direct"), ("indirectos", "indirect"), ("financiamiento", "financing"), ("utilidad", "profit"), ("precio_unitario", "unit_price_before_tax"))
        rows = [(name, float(o[key])) for name, key in parts if float(o[key])]
        taxed = [{"name": "iva_obra", "expr": "total_obra * iva", "unit": money or "1"}, {"name": "total_con_iva", "expr": "total_obra + iva_obra", "unit": money or "1"}] if vat else []
        return worksheet.run({**{name: f"{v:.12g} {money or 1}/{u}" for name, v in rows}, "cantidad": amount, **({"iva": f"{vat:g} %"} if vat else {})},
                             [{"name": "total_obra" if name == "precio_unitario" else f"total_{name}", "expr": f"{name} * cantidad", "unit": money or "1"}
                              for name, _ in rows] + taxed)
    except (ValueError, TypeError, KeyError):  # UnitError and SheetError are ValueErrors
        return None


def fair_claims(raw):
    """Keeps only the claims AEGIS can compare: a claim without its unit, or about no output, would fail a sound calculation."""
    try:
        args = json.loads(raw)
        inputs = _load(args["inputs"])
        if tidy_inputs(inputs) != inputs:
            args["inputs"] = tidy_inputs(inputs)
            raw = json.dumps(args, ensure_ascii=False)
        whole = complete_units(str(args.get("calc")), _load(args["inputs"]))
        if whole != _load(args["inputs"]):
            args["inputs"] = whole
            raw = json.dumps(args, ensure_ascii=False)
        claims = _load(args.get("claims"))
        if not isinstance(claims, dict) or not claims:
            return raw
        outputs = engine.calculate(args["calc"], _load(args["inputs"]))["result"]["outputs"]
    except (ValueError, TypeError, KeyError, AttributeError):
        return raw
    keep = {}
    for k, v in claims.items():
        o = outputs.get(k)
        try:
            if isinstance(o, dict) and "value" in o:
                as_q(v, str(o["unit"]), k)
                keep[k] = v
        except UnitError:
            continue
    args["claims"] = keep
    if not keep:
        del args["claims"]
    return json.dumps(args)


WORDS = {w: n for n, ws in enumerate(("", "un uno una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")) for w in ws.split()} | {w: n for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}


def not_given(inputs, text: str, contents: list = ()) -> list[str]:
    """The figures of a calculation that are neither in the visitor's words or documents nor in an earlier result."""
    plain = _plain(text)
    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", plain)] + [
        float(WORDS[w]) for w in re.findall(r"[a-z]+", plain.lower()) if w in WORDS]
    done = [e["si"] for e in ptah_evidence(list(contents))] + priced(contents)[0]
    known = [(si, d) for _, si, d in _quantities(plain)]
    same = lambda a, b, tol=1e-6: abs(a - b) <= tol * max(abs(a), abs(b), 1e-12)
    out: list[str] = []

    def walk(node, path):
        if isinstance(node, dict):
            name = str(node.get("description") or node.get("name") or "")
            for k, v in node.items():
                if k not in ("description", "name", "source", "hours_per_day") or isinstance(v, (dict, list)):
                    walk(v, " ".join(x for x in (name or path, k) if x))
        elif isinstance(node, list):
            for v in node:
                walk(v, path)
        elif isinstance(node, (int, float)) and not isinstance(node, bool) or isinstance(node, str) and re.match(r"^\s*-?\d", node):
            shown = _plain(str(node))
            m = re.search(r"-?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?", shown)
            n = float(m.group(0).replace(",", ""))
            if n in (0, 1) or any(same(abs(n), k) for k in numbers) or any(same(n, k, 1e-3) for k in done):
                return
            if any(same(si, k) and d == dk for _, si, d in _quantities(shown) for k, dk in [*known, *((e["si"], tuple(e["dims"])) for e in ptah_evidence(
                    list(contents)) if e.get("dims"))]):
                return
            out.append(f"{path}: {node}")
    walk(inputs, "")
    fold = lambda t: "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))
    said = fold(text)
    for group in ("materials", "labor", "equipment"):  # a grade or a brand nobody mentioned changes what is being priced
        for row in (inputs.get(group) or []) if isinstance(inputs, dict) else []:
            name = str(row.get("description") or "") if isinstance(row, dict) else ""
            added = [w for w in re.findall(r"[a-z]{4,}|\d+(?:\.\d+)?", fold(name)) if w[:5] not in said]
            if added:
                out.append(f"{name}: texto añadido ({', '.join(added)})")
    return out


def slips(inputs, given: str) -> list[tuple[str, str, str]]:
    """(input, as sent, as the person wrote it) of the quantities that differ from a given one of the same kind only by a power of ten:
    54000 kN·m, or 54 N·m, where the message says 54 kN·m."""
    known, out = [(shown, abs(si), d) for shown, si, d in _quantities(_plain(given)) if si], []

    def walk(node, path):
        if isinstance(node, (dict, list)):
            for k, v in node.items() if isinstance(node, dict) else enumerate(node):
                walk(v, path if isinstance(node, list) else str(k))
        elif isinstance(node, str):
            for _, si, dims in list(_quantities(_plain(node)))[:1]:
                if dims == worksheet.ZERO or not si:
                    continue
                alike = [(shown, abs(si) / k) for shown, k, d in known if d == dims]
                if any(abs(r - 1) <= 1e-3 for _, r in alike):
                    continue
                off = [shown for shown, r in alike if 1 <= abs(round(math.log10(r))) <= 6 and abs(r / 10 ** round(math.log10(r)) - 1) <= 1e-6]
                if off:
                    out.append((path, node, off[0]))
    walk(inputs, "")
    return out
