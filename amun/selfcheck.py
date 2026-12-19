"""AMUN self-correction: detect -> diagnose -> correct -> validate again, with a hard bound, abstaining when the
evidence is not enough.

1. validate(): the reply must hold one JSON object with every requested key, each a finite number in the
   requested unit. Deterministic repairs that need no model call are applied and listed: a wrapper object
   ({"answer": {...}}), key spelling ("Velocity", "velocity (m/s)"), and a value written with a unit of the
   same dimensions ("1530 mm/s" for m/s), converted exactly. A unit of other dimensions is a problem, not a
   repair.
2. diagnose(): each value is compared with the PTAH results of this conversation (tool outputs, parsed from
   their text). Same-named output in the same dimensions that disagrees -> problem. Agreeing with a PTAH output
   -> supported (with that result's AEGIS verdict). No PTAH output to compare -> unsupported.
3. Controller: at most `max_rounds` correction messages; then a final status:
   CERTIFIED   every value valid and supported by PTAH results whose calculation AEGIS did not FAIL (a GATE 4
               normative FAIL is a finding about the design, kept in the diagnosis, and does not block it)
   UNVERIFIED  every value valid, some without PTAH evidence (reported, never certified)
   ABSTAIN     still invalid or contradicting the evidence after the last round: no answer is given
"""
from __future__ import annotations

import json
import math
import re

from ptah.units import Quantity, UnitError

NUM = re.compile(r"^\s*([-+]?(?:\d[\d,]*\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*?)\s*$")
PLAIN = ("1", "%", "currency", "", None)
CERTIFIED, UNVERIFIED, ABSTAIN = "CERTIFIED", "UNVERIFIED", "ABSTAIN"


def _q(value: float, unit: str):
    try:
        return Quantity(value, unit)
    except (UnitError, ValueError, TypeError, KeyError):
        return None


def convert(value: float, unit: str, requested: str):
    """(value in the requested unit, problem or None)."""
    unit = (unit or "").strip()
    if requested in PLAIN or unit in ("", requested):
        if requested in PLAIN and unit not in ("", requested, "1"):
            return None, f"unit '{unit}' given where a plain number ({requested}) was requested"
        return value, None
    got, want = _q(value, unit), _q(1.0, requested)
    if got is None:
        return None, f"unit '{unit}' not recognised"
    if want is None or got.dims != want.dims:
        return None, f"unit '{unit}' has other dimensions than the requested '{requested}'"
    if requested in ("degC", "degF"):
        return (got.si - 273.15 if requested == "degC" else got.si * 9 / 5 - 459.67), None
    return got.si / want.si, None


def _objects(text: str):
    """Every balanced top-level {...} in the text that parses as a JSON object, last first."""
    found, depth, start, in_str, esc = [], 0, None, False, False
    for k, ch in enumerate(text):
        if in_str:
            esc = (ch == "\\") and not esc
            if ch == '"' and not esc:
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth, start = depth + 1, (k if depth == 0 else start)
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start:k + 1])
                    if isinstance(obj, dict):
                        found.append(obj)
                except ValueError:
                    pass
    return found[::-1]


def _canon(key: str) -> str:
    key = re.sub(r"\(.*?\)|\[.*?\]", "", str(key))
    return re.sub(r"[^a-z0-9]", "", key.lower())


