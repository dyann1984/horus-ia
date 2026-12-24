"""Freezes what HORUS V8 answers. Run it with the source of the v8-stable tag, never with the current one:

    git worktree add /tmp/v8 v8-stable && PYTHONPATH=/tmp/v8 python tests/reference/make.py > tests/reference/v8.json
"""
import hashlib
import json
import sys

SPECS = {
    "defaults": {"area": 120},
    "mission": {"area": 120, "place": "México", "bedrooms": 3, "bathrooms": 2},
    "two_storeys": {"area": 140, "levels": 2, "bedrooms": 3, "bathrooms": 3, "lot_width": 9, "lot_depth": 18, "budget": 1_400_000},
    "solid_slab": {"area": 60, "bedrooms": 2, "bathrooms": 1, "roof": "maciza", "soil_kpa": 80},
    "narrow_lot": {"area": 90, "bedrooms": 2, "bathrooms": 1, "lot_width": 6, "lot_depth": 20},
    "brick_medium": {"area": 200, "levels": 2, "bedrooms": 4, "bathrooms": 3, "wall": "tabique", "finish": "medio", "crews": 3, "start": "2027-02-01"},
    "insulated_solid": {"area": 180, "levels": 2, "bedrooms": 4, "bathrooms": 2, "wall": "block_aislado", "roof": "maciza", "height": 2.8},
    "weak_soil": {"area": 160, "levels": 2, "bedrooms": 3, "bathrooms": 2, "soil_kpa": 45, "crews": 2},
    "own_prices": {"area": 100, "bedrooms": 2, "bathrooms": 1, "prices": {"cemento": 300, "jornal_oficial": 200, "varilla": 31.5}, "budget": 700_000, "indirect_pct": 12, "profit_pct": 15, "wage_factor": 1.7},
    "smallest": {"area": 50, "bedrooms": 1, "bathrooms": 1},
    "largest": {"area": 400, "levels": 2, "bedrooms": 5, "bathrooms": 4},
}
REFUSED = {"no_room": {"area": 40, "bedrooms": 1, "bathrooms": 1}, "too_many_rooms": {"area": 45, "bedrooms": 5, "bathrooms": 4}}
SECTIONS = ("spec", "requirements", "plan", "design", "schedule", "budget", "supplies", "checks", "alerts", "handoffs", "calcs", "assumptions", "disclaimer", "prices", "summary")
# the plan task counts the tasks of the version, so its sentence is not a figure of the project
ORIGINAL = ("requisitos", "plan", "plano", "losa", "cimentacion", "electrica", "hidraulica", "envolvente", "cantidades", "programa", "presupuesto", "validacion")

def plain(v):
    """Figures to seven digits, and residues of a zero (a moment of 1e-8 kN·m, 1e-5 N·m in SI) as zero. A quantity is
    compared both in its unit and in SI, so a real small one is still seen in the unit it is written in."""
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items() if k != "formula" and not k.startswith("x_")}  # nor its wording, nor where on the beam the extreme was found
    return [plain(x) for x in v] if isinstance(v, list) else (0.0 if abs(v) < 2e-5 else float(f"{v:.7g}")) if isinstance(v, float) else v


digest = lambda v: hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def freeze(execute, spec: dict) -> dict:
    r = json.loads(json.dumps(execute(spec, {"area": "texto"})))
    keep = lambda rows, *keys: [x for x in rows if all(x[k] in ORIGINAL for k in keys)]
    r["handoffs"], r["calcs"], r["alerts"] = keep(r["handoffs"], "from", "to"), keep(r["calcs"], "task"), keep(r["alerts"], "task")
    r["tasks"] = [{k: t[k] for k in ("id", "agent", "title", "after", "tools", "state", "calcs")} | {"result": "" if t["id"] == "plan" else t["result"]} for t in keep(r["tasks"], "id")]
    return {"figures": {**r["summary"], "chapters": {c["name"]: c["amount"] for c in r["budget"]["chapters"]}}, "sha256": {k: digest(plain(r[k]) if k == "calcs" else r[k]) for k in (*SECTIONS, "tasks")}}


def refusal(execute, spec: dict) -> str:
    try:
        execute(spec)
    except ValueError as exc:
        return str(exc)
    return ""


if __name__ == "__main__":
    from amonra.project.run import execute
    from amonra.project.scenarios import search
    out = {name: freeze(execute, spec) for name, spec in SPECS.items()}
    json.dump({"projects": out, "refused": {k: refusal(execute, v) for k, v in REFUSED.items()}, "search": {k: digest(search(SPECS[k])) for k in ("defaults", "two_storeys")}}, sys.stdout, ensure_ascii=False, indent=1)
    print()
