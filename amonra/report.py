"""A calculation as a Word report, written by ANUBIS and checked by AEGIS GATE 6 before it is sent."""
from __future__ import annotations

import time

from anubis.docxw import write_docx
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