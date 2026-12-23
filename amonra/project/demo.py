"""The demonstration project: a real run whose result the welcome page shows. A test compares both.

    python -m amonra.project.demo     # writes web/lib/demo.json again
"""
from __future__ import annotations

import json
import os

from amonra.project.brief import analyse
from amonra.project.run import execute

TEXT = "Necesito construir una vivienda de 140 m² en dos niveles, con 3 recámaras y 3 baños, en un terreno de 9 x 18 m en Tecámac, Estado de México. Presupuesto de 1.4 millones."
PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "web", "lib", "demo.json")


def build() -> dict:
    a = analyse(TEXT)
    spec, origins = {**a["spec"], "name": "Casa Tecámac (demostración)"}, {k: "texto" for k in a["said"]}
    r = execute(spec, origins)
    return {"text": TEXT, "spec": spec, "origins": origins, "summary": r["summary"], "plan": r["plan"], "footing": r["design"]["foundation"], "slab_cm": r["design"]["slab"]["thickness_cm"], "roof": spec["roof"],
            "tasks": [{k: t[k] for k in ("id", "agent", "title", "result")} for t in r["tasks"]]}


if __name__ == "__main__":
    with open(PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(build(), f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
