"""IFC (ISO 10303-21 STEP physical file) generation and validation, standard library only.

`build_ifc` writes an IFC4 model with units (SI, metre or millimetre), a geometric context, the spatial structure
IfcProject > IfcSite > IfcBuilding > IfcBuildingStorey, and elements (walls, slabs, beams, columns, proxies)
whose shape is a rectangle extruded along a direction, placed in their storey. GlobalIds are 22-character IFC
base64, derived deterministically from the content so the same input gives the same file.

`validate_ifc` reads any IFC2X3/IFC4/IFC4X3 STEP file and checks what a reader needs: the envelope, FILE_SCHEMA,
unique instance ids, no references to missing instances, GlobalIds that are well-formed and unique, one
IfcProject, units assigned, every element contained in a spatial structure, and (for files written here)
positive extrusion dimensions. It does not judge the engineering content of the model.
"""
from __future__ import annotations

import hashlib
import math
import re

IFC64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
KINDS = {"wall": "IFCWALL", "slab": "IFCSLAB", "beam": "IFCBEAM", "column": "IFCCOLUMN", "footing": "IFCFOOTING",
         "member": "IFCMEMBER", "plate": "IFCPLATE", "proxy": "IFCBUILDINGELEMENTPROXY"}
PREDEFINED = {"IFCWALL": "STANDARD", "IFCSLAB": "FLOOR", "IFCBEAM": "BEAM", "IFCCOLUMN": "COLUMN",
              "IFCFOOTING": "PAD_FOOTING", "IFCMEMBER": "MEMBER", "IFCPLATE": "SHEET",
              "IFCBUILDINGELEMENTPROXY": "NOTDEFINED"}
ELEMENT_TYPES = set(KINDS.values()) | {"IFCWALLSTANDARDCASE", "IFCDOOR", "IFCWINDOW", "IFCSTAIR", "IFCRAMP",
                                       "IFCROOF", "IFCCOVERING", "IFCRAILING", "IFCPILE", "IFCCURTAINWALL",
                                       "IFCFLOWSEGMENT", "IFCPIPESEGMENT", "IFCDUCTSEGMENT", "IFCFURNISHINGELEMENT"}
MAX_BYTES = 200 << 20


def guid(seed: str) -> str:
    """A 22-character IFC GlobalId from a SHA-256 of the seed (128 bits, IFC base64 alphabet)."""
    n = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:16], "big")
    chars = [IFC64[(n >> 126) & 0x3]]
    for k in range(21):
        chars.append(IFC64[(n >> (120 - 6 * k)) & 0x3F])
    return "".join(chars)


def _s(text) -> str:
    """A STEP string: apostrophes doubled, backslashes escaped, non-ASCII as \\X2\\ hex."""
    out = []
    for ch in str(text):
        if ch == "'":
            out.append("''")
        elif ch == "\\":
            out.append("\\\\")
        elif ord(ch) < 32 or ord(ch) > 126:
            out.append(f"\\X2\\{ord(ch):04X}\\X0\\" if ord(ch) <= 0xFFFF else "?")
        else:
            out.append(ch)
    return "'" + "".join(out) + "'"


def _r(x) -> str:
    v = float(x)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError("coordinates and sizes must be finite numbers")
    t = repr(v)
    return t if ("." in t or "e" in t or "E" in t) else t + "."


class _W:
    def __init__(self):
        self.lines, self.n = [], 0

    def add(self, text: str) -> str:
        self.n += 1
        self.lines.append(f"#{self.n}={text};")
        return f"#{self.n}"


