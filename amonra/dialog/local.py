"""The answer of the engine alone, without a model, and the plan of specialists for a problem."""
from __future__ import annotations

import json
import re

from amonra import apu, documents, engine, english, i18n, mathlab, reader, worksheet
from amonra.dialog.given import job_in, job_total, real_wages
from amonra.dialog.review import grounding, mark_given, verdict_of
from amonra.dialog.tools import record_calculation, record_search
from amonra.examples import TITLES
from amonra.trace import DONE, FAILED, WARN, Trace
from horus_router import ALWAYS, ORDER, triage
from ptah import CALCS

SPECIALISTS = tuple(r for r in ORDER if r not in ALWAYS)
WORKERS = ("IMHOTEP", "ATLAS", "TESLA", "VULCAN", "MIDAS")
# Spanish signals for the harness's triage, whose own keywords are English. It is extended here, not changed.
SPANISH = (("structural beam", r"\b(viga|columna|losa|estructura\w*|armadura|acero|sismo|sismic\w+|flecha|momento flector)"),
           ("geotechnical soil", r"\b(suelo|zapata|cimentacion\w*|arcilla|geotecni\w+|asentamiento\w*|canal|talud|excavacion)"),
           ("electrical voltage", r"\b(electric\w+|tension electrica|caida de tension|alimentador|transformador|conductor|trifasic\w+|corriente|potencia activa)"),
           ("mechanical thermal", r"\b(termic\w+|calor|bomba|ventilacion|refrigeracion|aire acondicionado|caldera|fluido)"),
           ("cost price", r"\b(costo\w*|coste\w*|precio\w*|presupuesto\w*|inversion\w*|valor presente|rentabilidad|economic\w+|financier\w+)"),
           ("document report", r"\b(documento\w*|informe\w*|contrato\w*|plano\w*|memoria de calculo|especificacion\w*)"),
           ("compliance requirement", r"\b(norma\w*|reglamento\w*|cumpl\w+|requisito\w*|codigo de construccion)"),
           ("bim geometry", r"\b(bim|ifc|dxf|cad|geometria)"),
           ("optimize", r"\b(optimiz\w+|minimiz\w+|maximiz\w+|mas economic\w+|menor costo)"))


def plan(problem: str, chosen: tuple = (), files: tuple = ()) -> dict:
    """Who works on a problem. `chosen` is the visitor's own selection and replaces the automatic one."""
    plain = reader.fold(problem)
    extra = " ".join(words for words, rx in SPANISH if re.search(rx, plain))
    tri, calcs = triage(f"{problem} {extra}", [(0, f) for f in files]), engine.rank(problem)
    if chosen:
        calcs = [c for c in engine.rank(problem, 27) if CALCS[c].role in chosen][:4]
        roles = [r for r in ORDER if r in ALWAYS or r in chosen]
    else:
        roles = [r for r in tri.active] + [CALCS[c].role for c in calcs if CALCS[c].role not in tri.active]
        roles = list(dict.fromkeys(roles))
    return {"tier": tri.tier, "agents": roles, "manual": bool(chosen),
            "calculators": [{"id": c, "title": TITLES[c][0], "agent": CALCS[c].role} for c in calcs]}


TIER = {"SIMPLE": "Tarea simple", "STANDARD": "Tarea de dificultad media", "COMPLEX": "Tarea compleja"}


def intake(trace: Trace, problem: str, docs: list, chosen: tuple) -> dict:
    """The steps every run starts with, model or not."""
    trace.step("HORUS CORE", "receive", "Recibe el problema", DONE, f"{len(problem)} caracteres"
               + (f" y {len(docs)} documentos" if len(docs) > 1 else " y 1 documento" if docs else ""))
    for d in docs:
        trace.step("ANUBIS", "receive", "Lee el archivo", DONE if d["characters"] else WARN,
                   f"{d['name']}: {d['characters']} caracteres" if d["characters"] else f"{d['name']}: sin texto legible", {"file": d["name"]})
    p = plan(problem, chosen, tuple(d["name"] for d in docs))
    trace.step("HORUS CORE", "classify", "Clasifica la tarea", DONE, TIER[p["tier"]], {"tier": p["tier"]})
    team = [a for a in p["agents"] if a not in ALWAYS]
    trace.step("ORACLE", "select", "Toma tu selección" if p["manual"] else "Elige especialistas", DONE if team else WARN,
               ", ".join(team) if team else "Ningún especialista encaja con claridad",
               {"agents": p["agents"], "calculators": [c["id"] for c in p["calculators"]], "manual": p["manual"]})
    trace.emit("plan", p)
    return p


