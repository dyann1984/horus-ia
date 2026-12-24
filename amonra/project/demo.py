"""The demonstration project: a real run whose result the welcome page shows. A test compares both.

    python -m amonra.project.demo     # writes web/lib/demo.json again
"""
from __future__ import annotations

import json
import os

from amonra import diagrams, engine
from amonra.project.brief import analyse
from amonra.project.run import execute

TEXT = "Necesito construir una vivienda de 140 m² en dos niveles, con 3 recámaras y 3 baños, en un terreno de 9 x 18 m en Tecámac, Estado de México. Presupuesto de 1.4 millones."
PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "web", "lib", "demo.json")


# a floor beam of the kind the page explains: 5 m, 14 kN/m and a point load, W 10x22 steel
BEAM = {"L": "5 m", "EI": "9820 kN*m^2", "supports": [{"x": "0 m", "type": "pin"}, {"x": "5 m", "type": "roller"}], "loads": [{"type": "udl", "w": "14 kN/m"}, {"type": "point", "x": "3.2 m", "P": "18 kN"}]}


def drawn() -> dict:
    d = diagrams.build("beam", BEAM, engine.calculate("beam", BEAM)["result"]["outputs"])
    jump = [k for k in range(1, len(d["x"])) if d["x"][k] - d["x"][k - 1] < 1e-4 * d["L"]]
    keep = [k for k in range(len(d["x"])) if k % 4 == 0 or k in jump or k + 1 in jump or k == len(d["x"]) - 1 or max(map(abs, d["M"])) == abs(d["M"][k])]
    return {**d, **{k: [round(d[k][i], 4) for i in keep] for k in ("x", "V", "M", "D")}}


def build() -> dict:
    a = analyse(TEXT)
    spec, origins = {**a["spec"], "name": "Casa Tecámac (demostración)"}, {k: "texto" for k in a["said"]}
    r = execute(spec, origins)
    return {"text": TEXT, "spec": spec, "origins": origins, "summary": r["summary"], "plan": r["plan"], "footing": r["design"]["foundation"], "slab_cm": r["design"]["slab"]["thickness_cm"], "roof": spec["roof"],
            "tasks": [{k: t[k] for k in ("id", "agent", "title", "result")} for t in r["tasks"]],
            "chapters": r["budget"]["chapters"], "weeks": [{k: w[k] for k in ("n", "amount", "cumulative", "share")} for w in r["cashflow"]["weeks"]], "lines": r["takeoff"]["lines"], "items": len(r["takeoff"]["items"]),
            "risks": [{k: i[k] for k in ("title", "level", "cost", "days", "chance", "impact")} for i in r["risk"]["items"]], "reserve": r["risk"]["reserve"], "beam": drawn()}


if __name__ == "__main__":
    with open(PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(build(), f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
