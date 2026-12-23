"""The deterministic core: catalogue, calculation, relevance ranking and the measured state of each agent."""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata

from amonra import apu, config, diagrams
from amonra.claims import scope
from amonra.examples import EXAMPLES, TITLES
from amonra.security import TooMuch, bound
from anubis import ooxml
from anubis.docxw import write_docx
from amun.selfcheck import evidence
from horus_router import BRIEFS
from osiris import verify as osiris_verify
from ptah import CALCS
from ptah.oracle import Engine
from thoth import Index

DISCIPLINE = {"IMHOTEP": "Civil y geotecnia", "ATLAS": "Estructuras", "TESLA": "Eléctrica",
              "VULCAN": "Mecánica y térmica", "MIDAS": "Costos"}
# What each agent is here, in one line. "deterministic": runs without a model; "model": a role brief for the model.
AGENTS = {
    "HORUS CORE": ("Coordinación", "model", "Lee la tarea completa, elige los especialistas y mantiene un solo hilo de evidencia."),
    "ORACLE": ("Selección y caché", "deterministic", "Elige las calculadoras que encajan con el problema y evita repetir trabajo."),
    "THEMIS": ("Requisitos y normas", "model", "Registra cada requisito obligatorio con su fuente y su comprobación."),
    "THOTH": ("Evidencia documental", "deterministic", "Busca en los documentos entregados y cita archivo, líneas y huella."),
    "ANUBIS": ("Archivos", "deterministic", "Lee PDF, Word, Excel, DXF, SVG e IFC, y escribe los informes en Word y Excel."),
    "IMHOTEP": ("Civil y geotecnia", "deterministic", "Capacidad de carga, asentamientos, canales, tuberías y cantidades de obra."),
    "ATLAS": ("Estructuras", "deterministic", "Vigas, armaduras, secciones y esfuerzos, con equilibrio comprobado."),
    "TESLA": ("Eléctrica", "deterministic", "Potencia, caída de tensión, redes de CC, balance de fases y ampacidad."),
    "VULCAN": ("Mecánica y térmica", "deterministic", "Flujo en tuberías, calor, intercambiadores, gases y aire húmedo."),
    "MIDAS": ("Costos", "deterministic", "Precios unitarios, valor presente y comparación de alternativas."),
    "DAEDALUS": ("CAD y BIM", "model", "En proyectos genera la planta y su DXF sin modelo. En consultas lee y produce geometría con ANUBIS."),
    "PTAH": ("Motor de cálculo", "deterministic", "Ejecuta todos los cálculos de los especialistas, con unidades, fórmula y referencias."),
    "AEGIS": ("Verificación", "deterministic", "Seis puertas: evidencia, fórmulas, física, normas, geometría y entregables."),
    "AMUN": ("Rastreo de cifras", "deterministic", "Compara cada cantidad de la respuesta con los cálculos y con tus datos."),
    "OSIRIS": ("Entregables", "deterministic", "Comprueba que cada archivo entregado existe, se abre y no está vacío."),
}


def fold(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]{2,}", plain)


_WORDS = {name: set(fold(f"{title} {words} {CALCS[name].summary}")) for name, (title, words) in TITLES.items()}
_FREQ: dict = {}
for _ws in _WORDS.values():
    for _w in _ws:
        _FREQ[_w] = _FREQ.get(_w, 0) + 1


def rank(text: str, k: int = 4) -> list[str]:
    """Calculators whose words appear in the text, rarer words counting more."""
    words = set(fold(text))
    words |= {w[:-1] for w in words if w.endswith("s")} | {w[:-2] for w in words if w.endswith("es")}
    scored = [(sum(1 / _FREQ[w] for w in words & ws), n) for n, ws in _WORDS.items()]
    return [n for s, n in sorted(scored, key=lambda x: (-x[0], x[1])) if s >= 0.5][:k]


def catalog() -> list[dict]:
    return [{"id": n, "title": TITLES[n][0], "agent": c.role, "discipline": DISCIPLINE[c.role], "summary": c.summary,
             "inputs": c.inputs, "example": EXAMPLES[n]} for n, c in CALCS.items()]


