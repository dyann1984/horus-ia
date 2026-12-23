"""A calculation as a Word report, written by ANUBIS and checked by AEGIS GATE 6 before it is sent."""
from __future__ import annotations

import re
import time

from amonra import engine, worksheet
from anubis.docxw import write_docx
from anubis.ooxml import write_xlsx
from osiris import verify
from ptah.deliverables import binary_integrity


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


def docx(out: dict) -> bytes:
    r, gates = out["result"], out["aegis"]["gates"]
    given = [[k, " ".join(x for x in (val, unit) if x), v["source"]]
             for k, v in r["inputs"].items() for _, val, unit in _rows(v["value"], k)]
    blocks = [
        {"type": "paragraph", "text": f"Memoria generada por HORUS IA V7 RA el {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. "
                                      f"Calculadora {out['calc']} ({out['agent']})."},
        {"type": "heading", "level": 1, "text": "Resultado"},
        {"type": "table", "rows": [["Magnitud", "Valor", "Unidad"], *map(list, _rows(r["outputs"]))]},
        {"type": "heading", "level": 1, "text": f"Verificación AEGIS: {out['aegis']['overall']}"},
        {"type": "table", "rows": [["Puerta", "Estado", "Hallazgos"],
                                   *[[g, v["status"], "; ".join(v["findings"])[:900]] for g, v in gates.items()]]},
        {"type": "heading", "level": 1, "text": "Datos de entrada"},
        {"type": "table", "rows": [["Dato", "Valor", "Fuente"], *(given or [["-", "-", "-"]])]},
        {"type": "heading", "level": 1, "text": "Método"},
        {"type": "paragraph", "text": r["formula"]}]
    for title, key in (("Referencias", "references"), ("Hipótesis", "assumptions"), ("Límites de validez", "validity"),
                       ("Advertencias", "warnings")):
        if r[key]:
            blocks += [{"type": "heading", "level": 2, "text": title}, {"type": "list", "items": r[key]}]
    blocks.append({"type": "paragraph", "italic": True, "text": "Comprobación automática: no sustituye la revisión ni la "
                                                                "firma de un profesional de la ingeniería."})
    data, _ = write_docx({"title": f"Memoria de cálculo: {out['title']}", "author": "HORUS IA", "blocks": blocks})
    if binary_integrity("memoria.docx", len(data), data)["status"] == "FAIL":
        raise RuntimeError("the report did not pass AEGIS GATE 6")
    return data


# ---------------------------------------------------------------- conversations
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


def _calc_blocks(out: dict) -> list:
    return [{"type": "heading", "level": 2, "text": f"Cálculo: {out['title']}"},
            {"type": "table", "rows": [["Magnitud", "Valor", "Unidad"], *map(list, _rows(out["result"]["outputs"]))]},
            {"type": "paragraph", "text": f"Método: {out['result']['formula']}"},
            {"type": "table", "rows": _gates(out)}]


GATES = {"GATE 1": "1. Evidencia", "GATE 2": "2. Fórmulas y unidades", "GATE 3": "3. Física", "GATE 4": "4. Normas",
         "GATE 5": "5. Geometría", "GATE 6": "6. Entregables"}
STATUS = {"PASS": "Correcta", "FAIL": "Falla", "UNKNOWN": "Sin dato", "NOT APPLICABLE": "No aplica"}


def _gates(out: dict) -> list:
    return [["Puerta de AEGIS", "Estado"], *[[GATES.get(g[:6], g), STATUS.get(v["status"], v["status"])] for g, v in out["aegis"]["gates"].items()]]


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


def _sheet_rows(out: dict) -> list:
    return [["Dato", "Fórmula", "Valor", "Unidad"], *[[v["name"], "supuesto por el modelo" if v["name"] in out["assumed"] else "resultado anterior" if v["name"] in out["earlier"] else "dato", v["value"], ""] for v in out["values"]],
            *[[r["name"], r["expr"], f"{r['value']:.9g}", r["unit"]] for r in out["steps"]]]


def _safe(value):
    """Text that a spreadsheet would run as a formula is stored as text."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@'" and value else value


def conversation(title: str, messages: list, fmt: str) -> bytes:
    """A conversation as a Word report or an Excel workbook. Every calculation is computed again here."""
    done = [[engine.calculate(c["calc"], c["inputs"], c.get("claims"), c.get("limits"), c.get("rules"), c.get("claim_tol"))
             for c in m.get("calcs", [])] for m in messages]
    chains = [[{**worksheet.run(c["values"], c["steps"]), "assumed": c.get("assumed", []), "earlier": c.get("earlier", [])} for c in m.get("sheets", [])] for m in messages]
    messages = [{**m, "text": _readable(m["text"])} if m["role"] == "assistant" else m for m in messages]
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    if fmt == "docx":
        blocks = [{"type": "paragraph", "text": f"Informe generado por HORUS IA, de ANURYX SYSTEMS, el {stamp}."}]
        for m, calcs, worked in zip(messages, done, chains):
            blocks.append({"type": "heading", "level": 1, "text": "Consulta" if m["role"] == "user" else "Respuesta de HORUS"})
            blocks += _blocks(m["text"]) or [{"type": "paragraph", "text": "(sin texto)"}]
            for out in calcs:
                blocks += _calc_blocks(out)
            for out in worked:
                blocks += [{"type": "heading", "level": 2, "text": "Hoja de cálculo"}, {"type": "table", "rows": _sheet_rows(out)}]
        blocks.append({"type": "paragraph", "italic": True, "text": "Comprobación automática: no sustituye la revisión ni la firma "
                                                                    "de un profesional responsable."})
        data, _ = write_docx({"title": title, "author": "HORUS IA", "blocks": blocks})
        problems = verify._docx(data)
    else:
        sheets = {"Conversación": [["Autor", "Texto"], *[["Consulta" if m["role"] == "user" else "HORUS", _safe(MARKS.sub("", m["text"])[:30_000])]
                                                          for m in messages], ["Generado", stamp]]}
        for n, out in enumerate((o for calcs in done for o in calcs), 1):
            cell = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?(e[-+]?\d+)?", v) else _safe(v)
            given = [[_safe(k), cell(val), _safe(unit)] for name, v in out["result"]["inputs"].items() for k, val, unit in _rows(v["value"], name)]
            sheets[f"{n} {out['calc']}"[:31]] = [
                [out["title"]], ["Dato", "Valor", "Unidad"], *given, [], ["Resultado", "Valor", "Unidad"],
                *[[_safe(k), cell(val), _safe(unit)] for k, val, unit in _rows(out["result"]["outputs"])], [],
                *_gates(out)]
        for n, out in enumerate((o for worked in chains for o in worked), 1):
            sheets[f"Hoja {n}"] = [[_safe(c) for c in row] for row in _sheet_rows(out)]
        data, _ = write_xlsx(sheets)
        problems = verify._xlsx(data)
    # OSIRIS opens the file again and AEGIS GATE 6 checks its container; words the visitor wrote are not our placeholders
    serious = [p for p in problems or [] if not p.startswith("placeholder")]
    if serious or binary_integrity(f"informe.{fmt}", len(data), data)["status"] == "FAIL":
        raise RuntimeError("the report did not pass its own checks")
    return data
