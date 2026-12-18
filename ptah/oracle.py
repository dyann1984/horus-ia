"""ORACLE: adaptive use of the PTAH engine within one task.

- Deterministic first: the catalogue offered to the model lists the
  calculators of the active roles only, so no inactive specialist is loaded.
- No repeated work: results are cached per task by canonical inputs.
- Inconsistency detection: every result carries its cross-checks between
  independent methods; AEGIS turns disagreements into GATE 3 failures.
- Adaptive budget: mesh sizes and iteration caps follow the time left.
- Accounting: calls, cache hits, errors and engine time per calculator.

An `Engine` lives inside one task and is dropped with it (no persistence).
"""
from __future__ import annotations

import json
import time

from ptah import CALCS, for_roles
from ptah.aegis import review
from ptah.base import PtahError

MAX_CACHE = 256


def budget_for(time_left, tier: str = "STANDARD") -> str:
    if time_left is not None and time_left < 300:
        return "low"
    return "high" if tier == "COMPLEX" else "normal"


class Engine:
    def __init__(self, roles=None, tier: str = "STANDARD", time_left=lambda: None):
        self.allowed = for_roles(roles) if roles is not None else list(CALCS)
        self.tier = tier
        self.time_left = time_left
        self.cache: dict = {}
        self.stats = {"calls": 0, "cache_hits": 0, "errors": 0, "engine_ms": 0.0, "by_calc": {}}
        self.findings: list = []  # (calc, overall status) for the evidence digest

    def catalog(self) -> str:
        return "\n".join(f"- {n}: {CALCS[n].summary}. Inputs: {CALCS[n].inputs}" for n in self.allowed)

    def run(self, calc: str, inputs, claims=None, limits=None, rules=None, claim_tol=None) -> dict:
        if calc not in CALCS:
            raise PtahError(f"unknown calculation '{calc}'; available: {', '.join(self.allowed)}")
        if calc not in self.allowed:
            raise PtahError(f"'{calc}' belongs to an inactive role ({CALCS[calc].role}); available: "
                            f"{', '.join(self.allowed)}")
        if not isinstance(inputs, dict):
            raise PtahError("inputs must be a JSON object")
        for name, val in (("claims", claims), ("limits", limits), ("rules", rules)):
            if val is not None and not isinstance(val, (dict if name == "claims" else list)):
                raise PtahError(f"{name} must be {'an object' if name == 'claims' else 'a list'}")
        tol = 1e-3 if claim_tol is None else float(claim_tol)
        if not 0 < tol <= 0.5:
            raise PtahError("claim_tol must be in (0, 0.5]")
        spec = CALCS[calc]
        budget = budget_for(self.time_left(), self.tier) if spec.budgeted else None
        key = json.dumps([calc, inputs, budget], sort_keys=True, ensure_ascii=False, default=str)
        self.stats["calls"] += 1
        per = self.stats["by_calc"].setdefault(calc, {"calls": 0, "ms": 0.0})
        per["calls"] += 1
        t0 = time.perf_counter()
        hit = key in self.cache
        try:
            if hit:
                result = self.cache[key]
                self.stats["cache_hits"] += 1
            else:
                result = spec.fn(inputs, budget) if spec.budgeted else spec.fn(inputs)
                if len(self.cache) < MAX_CACHE:
                    self.cache[key] = result
            verdict = review(result, claims, limits, rules, tol)
        except ValueError:
            self.stats["errors"] += 1
            raise
        finally:
            ms = (time.perf_counter() - t0) * 1000
            self.stats["engine_ms"] += ms
            per["ms"] += ms
        self.findings.append((calc, verdict["overall"]))
        return {"calc": calc, "result": result.to_dict(), "aegis": verdict,
                "oracle": {"cache_hit": hit, "budget": budget, "engine_ms": round(ms, 3)}}

    def digest(self) -> str:
        if not self.findings:
            return ""
        counts = {}
        for calc, status in self.findings:
            counts.setdefault(calc, []).append(status)
        parts = [f"{c} x{len(s)} (last AEGIS: {s[-1]})" for c, s in counts.items()]
        return (f"PTAH engine: {self.stats['calls']} calls, {self.stats['cache_hits']} cached, "
                f"{self.stats['errors']} input errors; " + "; ".join(parts))
