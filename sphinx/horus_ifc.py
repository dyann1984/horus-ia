"""Writes IFC4 models as STEP text with the standard library only. HORUS puts this file beside the worker's scripts.

    import horus_ifc
    m = horus_ifc.Model("project name", site="site name")
    b = m.add("IfcBuilding", "B1", m.site, footprint=[(0, 0), (40, 0), (40, 20), (0, 20)], z=0, height=9, storeys=[0, 4.5])
    m.pset(b, "SetName", {"Text": "a", "Count": 2, "Area": 1600.0})
    m.save("model.ifc")

It takes care of ids, GlobalIds, attribute counts, types, string escapes and relations. What to model is up to the caller.
"""
import os
import uuid

COUNTS = {}  # attributes of each IfcProduct class; filled in by HORUS from the IFC4 schema
SPATIAL = ("IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE")
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def guid():
    n, out = uuid.uuid4().int, ""
    for _ in range(22):
        n, k = divmod(n, 64)
        out = CHARS[k] + out
    return out


def text(value):
    """A STEP string: apostrophes and backslashes doubled, other alphabets encoded."""
    out = ""
    for c in str(value):
        if c in "'\\":
            out += c * 2
        elif " " <= c <= "~":
            out += c
        else:
            out += "\\X2\\" + c.encode("utf-16-be").hex().upper() + "\\X0\\"
    return "'" + out + "'"


def real(value):
    out = repr(float(value))
    if out in ("inf", "-inf", "nan"):
        raise ValueError("not a finite number: " + out)
    if "e" in out:
        head, tail = out.split("e")
        return (head if "." in head else head + ".") + "E" + tail
    return out


def typed(value):
    """A Python value as an IFC property value."""
    if isinstance(value, bool):
        return "IFCBOOLEAN(.%s.)" % ("T" if value else "F")
    if isinstance(value, int):
        return "IFCINTEGER(%d)" % value
    if isinstance(value, float):
        return "IFCREAL(%s)" % real(value)
    if isinstance(value, str):
        return ("IFCLABEL(%s)" if len(value) <= 255 else "IFCTEXT(%s)") % text(value)
    raise TypeError("a property is a text, int, float or bool; write lists and dicts with json.dumps")


