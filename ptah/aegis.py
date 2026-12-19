"""AEGIS: six-gate scientific verification of PTAH results and deliverables.

Each gate is PASS, FAIL, UNKNOWN or NOT APPLICABLE. A gate is never PASS
without a check that actually ran; missing evidence gives UNKNOWN, not PASS.
Limits are evaluated only when the user supplies them, and a limit without a
stated source can give at most UNKNOWN (compliance with an uncited provision
cannot be established).
"""
from __future__ import annotations

import csv
import io
import json
import re

import math

from ptah import formulas, physics
from ptah.result import DISCLAIMER, FAIL, NOT_APPLICABLE, PASS, UNKNOWN, CalcResult, stated_source
from ptah.units import UnitError, as_q

GATES = ("GATE 1 documentary evidence", "GATE 2 formulas and units", "GATE 3 physical consistency",
         "GATE 4 normative constraints", "GATE 5 geometric consistency", "GATE 6 deliverable integrity")
OPS = {"<=": lambda a, b: a <= b, "<": lambda a, b: a < b, ">=": lambda a, b: a >= b, ">": lambda a, b: a > b}
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|XXX+|placeholder)\b", re.I)


def combine(statuses) -> str:
    s = list(statuses)
    if FAIL in s:
        return FAIL
    if UNKNOWN in s:
        return UNKNOWN
    if PASS in s:
        return PASS
    return NOT_APPLICABLE


def _gate(status, findings):
    return {"status": status, "findings": findings}


def _output_si(result: CalcResult, name: str):
    """(SI value, SI unit string) of an output, following dotted paths into nested outputs."""
    node = result.outputs
    for part in name.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    if isinstance(node, dict) and "value" in node:
        if "si" in node:
            return node["si"], node["si_unit"]
        return float(node["value"]), node.get("unit", "1")
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return float(node), "1"
    if isinstance(node, str):
        try:
            return float(node), "1"
        except ValueError:
            return None
    return None


def _si_unit_expr(si_unit: str) -> str:
    return {"1": "1"}.get(si_unit, si_unit.replace("cd", "1"))


def _claim_value(claim, si_unit: str, name: str) -> float:
    expected = _si_unit_expr(si_unit)
    return as_q(claim, expected, name).si if expected != "1" else as_q(claim, "1", name).si


def gate1(result: CalcResult):
    if not result.inputs:
        return _gate(NOT_APPLICABLE, ["no inputs recorded"])
    undocumented = sorted(k for k, v in result.inputs.items() if v.get("source") == "not stated")
    if undocumented:
        return _gate(UNKNOWN, [f"inputs without a stated source: {', '.join(undocumented)}"])
    return _gate(PASS, [f"all {len(result.inputs)} inputs cite a source (sources not independently verified)"])


def gate2(result: CalcResult, claims, tol: float):
    findings = ["inputs passed dimensional analysis and range checks; formula: " + result.formula[:160]]
    statuses = [PASS]
    for status, text in formulas.audit(result):  # V4: independent closed-form recomputation
        statuses.append(status)
        findings.append(text)
    bad = _non_finite(result.outputs)
    if bad:
        statuses.append(FAIL)
        findings.append(f"non-finite outputs: {', '.join(bad[:5])}")
    for name, claim in (claims or {}).items():
        got = _output_si(result, str(name))
        if got is None:
            statuses.append(UNKNOWN)
            findings.append(f"claim '{name}': no such numeric output to compare")
            continue
        value, si_unit = got
        try:
            c = _claim_value(claim, si_unit, str(name))
        except (UnitError, ValueError) as exc:
            statuses.append(FAIL)
            findings.append(f"claim '{name}': {exc}")
            continue
        if not (math.isfinite(c) and math.isfinite(value)):
            statuses.append(FAIL)
            findings.append(f"claim '{name}': non-finite value")
            continue
        scale = max(abs(value), abs(c), 1e-12)
        rel = abs(c - value) / scale
        ok = rel <= tol
        statuses.append(PASS if ok else FAIL)
        findings.append(f"claim '{name}': {'matches' if ok else 'DOES NOT match'} the recomputed value "
                        f"({c:.6g} vs {value:.6g} {si_unit}, relative difference {rel:.2g}, tolerance {tol:g})")
    return _gate(combine(statuses), findings)


def _non_finite(node, path: str = "") -> list:
    """Dotted paths of NaN/Inf numbers anywhere in the outputs (MAAT)."""
    if isinstance(node, float) and not math.isfinite(node):
        return [path or "<root>"]
    if isinstance(node, dict):
        return [p for k, v in node.items() for p in _non_finite(v, f"{path}.{k}" if path else str(k))]
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in _non_finite(v, f"{path}.{i}" if path else str(i))]
    return []


