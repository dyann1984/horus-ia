"""HORUS ADAPTIVE CORE: deterministic triage that activates only the roles a task needs.

No model call, no network, no state outside the returned `Triage`. Inputs are
the task instruction, an inventory of the task's files (size, path) and the
names of the task's MCP tools. Signals are generic engineering features: the
router never recognises or branches on specific benchmark tasks.

Roles are prompt briefs plus tool permissions inside one model conversation per
stage, not separate agents: that avoids redundant agent-to-agent conversations.
"""
from __future__ import annotations

import dataclasses
import re

ALWAYS = ("HORUS CORE", "AEGIS", "OSIRIS")
DOMAIN = ("IMHOTEP", "ATLAS", "TESLA", "VULCAN")
SERVICES = ("MIDAS", "DAEDALUS", "THOTH", "THEMIS", "ORACLE")
ORDER = ("HORUS CORE",) + DOMAIN + SERVICES + ("AEGIS", "OSIRIS")

# Keyword evidence per role (whole words or phrases, case-insensitive).
KEYWORDS = {
    "IMHOTEP": ("civil", "foundation", "footing", "footings", "geotech", "geotechnical", "settlement", "bearing capacity",
                "soil", "clay", "fill", "compaction", "earthwork", "grading", "drainage", "stormwater", "spillway",
                "basin", "excavation", "shoring", "groundwater", "pile", "piers", "site layout", "pavement"),
    "ATLAS": ("structural", "structure", "beam", "beams", "column", "columns", "load combination", "seismic", "wind load",
              "diaphragm", "shear wall", "steel", "deck", "connection", "moment", "deflection", "frame", "truss",
              "lateral", "gravity load", "concrete", "rebar", "slab", "slabs", "girder", "joist"),
    "TESLA": ("electrical", "voltage", "voltage drop", "ampacity", "transformer", "circuit", "feeder", "cable",
              "conductor", "switchgear", "kva", "kv", "busway", "short circuit", "solar", "pv", "interconnection",
              "energization", "backfeed", "photovoltaic", "inverter", "grounding", "lighting", "division 26"),
    "VULCAN": ("mechanical", "hvac", "cooling", "chilled water", "condenser", "heat rejection", "duct", "pump", "piping",
               "thermal", "heat transfer", "fire", "sprinkler", "cfd", "les", "flushing", "passivation", "tank",
               "plumbing", "airflow", "fan"),
    "MIDAS": ("cost", "costs", "estimate", "budget", "unit price", "apu", "price", "pricing", "bill of materials",
              "quantity", "quantities", "takeoff", "life cycle", "life-cycle", "lcc", "net present value", "fee",
              "workbook", "bid"),
    "DAEDALUS": ("cad", "bim", "ifc", "ifc4", "geometry", "clash", "routing", "3d model", "model", "drawing sheet",
                 "dwg", "dxf", "layout", "coordinates"),
    "THOTH": ("drawing", "drawings", "specification", "specifications", "pdf", "revision", "document", "documents",
              "memo", "report", "markup", "markups", "comment", "comments", "email", "letter", "record", "records",
              "submittal", "sheet index", "word"),
    "THEMIS": ("code", "standard", "standards", "compliance", "regulation", "regulations", "requirement",
               "requirements", "asce", "aci", "aisc", "nec", "nfpa", "ibc", "ieee", "ashrae", "osha", "permit",
               "approval", "agency", "utility"),
    "ORACLE": ("optimize", "optimise", "optimal", "optimization", "minimize", "minimise", "maximize", "maximise",
               "optimizes", "optimizing", "optimized", "minimizes", "minimizing", "minimized", "minimum cost",
               "maximizes", "maximizing", "maximized",
               "lowest cost", "least cost", "most economical", "objective", "trade-off", "tradeoff", "simulation",
               "converge", "convergence", "iterate", "sensitivity"),
}
# File-type evidence per role.
EXTENSIONS = {
    "DAEDALUS": (".ifc", ".dwg", ".dxf", ".step", ".stp", ".obj", ".stl", ".rvt"),
    "THOTH": (".pdf", ".docx", ".doc", ".md", ".txt", ".eml", ".msg", ".pptx", ".html"),
    "MIDAS": (".xlsx", ".xls", ".xlsm"),
    "ORACLE": (".inp", ".fds", ".out"),
}
# MCP tool-name evidence per role.
MCP_HINTS = {
    "DAEDALUS": ("cad", "ifc", "bim", "geometry", "layer", "drawing", "model"),
    "THOTH": ("doc", "document", "pdf", "mail", "email", "inbox", "message", "file"),
    "MIDAS": ("sheet", "spreadsheet", "cell", "workbook", "xlsx", "range"),
}