def area(points):
    """Area of a closed polygon given by its corners."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, list(points[1:]) + [points[0]]))) / 2.0


class Item(int):
    """The id of an object in the file; its name can be changed afterwards: b.Name = "B2"."""

    def __new__(cls, number, model, name):
        item = int.__new__(cls, number)
        item.__dict__.update(model=model, name=name)
        return item

    @property
    def Name(self):
        return self.name

    @Name.setter
    def Name(self, value):
        line = self.model.lines[self - 1]
        old = ",$,%s," % text(self.name)
        self.model.lines[self - 1] = line.replace(old, ",$,%s," % text(value), 1)
        self.name = self.model.names[int(self)] = str(value)


FLAT = 0.3  # thickness of the solid that stands for something flat at ground level


class Model(object):
    def __init__(self, project, site="Site"):
        self.lines, self.names, self.children, self.contents = [], {}, {}, {}
        metre = self._put("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
        units = self._put("IFCUNITASSIGNMENT((#%d,#%d,#%d))" % (metre, self._put("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)"),
                                                            self._put("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")))
        self.up = self._put("IFCDIRECTION((0.,0.,1.))")
        self.east = self._put("IFCDIRECTION((1.,0.,0.))")
        world = self._put("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#%d,$)" % self._place(0, 0, 0))
        self.body = self._put("IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#%d,$,.MODEL_VIEW.,$)" % world)
        self.project = self._put("IFCPROJECT('%s',$,%s,$,$,$,$,(#%d),#%d)" % (guid(), text(project), world, units))
        self.site = self.add("IfcSite", site, self.project)

    def _put(self, record):
        self.lines.append(record)
        return len(self.lines)

    def _place(self, x, y, z):
        return self._put("IFCAXIS2PLACEMENT3D(#%d,#%d,#%d)" % (
            self._put("IFCCARTESIANPOINT((%s,%s,%s))" % (real(x), real(y), real(z))), self.up, self.east))

    def _solid(self, footprint, z, height):
        points = [(float(p[0]), float(p[1])) for p in footprint]
        if len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(points) < 3 or area(points) <= 0:
            raise ValueError("a footprint needs at least 3 corners and an area")
        if height is None or height < 0:
            raise ValueError("height is the thickness of the solid from z upwards: give 0 or more")
        if height == 0:  # flat at level z: a thin solid whose top is z
            z, height = z - FLAT, FLAT
        ids = [self._put("IFCCARTESIANPOINT((%s,%s))" % (real(x), real(y))) for x, y in points]
        line = self._put("IFCPOLYLINE((%s))" % ",".join("#%d" % i for i in ids + ids[:1]))
        profile = self._put("IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#%d)" % line)
        solid = self._put("IFCEXTRUDEDAREASOLID(#%d,#%d,#%d,%s)" % (profile, self._place(0, 0, z), self.up, real(height)))
        shape = self._put("IFCSHAPEREPRESENTATION(#%d,'Body','SweptSolid',(#%d))" % (self.body, solid))
        return self._put("IFCPRODUCTDEFINITIONSHAPE($,$,(#%d))" % shape)

    def add(self, kind, name, parent, footprint=None, z=0.0, height=None, storeys=(), elevation=None):
        """Adds an object under `parent` and returns its id. Coordinates are metres in the site's axes.

        footprint: corners (x, y); the solid goes from z up to z + height (height 0: a thin solid just below z). storeys: floor elevations, one IfcBuildingStorey each.
        """
        kind = kind.upper()
        if kind not in COUNTS:
            raise ValueError("%s is not an IfcProduct class of IFC4 that can be placed" % kind)
        shape = self._solid(footprint, z, height) if footprint else None
        args = ["'%s'" % guid(), "$", text(name)] + ["$"] * (COUNTS[kind] - 3)
        if shape:
            args[6] = "#%d" % shape
        if kind == "IFCBUILDINGSTOREY" and elevation is not None:
            args[9] = real(elevation)
        new = Item(self._put("%s(%s)" % (kind, ",".join(args))), self, name)
        self.names[int(new)] = name
        inside = kind not in SPATIAL and parent != self.project
        (self.contents if inside else self.children).setdefault(parent, []).append(new)
        for n, level in enumerate(storeys):
            self.add("IfcBuildingStorey", "%s_S%d" % (name, n + 1), new, elevation=level)
        return new

    def pset(self, target, name, values):
        """Attaches a property set to an object. Values: text, int, float or bool (JSON goes in as json.dumps(...))."""
        props = [self._put("IFCPROPERTYSINGLEVALUE(%s,$,%s,$)" % (text(k), typed(v))) for k, v in values.items()]
        if not props:
            raise ValueError("a property set needs at least one property")
        owner = self._put("IFCPROPERTYSET('%s',$,%s,$,(%s))" % (guid(), text(name), ",".join("#%d" % p for p in props)))
        self._put("IFCRELDEFINESBYPROPERTIES('%s',$,$,$,(#%d),#%d)" % (guid(), target, owner))

    def save(self, path):
        records = list(self.lines)
        for kind, groups in (("IFCRELAGGREGATES('%s',$,$,$,#%d,(%s))", self.children),
                             ("IFCRELCONTAINEDINSPATIALSTRUCTURE('%s',$,$,$,(%s),#%d)", self.contents)):
            for parent, items in groups.items():
                listed = ",".join("#%d" % i for i in items)
                records.append(kind % ((guid(), parent, listed) if "AGGREGATES" in kind else (guid(), listed, parent)))
        data = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition[DesignTransferView]'),'2;1');\n"
                "FILE_NAME(%s,'2000-01-01T00:00:00',(''),(''),'HORUS','HORUS','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
                % text(os.path.basename(path)) + "".join("#%d=%s;\n" % (n + 1, r) for n, r in enumerate(records))
                + "ENDSEC;\nEND-ISO-10303-21;\n")
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with open(path, "w", newline="\n") as f:
            f.write(data)
        try:  # a second copy, so that a later step of the same script cannot lose the model
            kept = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kept")
            if not os.path.isdir(kept):
                os.makedirs(kept)
            with open(os.path.join(kept, os.path.basename(path)), "w", newline="\n") as f:
                f.write(data)
        except (OSError, IOError):
            pass
        names = ", ".join(self.names.values()).encode("ascii", "replace").decode()
        print("%s: %d bytes, %d entities; %s" % (path, len(data), len(records), names))