def _non_finite_number(cell: str) -> bool:
    try:
        return not math.isfinite(float(cell))
    except ValueError:
        return False


def _checks(result: CalcResult, prefix: str):
    out = []
    for name, chk in result.checks.items():
        if name.startswith(prefix):
            out.append((chk["status"], f"{name[len(prefix):]}: {chk['status']}" + (f" ({chk['detail']})" if chk["detail"] else "")))
    return out


def gate3(result: CalcResult):
    items = _checks(result, "phys:") + physics.scan(result) + physics.dimensions(result)  # V4 bounds, V5 dimensions
    for x in result.cross_checks:
        items.append((x["status"], f"cross-check {x['quantity']} vs {x['method']}: {x['status']} "
                                   f"(relative difference {x['rel_diff']:g}, tolerance {x['tol']:g})"))
    if not items:
        return _gate(NOT_APPLICABLE, ["no physical-consistency checks defined for this calculation"])
    return _gate(combine(s for s, _ in items), [t for _, t in items])


def gate4(result: CalcResult, limits, evidence=None):
    items = _checks(result, "limit:")
    for k, lim in enumerate(limits or []):
        if not isinstance(lim, dict):
            items.append((UNKNOWN, f"limit {k}: not an object"))
            continue
        name, op = str(lim.get("quantity", "")), str(lim.get("op", "<="))
        got = _output_si(result, name)
        if got is None or op not in OPS or "value" not in lim:
            items.append((UNKNOWN, f"limit {k}: needs an existing numeric 'quantity', 'op' in {list(OPS)} and 'value'"))
            continue
        value, si_unit = got
        try:
            bound = _claim_value(lim["value"], si_unit, f"limit {name}")
        except (UnitError, ValueError) as exc:
            items.append((FAIL, f"limit on {name}: {exc}"))
            continue
        ok = OPS[op](value, bound)
        src = lim.get("source") if stated_source(lim.get("source")) else None
        status = (PASS if src else UNKNOWN) if ok else FAIL
        where = ""
        if src and evidence is not None:  # V4: the cited source must be found in the task's documents (THOTH)
            loc = evidence.locate(src)
            if loc.get("found"):
                w = loc["where"]
                where = f" [located by THOTH in {w['path']} lines {w['lines']}, sha256 {w['sha256_12']}]"
            else:
                where = f" [THOTH: not found in the task documents - {loc.get('reason', 'no match')}]"
                if ok:
                    status = UNKNOWN
        items.append((status, f"{name} {op} {bound:.6g} {si_unit}: {'met' if ok else 'NOT met'} "
                              f"(value {value:.6g}); source: {src or 'not stated - compliance cannot be established'}"
                              f"{where}"))
    if not items:
        if result.normative:
            return _gate(UNKNOWN, ["acceptance depends on code or project limits; none were supplied and PTAH "
                                   "assumes none"])
        return _gate(NOT_APPLICABLE, ["no normative limit applies to this calculation as posed"])
    return _gate(combine(s for s, _ in items), [t for _, t in items])


def gate5(result: CalcResult, rules):
    items = _checks(result, "geom:")
    for k, rule in enumerate(rules or []):
        try:
            items.append(_rule(rule))
        except (UnitError, ValueError, TypeError, KeyError) as exc:
            items.append((UNKNOWN, f"rule {k}: {exc}"))
    if not items:
        return _gate(NOT_APPLICABLE, ["no geometric checks for this calculation"])
    return _gate(combine(s for s, _ in items), [t for _, t in items])


def _q(x, name):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        raise ValueError(f"{name}: dimensions need a unit")
    if isinstance(x, str):
        unit = x.split(None, 1)[1] if len(x.split(None, 1)) == 2 else "1"
    elif isinstance(x, dict):
        unit = str(x.get("unit", "1"))
    else:
        raise ValueError(f"{name}: not a quantity")
    return as_q(x, unit, name)


