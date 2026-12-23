"""Checks of a finished document, made on its bytes: OSIRIS opens it again and AEGIS GATE 6 reviews its container.

Nothing here trusts the code that wrote the file. A check that did not run is not reported.
"""
from __future__ import annotations

import hashlib
import io
import re
import zipfile

from anubis import formula as fx, ooxml
from osiris import verify
from ptah.deliverables import binary_integrity

PASS, FAIL = "Correcta", "Falla"


def check(name: str, by: str, ok: bool, detail: str) -> dict:
    return {"check": name, "by": by, "status": PASS if ok else FAIL, "detail": detail}


def close(a, b, tol=1e-9) -> bool:
    return isinstance(a, (int, float)) and abs(a - b) <= tol * max(1.0, abs(a), abs(b))


class Cells:
    """A workbook read from its bytes that can be calculated again with other data."""

    def __init__(self, data: bytes):
        book = ooxml.read_xlsx(data, max_rows=5000, audit=False)
        self.cells = {s["name"]: {ref: c for row in s["rows"] for ref, c in row["cells"].items()} for s in book["sheets"]}

    def value(self, sheet: str, ref: str, changed: dict | None = None):
        changed, done = changed or {}, {}

        def get(s, r):
            r = r.replace("$", "").upper()
            if (s, r) in changed:
                return changed[s, r]
            if (s, r) not in done:
                c = self.cells.get(s, {}).get(r)
                done[s, r] = fx.evaluate(c["f"], lambda other, x: get(other or s, x)) if isinstance(c, dict) else c
            return done[s, r]
        return get(sheet, ref)


def _pictures(data: bytes, folder: str) -> tuple[int, int]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        charts = [n for n in names if re.search(rf"^{folder}/charts/chart\d+\.xml$", n)]
        for n in charts:
            ooxml._xml(z, n)
        return sum(n.startswith(f"{folder}/media/") for n in names), len(charts)


def _gate(data: bytes, fmt: str) -> dict:
    g = binary_integrity(f"informe.{fmt}", len(data), data)
    return check("Contenedor del archivo (puerta 6)", "AEGIS", g["status"] != "FAIL", "Abre sin errores" if g["status"] != "FAIL" else "; ".join(g["findings"])[:200])


def _serious(problems) -> list:
    return [p for p in problems or [] if not p.startswith("placeholder")]  # words the visitor wrote are not our placeholders


def workbook(data: bytes, expected: list, trials: list, charts: int) -> list[dict]:
    """expected: [(name, (sheet, cell), value of PTAH)]. trials: [(name, {input cell: new value}, output cell, value of PTAH)]."""
    problems = _serious(verify._xlsx(data))
    audit = ooxml.read_xlsx(data, max_rows=0)["formula_audit"]
    out = [_gate(data, "xlsx"), check("Fórmulas recalculadas al abrir el archivo", "OSIRIS", not problems and not audit["unsupported"],
                                      f"{audit['checked']} fórmulas, sin diferencias" if not problems and not audit["unsupported"] else "; ".join(problems)[:200] or "hay fórmulas que no se pudieron revisar")]
    cells = Cells(data)
    if expected:
        bad = [n for n, at, v in expected if not close(cells.value(*at), v)]
        out.append(check("Importes iguales a los de PTAH", "OSIRIS", not bad, f"{len(expected)} importes comparados" if not bad else "Difieren: " + ", ".join(bad[:4])))
    if trials:
        bad = [n for n, change, at, v in trials if not close(cells.value(*at, change), v, 1e-8)]
        out.append(check("El libro responde a cambios de datos", "OSIRIS", not bad, f"{len(trials)} cambios probados contra PTAH" if not bad else "Fallan: " + ", ".join(bad[:4])))
    pictures, drawn = _pictures(data, "xl")
    out.append(check("Logotipo y gráficas", "OSIRIS", pictures >= 1 and drawn == charts, f"Logotipo incluido, {drawn} gráficas"))
    return out


def document(data: bytes, expected: list, charts: int) -> list[dict]:
    """expected: [(name, text that must be in the document)]."""
    problems = _serious(verify._docx(data))
    read = ooxml.read_docx(data, max_chars=2_000_000)
    out = [_gate(data, "docx"), check("Contenido leído del archivo", "OSIRIS", not problems and not read["external_links"],
                                      f"{read['paragraphs']} párrafos y {len(read['tables'])} tablas" if not problems else "; ".join(problems)[:200])]
    if expected:
        bad = [n for n, v in expected if v not in read["text"]]
        out.append(check("Importes iguales a los de PTAH", "OSIRIS", not bad, f"{len(expected)} importes comparados" if not bad else "Faltan: " + ", ".join(bad[:4])))
    pictures, drawn = _pictures(data, "word")
    out.append(check("Logotipo y gráficas", "OSIRIS", pictures >= 1 and drawn == charts, f"Logotipo incluido, {drawn} gráficas"))
    return out


def seal(data: bytes, checks: list[dict]) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "passed": sum(c["status"] == PASS for c in checks), "of": len(checks),
            "checks": [{k: c[k] for k in ("check", "by", "status")} for c in checks]}