def validate(text: str, answers: dict):
    """-> {values, problems, repairs}; values only holds keys that passed."""
    repairs, problems, values = [], [], {}
    objs = _objects(text or "")
    if not objs:
        return {"values": {}, "problems": ["the reply holds no JSON object"], "repairs": []}
    canon = {_canon(k): k for k in answers}
    obj = None
    for cand in objs:
        if any(_canon(k) in canon for k in cand):
            obj = cand
            break
        inner = [v for v in cand.values() if isinstance(v, dict) and any(_canon(k) in canon for k in v)]
        if len(inner) == 1:
            obj = inner[0]
            repairs.append("answer object unwrapped from its container")
            break
    if obj is None:
        return {"values": {}, "problems": [f"the JSON object has none of the requested keys ({', '.join(answers)})"],
                "repairs": repairs}
    seen = {}
    for k, v in obj.items():
        c = _canon(k)
        if c in canon:
            if k != canon[c]:
                repairs.append(f"key '{k}' read as '{canon[c]}'")
            seen[canon[c]] = v
    for key, unit in answers.items():
        if key not in seen:
            problems.append(f"missing key '{key}' ({unit})")
            continue
        raw, given_unit = seen[key], ""
        if isinstance(raw, dict) and "value" in raw:
            raw, given_unit = raw["value"], str(raw.get("unit", ""))
        if isinstance(raw, bool) or raw is None:
            problems.append(f"'{key}' is not a number")
            continue
        if isinstance(raw, str):
            m = NUM.match(raw)
            if not m:
                problems.append(f"'{key}' is not a number ({raw[:40]!r})")
                continue
            raw, given_unit = float(m.group(1).replace(",", "")), m.group(2) or given_unit
        try:
            raw = float(raw)
        except (TypeError, ValueError):
            problems.append(f"'{key}' is not a number")
            continue
        if not math.isfinite(raw):
            problems.append(f"'{key}' is not finite")
            continue
        val, prob = convert(raw, given_unit, unit)
        if prob:
            problems.append(f"'{key}': {prob}")
            continue
        if given_unit and given_unit not in (unit, "1"):
            repairs.append(f"'{key}' converted from {given_unit} to {unit}")
        values[key] = val
    return {"values": values, "problems": problems, "repairs": repairs}


def integrity_verdict(doc: dict):
    """AEGIS verdict on the calculation itself: FAIL only if a gate other than GATE 4 (normative constraints)
    failed. A GATE 4 FAIL says the analysed design does not meet a limit (an overloaded cable): a finding about
    the design, not an error in the computed value. Replies without gates: the overall verdict."""
    gates = doc.get("gates")
    if not isinstance(gates, dict) or not gates:
        return doc.get("aegis")
    sts = {str(k): (v.get("status") if isinstance(v, dict) else v) for k, v in gates.items()}
    if any(s == "FAIL" for k, s in sts.items() if not k.startswith("G4")):
        return "FAIL"
    return "PASS" if doc.get("aegis") == "FAIL" else doc.get("aegis")


def evidence(tool_contents: list) -> list:
    """PTAH outputs seen in the conversation: [{name, si, dims, aegis, calc}]."""
    out = []
    for content in tool_contents:
        try:
            doc = json.loads(content)
        except (TypeError, ValueError):
            continue
        if not isinstance(doc, dict) or "result" not in doc:
            continue
        outputs = (doc.get("result") or {}).get("outputs") or {}
        integrity = integrity_verdict(doc)

        def walk(node, name):
            if isinstance(node, dict):
                if "value" in node and "unit" in node:
                    walk(f"{node['value']} {node['unit']}", name)
                    return
                for k, v in node.items():
                    walk(v, k)
            elif isinstance(node, list):
                for v in node:
                    walk(v, name)
            elif isinstance(node, (int, float)) and not isinstance(node, bool):
                out.append({"name": name, "si": float(node), "dims": None, "aegis": doc.get("aegis"),
                            "integrity": integrity, "calc": doc.get("calc")})
            elif isinstance(node, str):
                m = NUM.match(node)
                if m:
                    num, unit = float(m.group(1).replace(",", "")), m.group(2) or "1"
                    q = _q(num, unit)
                    if q is not None:
                        out.append({"name": name, "si": q.si, "dims": q.dims, "display": num, "unit": unit,
                                    "aegis": doc.get("aegis"), "integrity": integrity, "calc": doc.get("calc")})
        walk(outputs, "")
    return out


def _as_si(value: float, unit: str):
    if unit in PLAIN:
        return value, None
    q = _q(value, unit)
    return (q.si, q.dims) if q is not None else (None, None)


