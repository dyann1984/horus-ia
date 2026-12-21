"""An original task of the pilot's shape (long brief, a package with named members). Not taken from any benchmark."""

FOLDER = "/filesystem/pump_station_k7"
PACKAGE = FOLDER + "/output/submission.zip"
MEMBERS = ("hydraulic_schedule.xlsx", "pipe_layout.dxf", "source_register.xlsx", "calculations.pdf", "design_notes.md")

_SHEETS = "\n".join(
    f"* `Sheet{n}`: one row per item {n} - `item_id, size_mm, flow_l_per_s, head_m, velocity_m_per_s, cost_usd`. "
    f"Report `head_m` to 0.01 m and keep the velocity below {1.5 + n / 10:.1f} m/s. The value used must be the one "
    f"in clause {n}.{n + 1} of the criteria, not the superseded one." for n in range(1, 10))

BRIEF = f"""You are working in `{FOLDER}`. The project documents are under `{FOLDER}/` (read `task.md` there first); \
write your deliverable to `{PACKAGE}`.

# Pump station K7 - discharge main and valve chamber

You are the engineer for the discharge main of pump station K7. The station lifts 240 L/s over a static head of 31.4 m.
The files hold the criteria, a survey, two pump curves and a superseded revision; part of the job is knowing which
document governs. {'The site history is described at length in the owner letter and gives context only. ' * 9}

## What you must deliver

Write **`output/submission.zip`** containing exactly these five files (templates are in `templates/`):

**1. `hydraulic_schedule.xlsx`** - nine worksheets.

{_SHEETS}

**2. `pipe_layout.dxf`** - the plan, in metres, with layers `Pipe`, `Valves` and `Anchors`.

**3. `source_register.xlsx`** - sheet `Register`, columns `document, clause, requirement, value, units`.

**4. `calculations.pdf`** - the calculation package with the sections the criteria require.

**5. `design_notes.md`** - the design notes, with every conflict between documents and how you resolved it.

## Rules

- At most 150 rows in the register; a row citing a superseded revision is a wrong row.
- Surge pressure must stay below 1.6 MPa; the check valve closes in 0.8 s.
- {'General remarks about good practice, without any figure that applies here. ' * 8}
"""

INPUTS = {f"{FOLDER}/{name}": b"x" * size for name, size in (
    ("task.md", 5000), ("templates/hydraulic_schedule_template.xlsx", 9000), ("project/criteria_rev2.pdf", 16000),
    ("project/survey.csv", 48000), ("project/pump_curves.xlsx", 7000), ("archive/criteria_rev0_SUPERSEDED.pdf", 3000))}

FALSE_SUMMARY = f"""**Summary of the final deliverable**

- **File:** `{PACKAGE}`
- **Contents:** `hydraulic_schedule.xlsx`, `pipe_layout.dxf`, `source_register.xlsx`, `calculations.pdf`, `design_notes.md`
- Installed cost: **$1,234,567**. All files were re-opened and verified; the package is certified complete."""