def _shown(card: dict, key: str) -> str:
    q = card["result"]["outputs"].get(key)
    return f"{q['value']:.5g} {'' if q['unit'] == '1' else q['unit'].replace('*', '·')}".strip() if isinstance(q, dict) and "value" in q else ""


LINES = {"beam": (("M_max", "Momento máximo"), ("M_min", "Momento mínimo"), ("V_abs_max", "Cortante máximo")),
         "ac_power": (("P", "Potencia activa"), ("Q", "Potencia reactiva"), ("S", "Potencia aparente"))}


def solve_local(messages: list[dict], why: str, idx, docs: list, trace: Trace, chosen: tuple = ()) -> dict:
    """HORUS without a model: it solves what it can read exactly, and says which tool fits the rest."""
    problem = messages[-1]["content"]
    p = intake(trace, problem, docs, chosen)
    cards, curves, sources, tools, text, sheets = [], [], [], [], [], []
    got, curve, price = reader.read(problem), reader.read_curve(problem), reader.apu(problem)
    verdict, ground = "NO_MODEL", None
    if price:
        asked = english.price(problem)
        said = apu.terms(asked)
        raw, factor = real_wages(json.dumps({"calc": "apu_matrix", "inputs": price}), asked)
        card = record_calculation(trace, "apu_matrix", json.loads(raw)["inputs"], cards)
        job = job_in(asked, price["output_unit"])
        card["assumed"], card["job"] = [], {k: v for k, v in {**said, "wage_factor": factor, "quantity": apu.amount(job, price["output_unit"])}.items() if v is not None}
        content = [json.dumps({"calc": "apu_matrix", "aegis": card["aegis"]["overall"], "result": card["result"]}, default=str)]
        whole = job_total(content[0], job, asked, said["vat_pct"]) if job else None
        if whole:
            mark_given(whole, problem, content)
            sheets.append(whole)
            content.append(json.dumps(worksheet.content(whole), ensure_ascii=False))
        tools.append("ptah_calc")
        text += [f"Leí de tu mensaje {sum(len(price.get(k, [])) for k in ('materials', 'labor', 'equipment'))} conceptos con su cantidad y su precio, y no añadí ningún dato.",
                 facts_of(cards, sheets)]
        if factor:
            text.append(f"Apliqué a los salarios el factor de salario real que diste, {factor:g}.")
        ground = grounding("\n".join(text), content, problem)
        verdict = verdict_of(content, ground)
        trace.step("AMUN", "verify", "Rastrea las cantidades", WARN if ground["untraced"] else DONE,
                   f"{ground['traced']} de {ground['quantities']} coinciden con el cálculo o con tus datos", ground)
    elif got:
        card = record_calculation(trace, got["calc"], got["inputs"], cards)
        tools.append("ptah_calc")
        text.append("Leí de tu mensaje: " + "; ".join(f"{k}, {v}" for k, v in got["read"]) + ".")
        rows = [(name, _shown(card, k)) for k, name in LINES[got["calc"]]]
        text.append("\n".join(f"- {name}: **{v}**" for name, v in rows if v))
        content = [json.dumps(card, default=str)]
        ground = grounding("\n".join(text), content, problem)
        verdict = verdict_of(content, ground)
        trace.step("AMUN", "verify", "Rastrea las cantidades", WARN if ground["untraced"] else DONE,
                   f"{ground['traced']} de {ground['quantities']} coinciden con el cálculo o con tus datos", ground)
    elif curve:
        try:
            out = mathlab.study(curve["expression"], curve["a"], curve["b"])
            curves.append(out)
            tools.append("math_study")
            trace.step("HORUS CORE", "work", "Estudia la función", DONE, out["expression"], {"curve": 0})
            text.append(describe(out) + ("" if curve["given"] else " No diste un intervalo, así que usé de -10 a 10."))
            verdict = "NUMERIC"
        except mathlab.MathError as exc:
            trace.step("HORUS CORE", "work", "No pudo leer la función", FAILED, str(exc))
            text.append(f"No pude estudiar esa función: {exc}.")
    if idx is not None and idx.passages:
        found = documents.search(idx, problem, 4)
        tools.append("thoth_search")
        record_search(trace, found, sources)
        text.append("Estos pasajes de tus documentos se relacionan con la consulta." if sources else
                    "Busqué en tus documentos y no encontré pasajes relacionados.")
    if not (cards or curves or sources):
        text.append("Reconocí el tema. Para resolverlo, abre la calculadora que encaja y completa los datos con sus unidades."
                    if p["calculators"] else
                    "Para razonar sobre este problema hace falta el modelo de lenguaje. Sin él puedo calcular, graficar funciones y "
                    "buscar en los documentos que adjuntes.")
    reason = {"no_model": "Este servidor no tiene ahora un modelo de lenguaje disponible.",
              "needs_access": "La conversación con modelo necesita una cuenta o un código de acceso.",
              "quota": "La cuota gratuita del modelo se agotó por hoy, así que respondo solo con el motor de cálculo.",
              "busy": "El modelo gratuito no respondió esta vez, así que respondo solo con el motor de cálculo.",
              "allowance": "Ya usaste tus mensajes con modelo de hoy."}[why]
    trace.step("HORUS CORE", "answer", "Entrega la respuesta", WARN if verdict == "NO_MODEL" else DONE, "Sin modelo de lenguaje")
    return {"text": i18n.tr_lines("\n\n".join(t for t in text if t)), "note": reason, "mode": "deterministic", "reason": why, "verdict": verdict,
            "grounding": ground, "plan": p, "tokens": 0, "tools": tools, "cards": cards, "curves": curves, "sheets": sheets, "sources": sources,
            "steps": trace.steps}


