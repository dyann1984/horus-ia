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

import collections
import copy
import hashlib
import json
import re
import time

from ptah import CALCS, for_roles
from ptah.aegis import review
from ptah.base import PtahError
from ptah.result import record_inputs
from ptah.units import Quantity, UnitError

MAX_CACHE = 256
MAX_CLAIM_TOL = 0.05
_QTY = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([^\d\s].*?)\s*$")


def _canon(node, depth: int = 0):
    """Canonical form for the cache key (MAAT): quantities by SI value and dimensions, so "6 m" and
    "6000 mm" share one entry. Anything that does not parse as a quantity with a unit stays as given."""
    if depth > 30:
        return node
    if isinstance(node, str):
        m = _QTY.match(node)
        if m:
            try:
                q = Quantity(float(m.group(1)), m.group(2))
                return ["q", float(f"{q.si:.12g}"), list(q.dims)]
            except (UnitError, ValueError, OverflowError):
                return node
        return node
    if isinstance(node, dict):
        if set(node) <= {"value", "unit", "source"} and {"value", "unit"} <= set(node) \
                and isinstance(node["value"], (int, float)) and not isinstance(node["value"], bool):
            try:
                q = Quantity(node["value"], str(node["unit"]))
                return ["q", float(f"{q.si:.12g}"), list(q.dims), node.get("source")]
            except (UnitError, ValueError, OverflowError):
                pass
        return {str(k): _canon(v, depth + 1) for k, v in node.items()}
    if isinstance(node, list):
        return [_canon(v, depth + 1) for v in node]
    return node


def budget_for(time_left, tier: str = "STANDARD") -> str:
    if time_left is not None and time_left < 300:
        return "low"
    return "high" if tier == "COMPLEX" else "normal"


