"""The tools a model may call in a conversation. Each call runs in the engine and is kept as evidence."""
from __future__ import annotations

import asyncio
import json
import time

from amonra import apu, config, engine, mathlab, section, worksheet
from amonra.dialog.given import (  # noqa: F401
    fair_claims, job_in, job_total, not_given, real_wages, slips, split_job)
from amonra.dialog.review import _load, mark_given
from amonra.examples import TITLES
from amonra.security import bound
from amonra.trace import DONE, FAILED, WARN, Trace
from horus_evidence import Evidence
from horus_tools import THOTH, ToolBox, ptah_spec, tool
from ptah import CALCS
from ptah.oracle import Engine
from ptah.units import UnitError

MATH = tool("math_study", "Numerical study of one expression of x on an interval: roots, local extremes, minimum, maximum and definite "
            "integral. Use ^ for powers; functions: " + ", ".join(mathlab.FUNCS) + ".", ["expression"],
            expression={"type": "string"}, a={"type": "number", "description": "start of the interval (default -10)"},
            b={"type": "number", "description": "end of the interval (default 10)"})
SHEET = tool("worksheet", "Arithmetic with units for a whole chain of formulas in one call, for anything ptah_calc does not cover. "
             "values: named data with units, e.g. {\"Q\": \"50 L/s\", \"H\": \"30 m\", \"price\": \"2.5 MXN/kWh\", \"i\": \"8 %\"}. "
             "steps: in order, e.g. {\"name\": \"P\", \"expr\": \"rho*g*Q*H/eta\", \"unit\": \"kW\"}. Expressions use names and plain numbers, "
             "never units; functions: sqrt, abs, min, max, exp, ln, log10, sin, cos, tan; pi is defined.", ["values", "steps"],
             values={"type": "object", "description": "every value is text with its unit; only pure ratios and counts go without one"},
             steps={"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "expr": {"type": "string"},
                                                                               "unit": {"type": "string"}}, "required": ["name", "expr", "unit"]}})


class Session:
    """What harness.agent needs from a task session, with no container behind it."""
    workdir = "/"
    mcp_servers: list = []

    def __init__(self, seconds: float):
        self.deadline = time.monotonic() + seconds
        self.final_message, self.tokens = "", 0

    def time_left(self):
        return self.deadline - time.monotonic()

    async def log(self, _text):
        return None

    async def usage(self, _model, input_tokens=0, output_tokens=0, _cached=0):
        self.tokens += input_tokens + output_tokens


def record_calculation(trace: Trace, calc: str, inputs, cards: list, claims=None, limits=None, rules=None) -> dict | None:
    """The full result behind a calculation, for its card, and the two steps it stands for: PTAH worked, AEGIS reviewed."""
    t0 = time.perf_counter()
    card = engine.calculate(calc, inputs, claims, limits, rules)
    card["request"] = {k: v for k, v in (("calc", calc), ("inputs", inputs), ("claims", claims), ("limits", limits),
                                         ("rules", rules)) if v is not None}
    cards.append(card)
    trace.step(card["agent"], "work", card["title"], DONE, "Calculado por PTAH", {"card": len(cards) - 1, "calc": calc},
               round((time.perf_counter() - t0) * 1000, 1))
    gates = {g: v["status"] for g, v in card["aegis"]["gates"].items()}
    bad, open_ = [g for g, s in gates.items() if s == "FAIL"], [g for g, s in gates.items() if s == "UNKNOWN"]
    passed = sum(s == "PASS" for s in gates.values())
    trace.step("AEGIS", "verify", "Rechaza el cálculo" if bad else "Revisa el cálculo", FAILED if bad else WARN if open_ else DONE,
               f"{passed} puertas correctas, {len(open_)} sin dato, {len(bad)} con falla", {"gates": gates, "card": len(cards) - 1})
    return card


def record_search(trace: Trace, found: dict, sources: list) -> None:
    hits = found.get("hits") or [h for h in [found.get("where")] if isinstance(h, dict)]
    for h in hits:
        if all((h["path"], h["lines"]) != (s["path"], s["lines"]) for s in sources):
            sources.append(h)
    trace.step("THOTH", "consult", "Consulta los documentos", DONE if hits else WARN,
               f"{len(hits)} pasajes encontrados" if hits else "No aparece en los documentos",
               {"query": found.get("query") or found.get("reference"), "hits": [{k: h.get(k) for k in ("path", "lines")} for h in hits]})


