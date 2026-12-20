"""OSIRIS grader: opens the deliverables of one run with EXTERNAL readers and compares with references.py.

Readers: openpyxl (cached values only), python-docx, ezdxf, IfcOpenShell (validation + geometry volumes), zipfile,
and python3 for the scripts (run in the work directory, 60 s limit). Nothing from ANUBIS or PTAH is used.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from references import reference  # noqa: E402

NUM = re.compile(r"(?<![\w.])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?")


def libs():
    out = {}
    for name in ("openpyxl", "docx", "ezdxf"):
        try:
            out[name] = __import__(name)
        except ImportError:
            out[name] = None
    try:
        import ifcopenshell  # pylint: disable=import-outside-toplevel
        import ifcopenshell.geom  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
        import ifcopenshell.validate  # noqa: F401  pylint: disable=import-outside-toplevel,unused-import
        out["ifcopenshell"] = ifcopenshell
    except ImportError:
        out["ifcopenshell"] = None
    return out


def close(got, want, tol):
    if got is None:
        return False
    if isinstance(want, int) and not isinstance(want, bool):  # counts and chosen sizes: exact
        return abs(got - want) < 1e-6
    return abs(got - want) <= max(tol * abs(want), 5e-4)


def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, dict) and "value" in x:
        return num(x["value"])
    if isinstance(x, str):
        m = NUM.search(x)
        return float(m.group(0).replace(",", "")) if m else None
    return None


def last_json(text):
    for m in reversed(list(re.finditer(r"\{[^{}]*\}", text or "", re.S))):
        try:
            obj = json.loads(m.group(0))
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def numbers_in(text):
    return [float(m.group(0).replace(",", "")) for m in NUM.finditer(text)]


def compare(values: dict, ref: dict, tol: float) -> dict:
    out = {}
    for k, want in ref.items():
        got = None
        if values:
            hit = next((v for kk, v in values.items() if str(kk).strip().lower() == k.lower()), None)
            got = num(hit)
        out[k] = {"want": round(want, 6), "got": got, "ok": close(got, want, tol)}
    return out


def _xlsx(path, ref, tol, L):
    wb = L["openpyxl"].load_workbook(path, data_only=True)
    sheet = next((wb[n] for n in wb.sheetnames if n.strip().lower() == "results"), None)
    if sheet is None:
        return False, "no sheet named Results", None
    vals = {}
    for row in sheet.iter_rows(min_col=1, max_col=2, values_only=True):
        if row and isinstance(row[0], str):
            vals[row[0]] = row[1] if len(row) > 1 else None
    cmp_ = compare(vals, ref, tol)
    bad = {k: v for k, v in cmp_.items() if not v["ok"]}
    return not bad, (f"Results sheet values: {bad}" if bad else "Results sheet values match"), cmp_


def _docx(path, ref, tol, L):
    d = L["docx"].Document(path)
    text = "\n".join(p.text for p in d.paragraphs)
    for t in d.tables:
        text += "\n" + "\n".join(c.text for row in t.rows for c in row.cells)
    nums = numbers_in(text)
    missing = [k for k, want in ref.items() if not any(close(n, want, tol) for n in nums)]
    return not missing, (f"values not found in the report: {missing}" if missing else "every value stated"), None


def _py(path, ref, tol, workdir):
    try:
        res = subprocess.run([sys.executable, "-I", path], cwd=workdir, capture_output=True, text=True, timeout=60,
                             check=False, env={"PATH": os.environ.get("PATH", ""), "HOME": workdir})
    except subprocess.TimeoutExpired:
        return False, "script timed out", None
    obj = last_json(res.stdout)
    if res.returncode != 0 or obj is None:
        return False, f"exit {res.returncode}; no JSON printed: {res.stdout[-200:]}{res.stderr[-200:]}", None
    cmp_ = compare(obj, ref, tol)
    bad = {k: v for k, v in cmp_.items() if not v["ok"]}
    return not bad, (f"printed values: {bad}" if bad else "printed values match"), cmp_


def _dxf(path, spec, ref, tol, L):
    doc = L["ezdxf"].readfile(path)
    audit = doc.audit()
    pts, length = [], 0.0
    for e in doc.modelspace():
        if e.dxf.layer.upper() != spec["layer"].upper():
            continue
        t = e.dxftype()
        if t == "LINE":
            a, b = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
            pts += [a, b]
            length += math.dist(a, b)
        elif t in ("LWPOLYLINE", "POLYLINE"):
            vs = [(p[0], p[1]) for p in (e.get_points("xy") if t == "LWPOLYLINE" else
                                         [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices])]
            closed = e.closed if t == "LWPOLYLINE" else e.is_closed
            if closed and vs and vs[0] != vs[-1]:
                vs.append(vs[0])
            pts += vs
            length += sum(math.dist(vs[i], vs[i + 1]) for i in range(len(vs) - 1))
    if not pts:
        return False, f"nothing on layer {spec['layer']}", None
    ext = [max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts)]
    want_len = ref[spec["length"]] if isinstance(spec["length"], str) else spec["length"]
    ok_ext = all(close(g, w, tol) for g, w in zip(ext, spec["extent"]))
    ok_len = close(length, want_len, tol)
    ok = ok_ext and ok_len and not audit.has_errors
    return ok, f"layer {spec['layer']}: extent {[round(x, 3) for x in ext]} (want {spec['extent']}), length " \
               f"{round(length, 3)} (want {round(want_len, 3)}), audit errors {len(audit.errors)}", None


def _volume(shape):
    v, f = shape.geometry.verts, shape.geometry.faces
    t = 0.0
    for i in range(0, len(f), 3):
        a, b, c = (v[3 * f[i + k]:3 * f[i + k] + 3] for k in range(3))
        t += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return abs(t) / 6


def _ifc(path, spec, tol, L):
    ios = L["ifcopenshell"]
    m = ios.open(path)
    log = ios.validate.json_logger()
    ios.validate.validate(m, log)
    notes, ok = [], not log.statements
    if log.statements:
        notes.append(f"{len(log.statements)} schema issue(s): {str(log.statements[0].get('message'))[:120]}")
    for t, n in spec.get("types", {}).items():
        got = len(m.by_type(t))
        if got != n:
            ok = False
            notes.append(f"{t}: {got} (want {n})")
    for t, n in spec.get("min", {}).items():
        got = len(m.by_type(t))
        if got < n:
            ok = False
            notes.append(f"{t}: {got} (want at least {n})")
    settings = ios.geom.settings()
    for t, want in spec.get("volume", {}).items():
        try:
            vol = sum(_volume(ios.geom.create_shape(settings, e)) for e in m.by_type(t))
        except Exception as exc:  # pylint: disable=broad-exception-caught  # no geometry is a failed check
            ok = False
            notes.append(f"{t}: no geometry ({type(exc).__name__})")
            continue
        if not abs(vol - want) <= max(tol, 0.01) * want:
            ok = False
        notes.append(f"{t} volume {round(vol, 6)} (want {want})")
    return ok, "; ".join(notes) or "valid", None


def _zip(path, members):
    try:
        z = zipfile.ZipFile(path)
        bad = z.testzip()
    except (zipfile.BadZipFile, OSError) as exc:
        return False, f"not a ZIP: {exc}", None
    names = {os.path.basename(n) for n in z.namelist()}
    missing = [m for m in members if m not in names]
    ok = bad is None and not missing
    return ok, ("CRC error in " + bad if bad else "") + (f"missing members {missing}" if missing else "members present"), None


def grade(problem: dict, workdir: str, final_message: str, L=None) -> dict:
    L = L or libs()
    ref = reference(problem["id"])
    tol = problem["tol"]
    checks = []

    def add(name, ok, detail, values=None):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, **({"values": values} if values else {})})
    answer = compare(last_json(final_message) or {}, ref, tol)
    add("final reply JSON", all(v["ok"] for v in answer.values()),
        {k: v for k, v in answer.items() if not v["ok"]} or "all results correct")
    for rel, kind in problem["files"].items():
        path = os.path.join(workdir, rel)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            add(f"{rel} exists", False, "missing or empty")
            continue
        try:
            if kind == "xlsx":
                add(f"{rel} (openpyxl)", *_xlsx(path, ref, tol, L))
            elif kind == "docx":
                add(f"{rel} (python-docx)", *_docx(path, ref, tol, L))
            elif kind == "py":
                add(f"{rel} (python3)", *_py(path, ref, tol, workdir))
            elif kind == "dxf":
                add(f"{rel} (ezdxf)", *_dxf(path, problem["checks"]["dxf"], ref, tol, L))
            elif kind == "ifc":
                add(f"{rel} (IfcOpenShell)", *_ifc(path, problem["checks"]["ifc"], tol, L))
            elif kind == "zip":
                add(f"{rel} (zipfile)", *_zip(path, problem["checks"]["zip"]))
        except Exception as exc:  # pylint: disable=broad-exception-caught  # an unreadable deliverable fails its check
            add(f"{rel} ({kind})", False, f"cannot be read: {type(exc).__name__}: {str(exc)[:200]}")
    correct = sum(v["ok"] for v in answer.values())
    return {"id": problem["id"], "discipline": problem["discipline"], "pass": all(c["ok"] for c in checks),
            "answer_accuracy": round(correct / len(ref), 4), "results_correct": correct, "results_total": len(ref),
            "deliverables_ok": sum(c["ok"] for c in checks[1:]), "deliverables_total": len(checks) - 1,
            "checks": checks}