BRIEFS = {
    "HORUS CORE": "Coordinate: read the whole task and its files first, keep one evidence trail, finish within time.",
    "IMHOTEP": "Civil/geotechnical: take soil parameters, loads and criteria only from the task files; state the method "
               "(e.g. consolidation, bearing capacity, hydrology) and its assumptions; check units and limits.",
    "ATLAS": "Structural: make the load path explicit; build load combinations from the governing standard named in "
             "the task; compute demand/capacity ratios with code, show the governing case, check units.",
    "TESLA": "Electrical: take conductor, equipment and utility data from the task files; compute voltage drop, ampacity "
             "and capacity with code; state derating factors and their source.",
    "VULCAN": "Mechanical/thermal/fire: keep mass and energy balances consistent; state flow, head and heat-load bases; "
              "check simulation evidence against stated acceptance criteria.",
    "MIDAS": "Cost: use only task-provided quantities, prices and percentage rules; compute with code or the "
             "calculate_apu tool; keep units of quantity and price identical; never invent prices.",
    "DAEDALUS": "CAD/BIM: produce or edit models with code; validate schema/format (e.g. IFC4), coordinates, units and "
                "clearances; re-open the file to confirm it parses.",
    "THOTH": "Documents: extract the requirements, comments and data from the task's documents before deciding; cite "
             "file and page/sheet for key inputs.",
    "THEMIS": "Requirements: keep a register of every binding requirement (source, value, how checked); cite only "
              "standards and clauses present in or named by the task.",
    "ORACLE": "Optimisation: first satisfy every hard constraint, then improve the objective; compare against a simple "
              "compliant baseline and report the margin.",
    "AEGIS": "Independent check: recompute key numbers, confirm every requested part exists, flag unsupported claims.",
    "OSIRIS": "Deliverables: exact paths and formats the task asks for; files re-opened after writing; final answer "
              "lists each file and its key results, and states open issues honestly.",
}

MAX_SPECIALISTS = {"SIMPLE": 1, "STANDARD": 2, "COMPLEX": 3}
FIX_ROUNDS = {"SIMPLE": 1, "STANDARD": 2, "COMPLEX": 2}
PLAN_SHARE = {"SIMPLE": 0.05, "STANDARD": 0.1, "COMPLEX": 0.12}


@dataclasses.dataclass(frozen=True)
class Triage:
    active: tuple[str, ...]
    scores: dict
    tier: str
    signals: dict
    fix_rounds: int
    plan_share: float

    def brief(self, include=None) -> str:
        names = [r for r in self.active if include is None or r in include]
        return "\n".join(f"- {r}: {BRIEFS[r]}" for r in names)


def _compile(words):
    return re.compile(r"(?<![\w-])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
                      + r")(?![\w-])", re.I)


_KW = {role: _compile(words) for role, words in KEYWORDS.items()}


def triage(instruction: str, inventory=(), mcp_tools=()) -> Triage:
    """Scores the roles and returns the activation decision.

    Args:
      instruction: the task text.
      inventory: iterable of (size_bytes, path) for the task's files.
      mcp_tools: iterable of MCP tool names offered by the task.
    """
    text = instruction or ""
    scores = {r: 0.0 for r in DOMAIN + SERVICES}
    for role, rx in _KW.items():
        hits = {m.group(0).casefold() for m in rx.finditer(text)}
        scores[role] += min(len(hits), 6)
    files = [(int(s), str(p)) for s, p in inventory][:5000]
    ext_count = {}
    for _, path in files:
        low = path.casefold()
        for role, exts in EXTENSIONS.items():
            if low.endswith(exts):
                ext_count[role] = ext_count.get(role, 0) + 1
    for role, n in ext_count.items():
        scores[role] += 1.5 if n >= 1 else 0
    tool_text = " ".join(mcp_tools).casefold()
    for role, hints in MCP_HINTS.items():
        if any(h in tool_text for h in hints):
            scores[role] += 1.0
    objective = bool(_KW["ORACLE"].search(text))

    domain = sorted((r for r in DOMAIN if scores[r] >= 1), key=lambda r: (-scores[r], ORDER.index(r)))
    total_bytes = sum(s for s, _ in files)
    deliverable_mentions = len(set(re.findall(r"(/[\w./-]+\.\w{2,5})\b", text)))
    complexity = (len(domain) + (len(files) > 40) + (total_bytes > 50_000_000) + bool(mcp_tools)
                  + (deliverable_mentions > 3) + objective + (len(text) > 6000))
    tier = "SIMPLE" if complexity <= 1 else "STANDARD" if complexity <= 3 else "COMPLEX"
    chosen = domain[:MAX_SPECIALISTS[tier]]
    # A secondary discipline joins only with clear evidence (half the leader's score and >= 2 hits).
    if len(chosen) > 1:
        lead = scores[chosen[0]]
        chosen = [chosen[0]] + [r for r in chosen[1:] if scores[r] >= max(2, lead / 2)]
    services = [r for r in SERVICES if r != "ORACLE" and scores[r] >= 1]
    # THEMIS needs more than a stray "code"/"standard": two hits, or one with domain work present.
    if "THEMIS" in services and scores["THEMIS"] < 2 and not chosen:
        services.remove("THEMIS")
    if objective and (chosen or scores["MIDAS"] >= 1):
        services.append("ORACLE")
    active = tuple(r for r in ORDER if r in ALWAYS or r in chosen or r in services)
    signals = {
        "files": len(files), "bytes": total_bytes, "mcp_tools": len(tuple(mcp_tools)),
        "extensions": ext_count, "objective": objective, "deliverable_paths": deliverable_mentions,
        "complexity": complexity,
    }
    return Triage(active, {k: v for k, v in scores.items() if v}, tier, signals, FIX_ROUNDS[tier], PLAN_SHARE[tier])
