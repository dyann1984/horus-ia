"""Single-line diagram of the house: from the service to each branch circuit. The loads are those of the electrical design and the currents come from PTAH."""
from __future__ import annotations

import math

NOTE = "Circuitos propuestos con las cargas del proyecto. El reparto entre fases, la puesta a tierra, las canalizaciones y las protecciones diferenciales los define un proyecto eléctrico con responsable."
VA = 15 * 127  # what a 15 A circuit gives at 127 V


def build(run, spec: dict, e: dict) -> dict:
    """run.calc keeps each calculation. (breaker A, copper gauge, ampacity A) of the small circuits: 15 A with 14 and 20 A with 12."""
    from amonra.project.run import val  # pylint: disable=import-outside-toplevel  # run imports this module
    general = 33 * spec["area"]
    many = math.ceil(general / VA - 1e-9)
    loads = [*[("Alumbrado y contactos", general / many, 15, 14, 15)] * many, *[("Contactos de cocina", 1500, 20, 12, 20)] * 2, ("Contacto de lavado", 1500, 20, 12, 20), ("Bomba de agua, 750 W", 750 / 0.85, 20, 12, 20)]
    amps, circuits = {}, []
    for n, (name, va, breaker, gauge, table) in enumerate(loads, 1):
        if name not in amps:
            amps[name] = val(run.calc("ac_power", f"Corriente de circuito: {name}", {"phases": 1, "V": "127 V", "S": f"{va / 1000:.5f} kVA", "pf": 0.9})["I"])
            run.calc("cable_capacity", f"Conductor y protección: {name}", {"Ib": f"{amps[name]:.4f} A", "I_table": f"{table} A", "In": f"{breaker} A"})
        circuits.append({"n": n, "name": name, "va": round(va, 1), "amps": round(amps[name], 2), "breaker": breaker, "awg": gauge, "ampacity": table})
    total, pump = sum(x[1] for x in loads), 750 / 0.85
    checks = [{"title": "Los circuitos suman la carga instalada", "state": "ok" if abs(total - pump - e["installed_va"]) <= 1 else "falla", "detail": f"{total - pump:,.0f} VA más la bomba"},
              {"title": "Cada circuito cabe en su interruptor", "state": "ok" if all(c["amps"] <= c["breaker"] + 1e-9 for c in circuits) else "falla", "detail": f"{len(circuits)} circuitos"},
              {"title": "Cada interruptor protege a su conductor", "state": "ok" if all(c["breaker"] <= c["ampacity"] for c in circuits) and e["breaker"] <= e["ampacity"] else "falla", "detail": f"{len(circuits) + 1} protecciones"}]
    return {"circuits": circuits, "main": {k: e[k] for k in ("breaker", "awg", "ampacity", "length_m", "drop_pct", "amps", "volts", "demand_va", "installed_va")}, "checks": checks, "note": NOTE}