def diagnose(values: dict, answers: dict, evid: list, tol: float):
    """-> {key: {'state': supported|contradicted|unsupported, 'aegis': ..., 'detail': ...}}."""
    out = {}
    for key, val in values.items():
        si, dims = _as_si(val, answers[key])
        if si is None:
            out[key] = {"state": "unsupported", "detail": "unit not comparable"}
            continue

        def close(e):
            ref = e.get("display", e["si"]) if dims is None else e["si"]
            return abs(ref - si) <= tol * max(abs(ref), abs(si), 1e-12)
        same_dim = [e for e in evid if (dims is None) or e["dims"] == dims]
        named = [e for e in same_dim if _canon(e["name"]) == _canon(key)]
        hit = next((e for e in named if close(e)), None) or next((e for e in same_dim if close(e)), None)
        if hit:
            out[key] = {"state": "supported", "aegis": hit["aegis"], "integrity": hit.get("integrity", hit["aegis"]),
                        "detail": f"agrees with PTAH {hit['calc']}."
                        f"{hit['name']}"}
        elif named:
            e = named[0]
            shown = e.get("display", e["si"])
            out[key] = {"state": "contradicted", "aegis": e["aegis"],
                        "detail": f"'{key}' = {val:.6g} {answers[key]} disagrees with PTAH {e['calc']}.{e['name']} = "
                                  f"{shown:.6g} {e.get('unit', '')}"}
        else:
            out[key] = {"state": "unsupported", "detail": "no PTAH result to compare"}
    return out


def status(v: dict, diag: dict) -> str:
    if v["problems"] or any(d["state"] == "contradicted" for d in diag.values()):
        return ABSTAIN
    if all(d["state"] == "supported" and d.get("integrity", d.get("aegis")) != "FAIL" for d in diag.values()):
        return CERTIFIED
    return UNVERIFIED


def correction(v: dict, diag: dict, answers: dict) -> str | None:
    """The user message that asks for a correction, or None if nothing needs one."""
    issues = list(v["problems"]) + [d["detail"] for d in diag.values() if d["state"] == "contradicted"]
    if not issues:
        return None
    keys = ", ".join(f'"{k}": <number in {u}>' for k, u in answers.items())
    return ("Your reply cannot be accepted yet:\n- " + "\n- ".join(issues) +
            f"\nCheck these points (use the tool again if needed), then reply with only {{{keys}}}.")


class Controller:
    """Bounded loop state for one problem."""

    def __init__(self, answers: dict, tol: float, max_rounds: int = 2, token_budget: int = 16000):
        self.answers, self.tol, self.max_rounds, self.token_budget = answers, tol, max_rounds, token_budget
        self.rounds, self.log = 0, []

    def review(self, text: str, tool_contents: list, tokens_used: int, last: bool = False):
        """-> (message to send or None, final record or None). Exactly one of the two is set."""
        v = validate(text, self.answers)
        diag = diagnose(v["values"], self.answers, evidence(tool_contents), self.tol)
        msg = correction(v, diag, self.answers)
        self.log.append({"round": self.rounds, "problems": v["problems"], "repairs": v["repairs"],
                         "contradictions": [d["detail"] for d in diag.values() if d["state"] == "contradicted"]})
        if msg and not last and self.rounds < self.max_rounds and tokens_used < self.token_budget:
            self.rounds += 1
            return msg, None
        st = status(v, diag)
        why = None
        if st == ABSTAIN:
            why = ("no final reply within the turn limit" if last else
                   "token budget reached" if tokens_used >= self.token_budget and self.rounds < self.max_rounds
                   else f"still unresolved after {self.rounds} correction round(s)")
        return None, {"status": st, "values": {} if st == ABSTAIN else v["values"], "diagnosis": diag,
                      "repairs": v["repairs"], "rounds": self.rounds, "abstain_reason": why, "log": self.log}