class SafeTools(ToolBox):
    """Only calculations and evidence search. Any other tool name is refused, whatever the model asks for."""

    def __init__(self, session, ptah: Engine, library, trace: Trace):
        super().__init__(session, Evidence(), None, writable=False, apu=True, engine=ptah, thoth=library)
        self.trace, self.contents, self.cards, self.sources, self.curves, self.sheets = trace, [], [], [], [], []
        self.job = None  # what the visitor said of the job of the last unit price: amount, currency, wage factor, VAT
        self.warned: set[tuple] = set()  # power-of-ten slips already pointed out: a value sent twice is meant
        self.given = ""  # the visitor's words and the passages read, to tell given data from assumed data

    def specs(self) -> list:
        return [ptah_spec(self.engine), MATH, SHEET] + ([THOTH] if self.thoth.candidates else [])

    async def run(self, name, raw_arguments):
        self.trace.end_turn()
        raw_arguments, job = split_job(raw_arguments, self.given) if name == "ptah_calc" else (raw_arguments, None)
        raw_arguments, factor = real_wages(raw_arguments, self.given) if name == "ptah_calc" else (raw_arguments, None)
        raw_arguments, sides = section.upright(raw_arguments, self.given) if name == "ptah_calc" else (raw_arguments, None)
        self.job = None
        content, canonical = await super().run(name, fair_claims(raw_arguments) if name == "ptah_calc" else raw_arguments)
        ok = not content.startswith("error:")
        if ok:
            self.contents.append(content)
            whole = None
            if name == "ptah_calc" and json.loads(canonical).get("calc") == "apu_matrix":  # the total never depends on the model asking for it
                unit = str((_load(json.loads(canonical).get("inputs")) or {}).get("output_unit") or "")
                job = job_in(self.given, unit) or job
                said = apu.terms(self.given)
                self.session.deadline = min(self.session.deadline, time.monotonic() + 60)  # the result is ready: the prose may not hold it back
                self.job = {k: v for k, v in {**said, "wage_factor": factor, "quantity": apu.amount(job, unit)}.items() if v is not None}
                whole = job_total(content, job, self.given, said["vat_pct"]) if job else None
        try:
            shown = json.loads(content) if ok else None
        except ValueError:
            shown = None
        args = json.loads(canonical)
        why = None if ok else content[7:300]
        self.trace.emit("tool", {"name": name, "calc": args.get("calc"), "ok": ok, "inputs": args.get("inputs"),
                                 "query": args.get("query") or args.get("locate"), "result": shown, "error": why})
        self._record(name, args, ok, shown, why)
        if ok and sides and self.cards:
            self.cards[-1]["read_as"] = f"Sección leída con base de {sides['b']} y canto de {sides['h']}, como la escribiste."
            content = json.dumps({**json.loads(content), "section_used": {"base_b": sides["b"], "depth_h": sides["h"]}}, ensure_ascii=False)
        if ok and args.get("calc") == "beam" and self.cards:
            o = self.cards[-1]["result"]["outputs"]
            low, high = (float(o[k]["value"]) if isinstance(o.get(k), dict) else 0.0 for k in ("M_min", "M_max"))
            if -low > abs(high):  # small models call every maximum "sagging"
                content = json.dumps({**json.loads(content), "governing_moment": "M_min, the negative one: hogging, with tension at the top. It is not a sagging moment"}, ensure_ascii=False)
        if ok and whole:
            mark_given(whole, self.given, self.contents)
            if whole not in self.sheets:
                self.sheets.append(whole)
                self._record("worksheet", {}, True, None, None)
            self.contents.append(json.dumps(worksheet.content(whole), ensure_ascii=False))
            content = json.dumps({**json.loads(content), "job": worksheet.content(whole)["result"]["outputs"]}, ensure_ascii=False)
        if ok and self.job is not None and self.cards and self.cards[-1].get("study"):
            study = self.cards[-1]["study"]
            top = sorted(study["sensitivity"], key=lambda r: -abs(r["prices"][2] - study["price"]))[:4]
            facts = {"wage_factor_applied": self.job.get("wage_factor"), "unit_price_if_one_input_rises_10_percent": {r["name"]: round(r["prices"][2], 2) for r in top}}
            self.contents.append(json.dumps({"calc": "apu_sensitivity", "result": {"outputs": {
                f"p{n}_{k}": round(p, 6) for n, r in enumerate(study["sensitivity"]) for k, p in enumerate(r["prices"])}}}))
            full = json.loads(content)  # the rows of the matrix are on the page: the model gets the amounts it writes about
            o, gates = full["result"]["outputs"], full.get("gates") or {}
            content = json.dumps({"calc": "apu_matrix", "outputs": {k: v for k, v in o.items() if k != "items"}, "aegis_failures": [g for g, v in gates.items() if (v.get("status") if isinstance(v, dict) else v) == "FAIL"],
                                  **({"job": full["job"]} if "job" in full else {}), **facts}, ensure_ascii=False)
        return content, canonical

    def _record(self, name, args, ok, shown, why):
        if not ok:
            owner = CALCS[args["calc"]].role if args.get("calc") in CALCS else "THOTH" if name == "thoth_search" else "HORUS CORE"
            self.trace.step(owner, "work", "Una herramienta rechazó la petición", FAILED, why or "", {"tool": name})
        elif name == "ptah_calc":
            if any(c["request"]["calc"] == args["calc"] and c["request"]["inputs"] == _load(args.get("inputs")) and "claims" not in args for c in self.cards):
                return  # the same calculation again: its card is already there
            try:
                record_calculation(self.trace, args["calc"], _load(args.get("inputs")), self.cards,
                                   *(_load(args.get(k)) for k in ("claims", "limits", "rules")))
                inputs = _load(args.get("inputs"))
                if self.job is not None:
                    self.cards[-1]["job"] = self.job
                    inputs = apu.base_wages(inputs, self.job.get("wage_factor") or 1)
                missing = not_given(inputs, "\n".join([self.given, *(str(h.get("text") or "") for h in self.sources)]), self.contents[:-1])
                self.cards[-1]["assumed"] = missing
                if missing:
                    self.trace.step("AMUN", "verify", "Señala datos supuestos", WARN, "No vienen de tu mensaje: " + "; ".join(missing[:8]), {"assumed": missing})
            except (ValueError, TypeError, KeyError, AttributeError):  # the reply itself is already in the conversation
                self.trace.step("PTAH", "work", TITLES[args["calc"]][0], DONE, "", {"calc": args["calc"]})
        elif name == "thoth_search":
            record_search(self.trace, shown or {}, self.sources)
        elif name == "worksheet":
            sheet = self.sheets[-1]
            self.trace.step("PTAH", "work", "Calcula la cadena", DONE, f"{len(sheet['steps'])} pasos con unidades", {"sheet": len(self.sheets) - 1})
            assumed = [v["name"] for v in sheet["values"] if not v["given"]]
            if assumed:
                self.trace.step("AMUN", "verify", "Señala datos supuestos", WARN, "No vienen de tu mensaje: " + ", ".join(assumed), {"assumed": assumed})
        elif name == "math_study" and shown:
            self.trace.step("HORUS CORE", "work", "Estudia la función", DONE, shown["expression"], {"curve": len(self.curves) - 1})
        else:
            self.trace.step("MIDAS", "work", "Precio unitario", DONE, "", {"tool": name})

    async def _dispatch(self, name, args):
        if name not in ("ptah_calc", "thoth_search", "math_study", "worksheet"):
            return "error: that tool is not available in this service"
        if len(json.dumps(args, default=str)) > config.MAX_CALC_BYTES:
            return "error: the input is too large"
        bound({k: (json.loads(v) if k in ("inputs", "items_json") and isinstance(v, str) else v) for k, v in args.items()})
        if name == "math_study":
            try:
                out = await asyncio.to_thread(mathlab.study, str(args.get("expression", "")), float(args.get("a", -10)), float(args.get("b", 10)))
            except (mathlab.MathError, TypeError, ValueError) as exc:
                return f"error: {exc}"
            self.curves.append(out)
            return json.dumps({k: v for k, v in out.items() if k not in ("x", "y", "kind")}, ensure_ascii=False)
        if name == "worksheet":
            try:
                sheet = worksheet.run(_load(args.get("values")), _load(args.get("steps")))
            except ValueError as exc:
                return f"error: {exc}"
            mark_given(sheet, "\n".join([self.given, *(str(h.get("text") or "") for h in self.sources)]), self.contents)
            self.sheets.append(sheet)
            return json.dumps(worksheet.content(sheet), ensure_ascii=False)
        wrong = [s for s in slips(_load(args.get("inputs")), self.given) if s not in self.warned]
        if wrong:
            self.warned.update(wrong)
            return "error: " + "; ".join(f"{k}: the user wrote {said}, not {sent}" for k, sent, said in wrong[:4]) + ". Send the values and units exactly as the user wrote them"
        try:
            return await super()._dispatch(name, args)
        except UnitError as exc:
            inputs = _load(args.get("inputs"))
            bare = [k for k, v in inputs.items() if isinstance(v, (int, float))] if isinstance(inputs, dict) else []
            return f"error: {exc}. Send again every physical input as text with its unit, such as \"480 V\", \"21.3 kW\" or \"8 m\"" + (
                f"; these came as bare numbers: {', '.join(bare)}" if bare else "")