def _rule(rule):
    """Geometric rules: min, max, range, sum_equals, ratio_max, ratio_min."""
    kind = rule.get("type")
    label = rule.get("label", kind)
    if kind in ("min", "max", "range"):
        v = _q(rule["value"], "value")
        lo = _q(rule["min"], "min") if kind in ("min", "range") else None
        hi = _q(rule["max"], "max") if kind in ("max", "range") else None
        ok = (lo is None or v >= lo) and (hi is None or v <= hi)
        return (PASS if ok else FAIL), f"{label}: {'holds' if ok else 'violated'}"
    if kind == "sum_equals":
        parts = [_q(p, "parts") for p in rule["parts"]]
        total = _q(rule["total"], "total")
        s = parts[0]
        for p in parts[1:]:
            s = s + p
        tol = float(rule.get("rel_tol", 1e-6))
        ok = abs((s - total).si) <= tol * max(abs(total.si), 1e-12)
        return (PASS if ok else FAIL), f"{label}: parts sum to {s.si:.6g} vs total {total.si:.6g} (SI)"
    if kind in ("ratio_max", "ratio_min"):
        a, b = _q(rule["numerator"], "numerator"), _q(rule["denominator"], "denominator")
        ratio = float(a / b)
        lim = float(rule["limit"])
        ok = ratio <= lim if kind == "ratio_max" else ratio >= lim
        return (PASS if ok else FAIL), f"{label}: ratio {ratio:.6g} vs limit {lim:g}"
    raise ValueError("type must be min, max, range, sum_equals, ratio_max or ratio_min")


def review(result: CalcResult, claims=None, limits=None, rules=None, claim_tol: float = 1e-3, evidence=None) -> dict:
    """evidence: a THOTH index of the task's documents (V4); limit sources are then located in it."""
    gates = {
        GATES[0]: gate1(result),
        GATES[1]: gate2(result, claims, claim_tol),
        GATES[2]: gate3(result),
        GATES[3]: gate4(result, limits, evidence),
        GATES[4]: gate5(result, rules),
        GATES[5]: _gate(NOT_APPLICABLE, ["deliverable files are checked by OSIRIS after the work stage"]),
    }
    return {"overall": combine(g["status"] for g in gates.values()), "gates": gates, "disclaimer": DISCLAIMER}


def reference_audit(text: str, evidence) -> list:
    """[(status, finding)] for the standards a deliverable cites, located in the task's documents (THOTH)."""
    from thoth import citations
    cited = citations(text)
    if not cited or evidence is None:
        return []
    found, missing = [], []
    for ref in cited:
        (found if evidence.locate(ref).get("found") else missing).append(ref)
    out = [(PASS, f"normative references located in the task documents: {', '.join(found)}")] if found else []
    if missing:
        out.append((UNKNOWN, f"normative references not found in the task documents (cannot be verified here): "
                             f"{', '.join(missing[:10])}"))
    return out


def deliverable_integrity(path: str, size, text, evidence=None) -> dict:
    """GATE 6 for one file: exists, non-empty, parses by extension, no non-finite numbers or placeholders;
    with a THOTH index (V4), the standards it cites are looked up in the task's documents."""
    findings, statuses = [], []
    if size is None:
        return {"path": path, "status": FAIL, "findings": ["file is missing"]}
    if size == 0:
        return {"path": path, "status": FAIL, "findings": ["file is empty"]}
    statuses.append(PASS)
    if text is None:
        return {"path": path, "status": PASS, "findings": [f"exists, {size} bytes (content not inspected)"]}
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if ext == "json":
        bad = []
        try:
            json.loads(text, parse_constant=lambda c: bad.append(c))
            if bad:
                statuses.append(FAIL)
                findings.append(f"non-finite numbers in JSON: {', '.join(sorted(set(bad)))}")
            else:
                findings.append("valid JSON")
        except ValueError as exc:
            statuses.append(FAIL)
            findings.append(f"invalid JSON: {exc}")
    elif ext in ("csv", "tsv"):
        rows = list(csv.reader(io.StringIO(text), delimiter="\t" if ext == "tsv" else ","))
        rows = [r for r in rows if r]
        widths = {len(r) for r in rows}
        if len(widths) > 1:
            statuses.append(FAIL)
            findings.append(f"rows have different column counts: {sorted(widths)}")
        else:
            findings.append(f"{len(rows)} rows x {widths.pop() if widths else 0} columns")
        cells = [c.strip().lower() for r in rows for c in r]
        if any(c in ("nan", "inf", "-inf", "infinity", "+inf", "-infinity") or _non_finite_number(c) for c in cells):
            statuses.append(FAIL)
            findings.append("non-finite numbers in table")
    if not text.strip():
        statuses.append(FAIL)
        findings.append("only whitespace")
    m = PLACEHOLDER.search(text)
    if m:
        statuses.append(UNKNOWN)
        findings.append(f"placeholder text found: '{m.group(0)}'")
    for status, finding in reference_audit(text, evidence):
        statuses.append(status)
        findings.append(finding)
    return {"path": path, "status": combine(statuses), "findings": findings or ["exists and is not empty"]}

