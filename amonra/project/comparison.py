"""The scenario comparison as a document: every alternative is calculated again here, never taken from the page."""
from __future__ import annotations

import io
import re

from amonra import i18n, integrity
from amonra.i18n import tr
from amonra.project import brief, files, scenarios
from amonra.workbook import NAVY, Book, Formula

FORMATS = {"pdf": files.FORMATS["pdf"][1], "xlsx": files.FORMATS["xlsx"][1]}
ROWS = (("Costo sin IVA", "total", 2), ("Costo por m²", "per_m2", 2), ("Días hábiles", "days", 0), ("Concreto, m³", "concrete_m3", 1), ("Acero, kg", "steel_kg", 0),
        ("Muro, m²", "wall_m2", 0), ("Transmitancia, W/m²K", "U", 2), ("Claro crítico, m", "span", 2))
NOTE = "Cada alternativa es un cálculo completo del proyecto con los datos indicados; todo lo demás queda igual. Es un anteproyecto: no autoriza la construcción."
money = lambda k: k in ("total", "per_m2")
MARK = "ABCDEF"


def _show(key: str, places: int, v: float) -> str:
    return ("$" if money(key) else "") + f"{v:,.{places}f}"


def _gap(key: str, places: int, v: float) -> str:
    return "" if abs(v) < 0.5 * 10 ** -places else ("+" if v > 0 else "−") + _show(key, places, abs(v))


def _pdf(spec: dict, got: list) -> bytes:
    good, base = [(m, a) for m, a in zip(MARK, got) if a["summary"]], got[0]["summary"]
    heads, widths = [m for m, _ in good], [2.2, *[1.5] * len(good)]
    out = [("p", NOTE), ("h1", "Alternativas"), ("table", [["Clave", "Alternativa", "Cambio"], *[[m, a["name"], scenarios.describe(a["change"]) if a["change"] else "Sin cambios"] for m, a in zip(MARK, got)]], [0.6, 3, 3.4])]
    out += [("h1", "Indicadores"), ("table", [["Indicador", *heads], *[[name, *[_show(k, n, a["summary"][k]) for _, a in good]] for name, k, n in ROWS]], widths)]
    if len(good) > 1:
        out += [("h1", "Diferencia con el proyecto actual"), ("table", [["Indicador", *heads[1:]], *[[name, *[_gap(k, n, a["summary"][k] - base[k]) or "0" for _, a in good[1:]]] for name, k, n in ROWS]], widths[:-1])]
    names = list(dict.fromkeys(c["name"] for _, a in good for c in a["chapters"]))
    cost = lambda a, name: next((c["amount"] for c in a["chapters"] if c["name"] == name), 0.0)
    out += [("h1", "Costo por capítulo"), ("table", [["Capítulo", *heads], *[[n, *[files.mxn(cost(a, n)) for _, a in good]] for n in names], ["Total sin IVA", *[files.mxn(a["summary"]["total"]) for _, a in good]]], widths, True)]
    out += [("h1", "Alertas e incompatibilidades"), ("table", [["Clave", "Resultado"], *[[m, a["error"] or "; ".join(f"{tr(p['title'])} ({tr(p['level'])})" for p in a["problems"]) or "Ninguna"] for m, a in zip(MARK, got)]], [0.6, 6.4])]
    place = spec["place"] or "Ubicación por definir"
    return files.press(tr(spec["name"]), "Comparación de escenarios", 1, [tr(place), tr(f"{len(got)} alternativas calculadas")], files._said(out))  # pylint: disable=protected-access


