"""Traceable calculation results and verification statuses.

Every PTAH calculation returns a `CalcResult` carrying, besides its outputs:
the formula used, its references (the published origin of the method, never a
clause number that was not supplied), the inputs with their declared sources,
the assumptions, the validity limits, warnings and an uncertainty note.
"""
from __future__ import annotations

import dataclasses
import math

from ptah.units import Quantity, dims_str

PASS, FAIL, UNKNOWN, NOT_APPLICABLE = "PASS", "FAIL", "UNKNOWN", "NOT APPLICABLE"
STATUSES = (PASS, FAIL, UNKNOWN, NOT_APPLICABLE)
DISCLAIMER = ("Automated deterministic check: it does not replace review and sign-off by a qualified, licensed "
              "professional engineer.")


def fmt(q, unit: str):
    """Output record of a quantity in a display unit (plus its SI value)."""
    if isinstance(q, Quantity):
        return {"value": _round(q.to(unit)), "unit": unit, "si": _round(q.si), "si_unit": dims_str(q.dims)}
    return {"value": _round(float(q)), "unit": unit}


def _round(x: float) -> float:
    return float(f"{x:.12g}") if math.isfinite(x) else x


@dataclasses.dataclass
class CalcResult:
    calc: str
    outputs: dict
    formula: str
    references: list
    inputs: dict = dataclasses.field(default_factory=dict)
    assumptions: list = dataclasses.field(default_factory=list)
    validity: list = dataclasses.field(default_factory=list)
    warnings: list = dataclasses.field(default_factory=list)
    uncertainty: str = "Deterministic for the given inputs; input uncertainty propagates unchanged."
    # "phys:..." (GATE 3), "geom:..." (GATE 5), "limit:..." (GATE 4) -> {"status", "detail"}
    checks: dict = dataclasses.field(default_factory=dict)
    # independent methods for the same quantity: {"quantity", "primary", "alternative", "method", "rel_diff", "tol"}
    cross_checks: list = dataclasses.field(default_factory=list)
    normative: bool = False  # True when the result's acceptance depends on code or project limits

    def check(self, name: str, ok, detail: str = "") -> None:
        """Records a check: ok True -> PASS, False -> FAIL, None -> UNKNOWN."""
        self.checks[name] = {"status": PASS if ok is True else FAIL if ok is False else UNKNOWN, "detail": detail}

    def cross(self, quantity: str, primary: float, alternative: float, method: str, tol: float,
              floor: float = 1e-300) -> None:
        """floor: magnitude below which differences are treated as numerical noise."""
        scale = max(abs(primary), abs(alternative), floor)
        rel = abs(primary - alternative) / scale
        self.cross_checks.append({"quantity": quantity, "primary": _round(primary), "alternative": _round(alternative),
                                  "method": method, "rel_diff": float(f"{rel:.3g}"), "tol": tol,
                                  "status": PASS if rel <= tol else FAIL})

    def to_dict(self) -> dict:
        out = dataclasses.asdict(self)
        out["disclaimer"] = DISCLAIMER
        return out

    def value(self, name: str) -> float:
        """SI value of an output (tests and cross-checks)."""
        rec = self.outputs[name]
        return rec.get("si", rec["value"]) if isinstance(rec, dict) else rec


def record_inputs(raw: dict, names) -> dict:
    """Echoes the inputs with their declared source (`source` key) or 'not stated'."""
    out = {}
    for n in names:
        if n not in raw:
            continue
        v = raw[n]
        src = v.get("source") if isinstance(v, dict) else None
        if isinstance(v, dict):
            v = {k: x for k, x in v.items() if k != "source"}
        out[n] = {"value": v, "source": src or "not stated"}
    return out