def build_ifc(spec: dict) -> tuple[bytes, dict]:
    """spec: {project, site?, building?, units: 'm'|'mm', author?, organization?,
    storeys: [{name, elevation, elements: [{kind, name, x, y, z?, length, width, height, rotation_deg?,
    direction?: 'z'|'x'}]}]}. Lengths in the declared unit. Rotation is about the vertical axis.
    For kind 'beam' the extrusion runs along the local x axis (direction 'x'); for the others along z."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    unit = spec.get("units", "m")
    if unit not in ("m", "mm"):
        raise ValueError("units must be 'm' or 'mm'")
    storeys = spec.get("storeys")
    if not isinstance(storeys, list) or not storeys:
        raise ValueError("give at least one storey with its elements")
    project = str(spec.get("project") or "Project")
    w = _W()
    seed = project + "|"
    person = w.add(f"IFCPERSON($,{_s(spec.get('author') or 'HORUS')},$,$,$,$,$,$)")
    org = w.add(f"IFCORGANIZATION($,{_s(spec.get('organization') or 'HORUS')},$,$,$)")
    pando = w.add(f"IFCPERSONANDORGANIZATION({person},{org},$)")
    app = w.add(f"IFCAPPLICATION({org},'1.0','HORUS ANUBIS','HORUS')")
    owner = w.add(f"IFCOWNERHISTORY({pando},{app},$,.ADDED.,$,$,$,0)")
    origin = w.add("IFCCARTESIANPOINT((0.,0.,0.))")
    zdir = w.add("IFCDIRECTION((0.,0.,1.))")
    xdir = w.add("IFCDIRECTION((1.,0.,0.))")
    world = w.add(f"IFCAXIS2PLACEMENT3D({origin},{zdir},{xdir})")
    ctx = w.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{world},$)")
    body = w.add(f"IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,{ctx},$,.MODEL_VIEW.,$)")
    prefix = ".MILLI." if unit == "mm" else "$"
    u_len = w.add(f"IFCSIUNIT(*,.LENGTHUNIT.,{prefix},.METRE.)")
    u_area = w.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u_vol = w.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    u_ang = w.add("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")
    units = w.add(f"IFCUNITASSIGNMENT(({u_len},{u_area},{u_vol},{u_ang}))")
    proj = w.add(f"IFCPROJECT('{guid(seed + 'project')}',{owner},{_s(project)},$,$,$,$,({ctx}),{units})")
    site_pl = w.add(f"IFCLOCALPLACEMENT($,{world})")
    site = w.add(f"IFCSITE('{guid(seed + 'site')}',{owner},{_s(spec.get('site') or 'Site')},$,$,{site_pl},$,$,"
                 ".ELEMENT.,$,$,$,$,$)")
    bld_pl = w.add(f"IFCLOCALPLACEMENT({site_pl},{world})")
    bld = w.add(f"IFCBUILDING('{guid(seed + 'building')}',{owner},{_s(spec.get('building') or 'Building')},$,$,"
                f"{bld_pl},$,$,.ELEMENT.,$,$,$)")
    w.add(f"IFCRELAGGREGATES('{guid(seed + 'agg-project')}',{owner},$,$,{proj},({site}))")
    w.add(f"IFCRELAGGREGATES('{guid(seed + 'agg-site')}',{owner},$,$,{site},({bld}))")
    storey_ids, counts, problems = [], {}, []
    for si, st in enumerate(storeys):
        if not isinstance(st, dict):
            raise ValueError(f"storey {si + 1} must be an object")
        sname = str(st.get("name") or f"Level {si + 1}")
        elev = float(st.get("elevation") or 0.0)
        p = w.add(f"IFCCARTESIANPOINT((0.,0.,{_r(elev)}))")
        sp = w.add(f"IFCLOCALPLACEMENT({bld_pl},{w.add(f'IFCAXIS2PLACEMENT3D({p},{zdir},{xdir})')})")
        sid = w.add(f"IFCBUILDINGSTOREY('{guid(seed + 'storey' + str(si))}',{owner},{_s(sname)},$,$,{sp},$,$,"
                    f".ELEMENT.,{_r(elev)})")
        storey_ids.append(sid)
        contained = []
        for ei, el in enumerate(st.get("elements") or []):
            where = f"storey {sname!r} element {ei + 1}"
            if not isinstance(el, dict):
                raise ValueError(f"{where} must be an object")
            entity = KINDS.get(str(el.get("kind", "")).lower())
            if entity is None:
                raise ValueError(f"{where}: kind must be one of {sorted(KINDS)}")
            dims = {k: float(el.get(k, 0) or 0) for k in ("length", "width", "height")}
            bad = [k for k, v in dims.items() if not v > 0]
            if bad:
                raise ValueError(f"{where}: {', '.join(bad)} must be positive")
            x, y, z = (float(el.get(k, 0) or 0) for k in ("x", "y", "z"))
            rot = float(el.get("rotation_deg", 0) or 0)
            c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            along_x = str(el.get("direction") or ("x" if entity == "IFCBEAM" else "z")).lower() == "x"
            pt = w.add(f"IFCCARTESIANPOINT(({_r(x)},{_r(y)},{_r(z)}))")
            ref = w.add(f"IFCDIRECTION(({_r(round(c, 12))},{_r(round(s, 12))},0.))")
            pl = w.add(f"IFCLOCALPLACEMENT({sp},{w.add(f'IFCAXIS2PLACEMENT3D({pt},{zdir},{ref})')})")
            if along_x:  # profile in the local y-z plane, extruded along x by the length
                prof_pl = w.add(f"IFCAXIS2PLACEMENT2D({w.add('IFCCARTESIANPOINT((0.,0.))')},$)")
                prof = w.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,{prof_pl},{_r(dims['width'])},{_r(dims['height'])})")
                mid = w.add(f"IFCCARTESIANPOINT((0.,0.,{_r(dims['height'] / 2)}))")
                pos = w.add(f"IFCAXIS2PLACEMENT3D({mid},{xdir},{w.add('IFCDIRECTION((0.,1.,0.))')})")
                depth = dims["length"]
            else:  # profile in plan (length x width), extruded up by the height
                cpt = w.add(f"IFCCARTESIANPOINT(({_r(dims['length'] / 2)},{_r(dims['width'] / 2)}))")
                prof_pl = w.add(f"IFCAXIS2PLACEMENT2D({cpt},$)")
                prof = w.add(f"IFCRECTANGLEPROFILEDEF(.AREA.,$,{prof_pl},{_r(dims['length'])},{_r(dims['width'])})")
                pos = w.add(f"IFCAXIS2PLACEMENT3D({origin},$,$)")
                depth = dims["height"]
            solid = w.add(f"IFCEXTRUDEDAREASOLID({prof},{pos},{zdir},{_r(depth)})")
            shape = w.add(f"IFCSHAPEREPRESENTATION({body},'Body','SweptSolid',({solid}))")
            pds = w.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({shape}))")
            name = str(el.get("name") or f"{entity[3:].title()} {ei + 1}")
            gid = guid(f"{seed}{si}|{ei}|{entity}|{name}")
            eid = w.add(f"{entity}('{gid}',{owner},{_s(name)},$,$,{pl},{pds},$,.{PREDEFINED[entity]}.)")
            contained.append(eid)
            counts[entity] = counts.get(entity, 0) + 1
        if contained:
            w.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{guid(seed + 'contain' + str(si))}',{owner},$,$,"
                  f"({','.join(contained)}),{sid})")
    w.add(f"IFCRELAGGREGATES('{guid(seed + 'agg-building')}',{owner},$,$,{bld},({','.join(storey_ids)}))")
    head = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [DesignTransferView]'),'2;1');\n"
            f"FILE_NAME({_s(project + '.ifc')},'2026-01-01T00:00:00',({_s(spec.get('author') or 'HORUS')}),"
            f"({_s(spec.get('organization') or 'HORUS')}),'HORUS ANUBIS','HORUS ANUBIS','');\n"
            "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n")
    text = head + "\n".join(w.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n"
    data = text.encode("ascii")
    report = validate_ifc(data)
    report["elements_written"] = counts
    report["problems_in_spec"] = problems
    return data, report


# ---------------------------------------------------------------- validation

INSTANCE = re.compile(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\((.*)\)\s*;\s*$", re.S)


def _split_records(data: str):
    """Yields DATA records (text up to each ';' outside strings), with comments removed."""
    buf, in_str, i, n = [], False, 0, len(data)
    while i < n:
        ch = data[i]
        if in_str:
            buf.append(ch)
            if ch == "'":
                if i + 1 < n and data[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_str = False
        elif ch == "'":
            in_str = True
            buf.append(ch)
        elif ch == "/" and data[i:i + 2] == "/*":
            end = data.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        elif ch == ";":
            yield "".join(buf).strip() + ";"
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        yield "".join(buf).strip()


def _args(body: str) -> list:
    """Top-level arguments of an instance (strings kept as text)."""
    out, depth, cur, in_str, i = [], 0, [], False, 0
    while i < len(body):
        ch = body[i]
        if in_str:
            cur.append(ch)
            if ch == "'":
                if i + 1 < len(body) and body[i + 1] == "'":
                    cur.append("'")
                    i += 2
                    continue
                in_str = False
        elif ch == "'":
            in_str = True
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur).strip())
    return out


def _refs(text: str) -> list:
    return [int(x) for x in re.findall(r"#(\d+)", re.sub(r"'(?:[^']|'')*'", "''", text))]


def validate_ifc(data: bytes) -> dict:
    findings, status = [], "PASS"

    def fail(msg):
        nonlocal status
        status = "FAIL"
        findings.append(msg)

    def warn(msg):
        nonlocal status
        if status == "PASS":
            status = "UNKNOWN"
        findings.append(msg)

    if len(data) > MAX_BYTES:
        return {"status": "UNKNOWN", "findings": [f"file over {MAX_BYTES} bytes; not inspected"]}
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    if not text.lstrip().startswith("ISO-10303-21;"):
        fail("missing ISO-10303-21 header")
    if "END-ISO-10303-21;" not in text[-200:]:
        fail("missing END-ISO-10303-21 trailer (file cut short?)")
    m = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", text)
    schema = m.group(1).upper() if m else None
    if not schema:
        fail("FILE_SCHEMA missing")
    elif not schema.startswith(("IFC2X3", "IFC4")):
        warn(f"unexpected schema {schema}")
    d0 = text.find("DATA;")
    if d0 < 0:
        fail("DATA section missing")
        return {"status": status, "schema": schema, "findings": findings}
    end = text.find("ENDSEC;", d0)
    inst, types, dup = {}, {}, []
    for rec in _split_records(text[d0 + 5:end if end > 0 else len(text)]):
        mm = INSTANCE.match(rec)
        if not mm:
            if rec.strip(" ;"):
                fail(f"unreadable record: {rec[:80]!r}")
            continue
        n, typ, body = int(mm.group(1)), mm.group(2).upper(), mm.group(3)
        if n in inst:
            dup.append(n)
        inst[n] = (typ, body)
        types[typ] = types.get(typ, 0) + 1
    if dup:
        fail(f"duplicate instance ids: {dup[:10]}")
    missing = sorted({r for _, (_, b) in inst.items() for r in _refs(b) if r not in inst})
    if missing:
        fail(f"references to missing instances: {['#%d' % x for x in missing[:10]]}")
    gids, bad_gid = {}, []
    rooted = {t for t in types if t.startswith("IFC") and (t in ELEMENT_TYPES or t.startswith(
        ("IFCREL", "IFCPROJECT", "IFCSITE", "IFCBUILDING", "IFCSPACE")))}
    for n, (typ, body) in inst.items():
        if typ in rooted:
            a = _args(body)
            g = a[0].strip("'") if a and a[0].startswith("'") else None
            if g is None or len(g) != 22 or any(ch not in IFC64 for ch in g) or g[0] not in "0123":
                bad_gid.append(f"#{n}")
            elif g in gids:
                fail(f"GlobalId {g} used by #{gids[g]} and #{n}")
            else:
                gids[g] = n
    if bad_gid:
        fail(f"malformed GlobalId at {bad_gid[:10]}")
    projects = types.get("IFCPROJECT", 0)
    if projects != 1:
        fail(f"{projects} IfcProject instances (exactly one is required)")
    if projects == 1:
        pbody = next(b for t, b in inst.values() if t == "IFCPROJECT")
        pa = _args(pbody)
        if len(pa) < 9 or pa[8] in ("$", ""):
            warn("IfcProject has no units assigned")
    contained = set()
    for typ, body in inst.values():
        if typ == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
            a = _args(body)
            if len(a) >= 5:
                contained |= set(_refs(a[4]))
        elif typ == "IFCRELAGGREGATES":
            a = _args(body)
            if len(a) >= 6:
                contained |= set(_refs(a[5]))
    loose = [f"#{n}" for n, (t, _) in inst.items() if t in ELEMENT_TYPES and n not in contained]
    if loose:
        warn(f"{len(loose)} element(s) not contained in any storey/space: {loose[:10]}")
    for n, (typ, body) in inst.items():
        if typ == "IFCEXTRUDEDAREASOLID":
            a = _args(body)
            try:
                if float(a[3]) <= 0:
                    fail(f"#{n}: extrusion depth must be positive")
            except (IndexError, ValueError):
                pass
        elif typ == "IFCRECTANGLEPROFILEDEF":
            a = _args(body)
            try:
                if float(a[3]) <= 0 or float(a[4]) <= 0:
                    fail(f"#{n}: rectangle profile sizes must be positive")
            except (IndexError, ValueError):
                pass
    elements = {t: c for t, c in types.items() if t in ELEMENT_TYPES}
    if not elements:
        warn("no building elements in the model")
    return {"status": status, "schema": schema, "instances": len(inst), "elements": elements,
            "storeys": types.get("IFCBUILDINGSTOREY", 0), "findings": findings[:30]}