def _xlsx(got: list) -> tuple[bytes, list, list]:
    book, expected = Book("MXN"), []
    good = [a for a in got if a["summary"]]
    names = list(dict.fromkeys(c["name"] for a in good for c in a["chapters"]))
    S = book.sheet("Comparación", "Comparación de escenarios", [40, *[24] * len(good)], NOTE, True)
    book.line(S, 9, ["Costo por capítulo", *[a["name"] for a in good]], ["head", *["headr"] * len(good)])
    last = 9 + len(names)
    for n, name in enumerate(names, 10):
        book.line(S, n, [name, *[next((c["amount"] for c in a["chapters"] if c["name"] == name), 0.0) for a in good]], ["text", *["money"] * len(good)])
    cols = [chr(66 + k) for k in range(len(good))]
    book.line(S, last + 1, ["Total sin IVA", *[Formula(f"=SUM({c}10:{c}{last})") for c in cols]], "grandm")
    book.line(S, last + 2, ["Diferencia con el proyecto actual", *[Formula(f"={c}{last + 1}-$B{last + 1}") for c in cols]], ["text", *["dmoney"] * len(good)])
    book.line(S, last + 3, ["Diferencia, %", *[Formula(f"=({c}{last + 1}-$B{last + 1})/$B{last + 1}") for c in cols]], ["text", *["pct"] * len(good)])
    for c, a in zip(cols, good):
        expected += [(f"total {c}", (S, f"{c}{last + 1}"), a["summary"]["total"]), (f"diferencia {c}", (S, f"{c}{last + 2}"), a["summary"]["total"] - good[0]["summary"]["total"])]
    row = last + 5
    book.line(S, row, ["Indicador", *[a["name"] for a in good]], ["head", *["headr"] * len(good)])
    for n, (name, key, _) in enumerate(ROWS[1:], row + 1):
        book.line(S, n, [name, *[a["summary"][key] for a in good]], ["text", *[("money" if money(key) else "num")] * len(good)])
    row += len(ROWS) + 1
    book.line(S, row, ["Alertas e incompatibilidades", *["; ".join(tr(p["title"]) for p in a["problems"]) or "Ninguna" for a in good]], "wrap")
    for n, a in enumerate((a for a in got if a["error"]), row + 1):
        book.line(S, n, [a["name"], a["error"]], "wrap")
    book.charts.append((S, f"A{row + 4}", {"title": "Costo sin IVA, MXN", "number": "#,##0", "floor": 0, "size": (900, 120 + 55 * len(good)), "series": [{"name": "Costo", "categories": [S, 8, 1, 8, len(good)], "values": [S, last, 1, last, len(good)], "color": NAVY}]}))
    book.setup[S]["area"] = (row + 6 + 3 * len(good) + 8, max(4, len(good)))
    first = good[0]["chapters"][0]["amount"]
    trials = [("sube un capítulo", {(S, "B10"): first + 1000.0}, (S, f"B{last + 1}"), good[0]["summary"]["total"] + 1000.0)]
    return book.bytes("Comparación de escenarios"), expected, trials


def write(spec: dict, variants: list, fmt: str) -> tuple[bytes, dict, str]:
    """(bytes, seal, file name). Raises RuntimeError if the file does not pass its own checks."""
    spec = brief.normal(spec)
    got = scenarios.compare(spec, variants)
    if got[0]["error"]:
        raise brief.BriefError(got[0]["error"])
    if fmt == "xlsx":
        data, expected, trials = _xlsx(got)
        checks = integrity.workbook(data, expected, trials, 1)
    else:
        from pypdf import PdfReader  # pylint: disable=import-outside-toplevel
        data = _pdf(spec, got)
        pages = PdfReader(io.BytesIO(data)).pages
        text = re.sub(r"\s+", " ", " ".join(p.extract_text() or "" for p in pages))
        sums = [files.mxn(a["summary"]["total"]) for a in got if a["summary"]]
        checks = [integrity.check("El PDF se abre y tiene texto", "OSIRIS", len(text) > 400, f"{len(pages)} páginas"), integrity.check("Importes iguales a los del proyecto", "OSIRIS", all(x in text for x in sums), f"{len(sums)} importes comparados")]
    bad = [c for c in checks if c["status"] != integrity.PASS]
    if bad:
        raise RuntimeError("the comparison did not pass its own checks: " + "; ".join(f"{c['check']}: {c['detail']}" for c in bad)[:400])
    name = re.sub(r"[^a-z0-9]+", "-", files.drawings_ascii(tr(spec["name"])).lower()).strip("-")[:50] or "proyecto"
    return data, integrity.seal(data, checks), f"horus-{name}-{'scenarios' if i18n.lang() == 'en' else 'escenarios'}.{fmt}"