def calculate(calc: str, inputs, claims=None, limits=None, rules=None, claim_tol=None) -> dict:
    """One PTAH calculation reviewed by AEGIS, with its drawing when there is one. Raises ValueError on bad input."""
    request = [inputs, claims, limits, rules]
    if len(json.dumps(request, default=str)) > config.MAX_CALC_BYTES:
        raise TooMuch(f"the calculation input is larger than {config.MAX_CALC_BYTES} bytes")
    bound(request)
    out = Engine().run(calc, inputs, claims, limits, rules, claim_tol)
    out["title"], out["agent"] = TITLES[calc][0], CALCS[calc].role
    out["diagram"] = diagrams.build(calc, inputs, out["result"]["outputs"])
    out["scope"] = scope(out)
    if calc == "apu_matrix":
        out["study"] = apu.study(out, inputs)
    return out


def _services() -> dict:
    """One real, tiny job for each module that is not a calculator. {module: what went wrong, or None}."""
    def aegis():
        gates = Engine().run("ac_power", EXAMPLES["ac_power"], {"P": "1 kW"})["aegis"]["gates"]
        assert any(v["status"] == "FAIL" for v in gates.values()), "a false claim was accepted"

    def oracle():
        assert rank("caida de tension de un alimentador")[0] == "voltage_drop", "wrong selection"

    def thoth():
        idx = Index()
        idx.add("a.txt", "La luz de la viga es de 6 m.")
        assert idx.search("luz de la viga", 1), "nothing found"

    def anubis():
        data, _ = write_docx({"title": "t", "blocks": [{"type": "paragraph", "text": "HORUS"}]})
        assert "HORUS" in ooxml.read_docx(data)["text"], "the file could not be read back"

    def osiris():
        data, _ = write_docx({"title": "t", "blocks": [{"type": "paragraph", "text": "TBD"}]})
        assert osiris_verify._docx(data), "a placeholder was accepted"

    def amun():
        out = Engine().run("ac_power", EXAMPLES["ac_power"])
        assert evidence([json.dumps(out, default=str)]), "no evidence was read"
    found = {}
    for fn in (aegis, oracle, thoth, anubis, osiris, amun):
        try:
            fn()
            found[fn.__name__.upper()] = None
        except Exception as exc:  # pylint: disable=broad-exception-caught  # reported as the module's state
            found[fn.__name__.upper()] = f"{type(exc).__name__}: {exc}"[:200]
    return found


_probe: dict = {}
_probe_lock = threading.Lock()


def self_check(max_age: float = 300) -> dict:
    """Runs one example per calculator and records what really happened; the agents' state comes from this."""
    with _probe_lock:
        if _probe and time.time() - _probe["at"] < max_age:
            return _probe
        t0, ok, failed = time.perf_counter(), {}, {}
        for name, example in EXAMPLES.items():
            role = CALCS[name].role
            try:
                out = Engine().run(name, example)
                bad = [g for g, v in out["aegis"]["gates"].items() if v["status"] == "FAIL" and not g.startswith("GATE 4")]
                if bad:
                    raise ValueError(f"AEGIS: {', '.join(bad)}")
                ok[role] = ok.get(role, 0) + 1
            except Exception as exc:  # pylint: disable=broad-exception-caught  # reported as the agent's state
                failed.setdefault(role, []).append(f"{name}: {type(exc).__name__}: {exc}"[:200])
        for name, problem in _services().items():
            if problem:
                failed.setdefault(name, []).append(problem)
        _probe.update(at=time.time(), ms=round((time.perf_counter() - t0) * 1000, 1), ok=ok, failed=failed)
        return _probe


def agents(model_ready: bool) -> list[dict]:
    probe = self_check()
    out = []
    for name, (area, kind, text) in AGENTS.items():
        tools = [n for n, c in CALCS.items() if name in (c.role, "PTAH")]
        failures = sum((probe["failed"].get(r, []) for r in DISCIPLINE), []) if name == "PTAH" else probe["failed"].get(name, [])
        passed = sum(probe["ok"].values()) if name == "PTAH" else probe["ok"].get(name, 0)
        if failures:
            state = "degraded"
        elif kind == "model":
            state = "ready" if model_ready else "needs_model"
        else:
            state = "ready"
        out.append({"id": name, "area": area, "kind": kind, "summary": text, "brief": BRIEFS.get(name, ""), "state": state,
                    "tools": tools, "checks_passed": passed, "failures": failures})
    return out