def _slim(node):
    """Output records without SI duplicates when the display unit is already the value's meaning."""
    if isinstance(node, dict):
        if "value" in node and "unit" in node:
            return f"{node['value']:.{DIGITS}g} {node['unit']}" if isinstance(node["value"], (int, float)) \
                and not isinstance(node["value"], bool) else {"value": node["value"], "unit": node["unit"]}
        return {k: _slim(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_slim(v) for v in node]
    return node


DIGITS = 9  # V4: significant digits shown to the model (FEM noise at 1e-10 hidden; claims still use full values)
TRACE_KEYS = ("formula", "references", "assumptions", "validity", "uncertainty")


def compact(out: dict, seen: dict | None = None) -> dict:
    """Token-lean view of an Engine.run result for the model (MAAT/RA, mission 006).

    Keeps every output, the formula, references, assumptions, validity, warnings and uncertainty;
    lists only the checks and cross-checks that did not pass (with a count of those that did); keeps
    each AEGIS gate status and only the findings of gates that are not PASS or NOT APPLICABLE. Drops the
    echo of the caller's own inputs (sources still drive GATE 1) and SI duplicates of displayed values.
    Nothing is recomputed: the verdict is the same object, only presented more briefly.
    """
    r = out["result"]
    checks = {k: v for k, v in r["checks"].items() if v["status"] != "PASS"}
    xs = [{"quantity": x["quantity"], "method": x["method"], "status": x["status"], "rel_diff": x["rel_diff"],
           "tol": x["tol"]} for x in r["cross_checks"] if x["status"] != "PASS"]
    n_pass = sum(v["status"] == "PASS" for v in r["checks"].values()) + \
        sum(x["status"] == "PASS" for x in r["cross_checks"])
    gates = {}
    for g, v in out["aegis"]["gates"].items():
        short = g.split(" ", 2)
        key = f"G{short[1]} {short[2]}" if len(short) == 3 else g
        gates[key] = v["status"] if v["status"] in ("PASS", "NOT APPLICABLE") else {"status": v["status"],
                                                                                    "findings": v["findings"]}
    res = {"outputs": _slim(r["outputs"]), "formula": r["formula"], "references": r["references"],
           "assumptions": r["assumptions"], "validity": r["validity"], "uncertainty": r["uncertainty"]}
    repeat = False
    if seen is not None:  # V4: the traceability block is sent once per calculation and task, then referred to
        digest = hashlib.sha256(json.dumps([r.get(k) for k in TRACE_KEYS], default=str, sort_keys=True)
                                .encode()).hexdigest()[:12]
        repeat = seen.get(out["calc"]) == digest
        seen[out["calc"]] = digest
        if repeat:
            for k in TRACE_KEYS:
                res.pop(k)
            res["traceability"] = f"formula, references, assumptions, validity and uncertainty as in the first " \
                                  f"{out['calc']} result of this task"
    if r["warnings"]:
        res["warnings"] = r["warnings"]
    res["checks_passed"] = n_pass
    if checks:
        res["checks_not_passed"] = checks
    if xs:
        res["cross_checks_not_passed"] = xs
    if seen is None:
        return {"calc": out["calc"], "aegis": out["aegis"]["overall"], "gates": gates, "result": res,
                "oracle": out["oracle"], "disclaimer": out["aegis"]["disclaimer"]}
    oracle = {k: v for k, v in out["oracle"].items() if k != "engine_ms" and v not in (None, False)}
    body = {"calc": out["calc"], "aegis": out["aegis"]["overall"], "gates": gates, "result": res}
    if oracle:
        body["oracle"] = oracle
    if not seen.get("_disclaimer"):
        seen["_disclaimer"] = True
        body["disclaimer"] = out["aegis"]["disclaimer"]
    return body


def _raw(inputs) -> str:
    return json.dumps(inputs, sort_keys=True, ensure_ascii=False, default=str)


class Engine:
    def __init__(self, roles=None, tier: str = "STANDARD", time_left=lambda: None):
        self.allowed = for_roles(roles) if roles is not None else list(CALCS)
        self.tier = tier
        self.time_left = time_left
        self.cache: collections.OrderedDict = collections.OrderedDict()  # LRU, per task
        self.stats = {"calls": 0, "cache_hits": 0, "errors": 0, "engine_ms": 0.0, "by_calc": {}}
        self.findings: list = []  # (calc, overall status) for the evidence digest
        self.shown: dict = {}  # V4: traceability blocks already sent to the model in this task
        self.evidence = None  # V4: THOTH index of the task's documents, when built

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
        try:
            tol = 1e-3 if claim_tol is None else float(claim_tol)
        except (TypeError, ValueError):
            raise PtahError("claim_tol must be a number") from None
        if not 0 < tol <= MAX_CLAIM_TOL:  # MAAT: a loose tolerance would let wrong claims pass
            raise PtahError(f"claim_tol must be in (0, {MAX_CLAIM_TOL}]")
        spec = CALCS[calc]
        budget = budget_for(self.time_left(), self.tier) if spec.budgeted else None
        key = json.dumps([calc, _canon(inputs), budget], sort_keys=True, ensure_ascii=False, default=str)
        self.stats["calls"] += 1
        per = self.stats["by_calc"].setdefault(calc, {"calls": 0, "ms": 0.0})
        per["calls"] += 1
        t0 = time.perf_counter()
        hit = key in self.cache
        try:
            if hit:
                cached, raw = self.cache[key]
                self.cache.move_to_end(key)
                self.stats["cache_hits"] += 1
                result = cached
                if raw != _raw(inputs):  # same quantities written differently: echo this call's inputs
                    result = copy.copy(cached)
                    result.inputs = record_inputs(inputs, list(cached.inputs))
            else:
                result = spec.fn(inputs, budget) if spec.budgeted else spec.fn(inputs)
                self.cache[key] = (result, _raw(inputs))
                if len(self.cache) > MAX_CACHE:
                    self.cache.popitem(last=False)
                    self.stats["evictions"] = self.stats.get("evictions", 0) + 1
            verdict = review(result, claims, limits, rules, tol, self.evidence)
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
