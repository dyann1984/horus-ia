"""What a task that orders an IFC file gets: the writer `horus_ifc` beside its scripts, and its own examples as reference.

A language model that types STEP records by hand gets attribute counts, types and escapes wrong (runs 4 and 7). The writer
takes that part over; the design stays with the model. No rule here knows a task.
"""
from __future__ import annotations

import pathlib
import posixpath
import re

import taskbridge
from horus_tools import SCRIPT_DIR
from ptah import ifc

EXAMPLE = re.compile(r"example|sample|template|ejemplo|plantilla|muestra", re.I)
KEPT = f"{SCRIPT_DIR}/kept"  # where horus_ifc leaves its second copy
SETUP = f"export PYTHONPATH={SCRIPT_DIR}\n"
MAX_REFERENCES, REFERENCE_BYTES = 3, 1_000_000
NOTE = '''

## Writing the IFC file
Do not type STEP records by hand. In Python (also from bash) `import horus_ifc` works; it writes valid IFC4 (metres, site axes):
```
m = horus_ifc.Model("project", site="site name")
b = m.add("IfcBuilding", "B1", m.site, footprint=[(x, y), ...], z=0, height=9, storeys=[0, 4.5])  # solid from z to z+height
# height=0: something flat at ground level, drawn as a thin solid below z
m.pset(b, "SetName", {"Text": "a", "Count": 1, "Area": 800.0})  # keep text, int and float apart; JSON as json.dumps(...)
m.pset(m.site, "OtherSet", {"key": "text"})
m.save(path)
```
Compute every position in the script, check it there against the task's rules, and build ALL objects of the task in one script. HORUS opens the \
file after each script and names what is wrong.'''


async def references(session, known, required) -> tuple:
    """((name, bytes), ...) of the example IFC files among the task's inputs; the deliverable itself is never one."""
    ours = {posixpath.normpath(i.name).lstrip("./") for i in required}
    out = []
    for path in known:
        clean = posixpath.normpath(path).lstrip("./")
        if not clean.lower().endswith(".ifc") or not EXAMPLE.search(clean) or any(clean == o or clean.endswith("/" + o) for o in ours):
            continue
        try:
            data = await session.read_file(path if path.startswith("/") else posixpath.join(session.workdir, clean))
        except taskbridge.Cancelled:
            raise
        except taskbridge.TaskError:
            continue
        if len(data) <= REFERENCE_BYTES and not ifc.Model(data).errors:
            out.append((posixpath.basename(clean), data))
        if len(out) == MAX_REFERENCES:
            break
    return tuple(out)


def source() -> str:
    """The writer with the attribute count of every class that can be placed."""
    table = ifc.schema()["entities"]
    counts = {n: len(ifc.attributes(n)) for n in sorted(table) if ifc.is_a(n, "IFCPRODUCT") and not table[n][1]}
    code = (pathlib.Path(__file__).parent / "horus_ifc.py").read_text(encoding="utf-8")
    return code.replace("COUNTS = {}", f"COUNTS = {counts}", 1)


async def offer(session) -> str:
    """Puts the writer into the task container; returns the text for the worker, or '' when that failed."""
    try:
        await session.write_file(f"{SCRIPT_DIR}/horus_ifc.py", source())
    except taskbridge.Cancelled:
        raise
    except taskbridge.TaskError:
        return ""
    return NOTE