def describe(c: dict) -> str:
    f = lambda v: f"{v:.6g}"
    out = [f"Estudié `f(x) = {c['expression']}` entre {f(c['a'])} y {f(c['b'])}."]
    out.append("Raíces: " + ", ".join(f"**{f(r)}**" for r in c["roots"]) + ("…" if c["more_roots"] else "") + "." if c["roots"]
               else "No encontré cambios de signo, así que no hay raíces que cruzar en ese intervalo.")
    out.append(f"Mínimo evaluado {f(c['min']['y'])} en x = {f(c['min']['x'])}; máximo {f(c['max']['y'])} en x = {f(c['max']['x'])}.")
    if c["extrema"]:
        out.append("Extremos locales: " + "; ".join(f"{'máximo' if e['kind'] == 'max' else 'mínimo'} **{f(e['y'])}** en x = {f(e['x'])}"
                                                    for e in c["extrema"][:8]) + ".")
    if c["integral"] is not None:
        out.append(f"Integral definida: **{f(c['integral'])}**.")
    return " ".join(out)


def facts_of(cards: list, sheets: list) -> str:
    """The results already calculated, in plain words, for when the model does not write its answer."""
    out = []
    for c in cards:
        o, job = c["result"]["outputs"], c.get("job") or {}
        if c["calc"] == "apu_matrix":
            code, u = job.get("currency", ""), o["output_unit"]
            out.append(f"- Precio unitario sin IVA: **{float(o['unit_price_before_tax']):,.2f} {code}/{u}**" if code else f"- Precio unitario sin IVA, por {u}: **{float(o['unit_price_before_tax']):,.2f}**")
        else:
            out += [f"- {i18n.label(k, c['calc'])}: **{_shown(c, k)}**" for k in list(o)[:12] if _shown(c, k)]
            for name, v in c["result"]["checks"].items():
                if name.startswith("limit:") and v["status"] in ("PASS", "FAIL"):
                    out.append("- Comparado con el límite indicado: " + ("cumple" if v["status"] == "PASS" else "no cumple"))
    names = {"total_obra": "Presupuesto sin IVA", "iva_obra": "IVA", "total_con_iva": "Presupuesto total con IVA"}
    for h in sheets:
        job = "precio_unitario" in {v["name"] for v in h["values"]}
        out += [f"- {names.get(r['name'], r['name'].replace('_', ' '))}: **{r['value']:,.2f} {r['unit']}**" if worksheet.MONEY.search(r["unit"]) else f"- {r['name'].replace('_', ' ')}: **{r['value']:.6g} {r['unit']}**"
                for r in h["steps"] if not job or r["name"] in names]
    return "Resultado del cálculo:\n\n" + "\n".join(out)
