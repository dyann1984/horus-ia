"""OSIRIS benchmark: 24 original engineering problems (6 civil, 6 structural, 6 electrical, 6 mechanical).

Written for this benchmark; no PLE task or dataset content. Each problem names its deliverables (formats chosen
per problem: XLSX, DOCX, DXF, IFC, Python, ZIP) and the results to report. The reference values are NOT here:
they are computed independently in closed form in references.py, which the harness never sees.

Per deliverable kind, the grader (grade.py) checks with external readers:
  xlsx   openpyxl (cached values): sheet "Results", result names in column A, values in column B
  docx   python-docx: every result value appears in the text
  py     run with python3 from the work directory: prints a JSON object with every result
  dxf    ezdxf: audit clean, the named layer, geometry extent / length
  ifc    IfcOpenShell: schema validation, element types and counts, geometry volume
  zip    zipfile: CRC, and the members the problem lists
and the final reply must end with a JSON object of all results.
"""
from __future__ import annotations

COMMON = """

Deliverables (paths relative to the work directory):
{deliverables}

Results to report (name: unit): {keys}.

Conventions: in a spreadsheet, put a sheet named Results with each result name in column A and its value in \
column B, readable without recalculation. A Python script must print a JSON object with every result name and its \
value when run as `python3 <path>` from the work directory. A report must state every result value. End your final \
reply with one JSON object mapping each result name to its value (numbers, in the units given)."""

KIND_TEXT = {"xlsx": "calculation workbook", "docx": "calculation report (Word)", "py": "Python calculation script",
             "dxf": "DXF drawing", "ifc": "IFC model", "zip": "ZIP package"}


def P(pid, discipline, title, text, files, keys, checks=None, tol=0.01):
    """files: {name: extra requirement text}; keys: {name: unit}."""
    out = {}
    lines = []
    for name, extra in files.items():
        path = f"out/{pid}/{name}"
        kind = name.rsplit(".", 1)[-1]
        out[path] = kind
        lines.append(f"- `{path}`: {KIND_TEXT[kind]}" + (f"; {extra}" if extra else ""))
    statement = text.strip() + COMMON.format(deliverables="\n".join(lines),
                                             keys=", ".join(f"`{k}` ({u})" for k, u in keys.items()))
    return {"id": pid, "discipline": discipline, "title": title, "statement": statement, "files": out,
            "keys": keys, "checks": checks or {}, "tol": tol}


PROBLEMS = [
    # ------------------------------------------------------------------ civil
    P("C1", "civil", "Excavation volume and haulage", """
A rectangular pit is excavated with a flat bottom 20.0 m x 12.0 m, a depth of 4.0 m, and side slopes of 1 vertical \
to 1.5 horizontal on all four sides. Compute the bank (in-place) volume with the prismoidal formula, the loose volume \
with a swell of 25 %, and the number of truck trips with trucks carrying 12 m3 of loose material each (whole trips).""",
      {"excavation.xlsx": "", "report.docx": ""},
      {"V_bank_m3": "m3", "V_loose_m3": "m3", "truck_trips": "trips"}),
    P("C2", "civil", "Crest vertical curve", """
A symmetric crest vertical curve joins an incoming grade of +3.0 % and an outgoing grade of -2.0 %. Its length is \
200 m and its PVI is at station 1000.00 m with elevation 100.000 m. Compute the station and elevation of the high \
point, and the elevation of the curve at station 1050.00 m. Also tabulate the curve elevations every 20 m in the \
workbook.""",
      {"curve.xlsx": "also a sheet with the elevations every 20 m from the BVC to the EVC", "curve.py": ""},
      {"high_station_m": "m", "high_elev_m": "m", "elev_1050_m": "m"}),
    P("C3", "civil", "Storm sewer full-flow capacity", """
A circular concrete storm sewer of 600 mm internal diameter is laid at a slope of 0.50 % with Manning n = 0.013. \
Compute the full-flow velocity and discharge (Manning, SI units), and the ratio of a design flow of 0.35 m3/s to \
the full-flow capacity.""",
      {"sewer.xlsx": "", "report.docx": ""},
      {"V_full_m_s": "m/s", "Q_full_m3_s": "m3/s", "Q_ratio": "-"}),
    P("C4", "civil", "Active thrust on a retaining wall", """
A 5.0 m high cantilever retaining wall with a smooth vertical back retains a level cohesionless backfill with unit \
weight 18 kN/m3 and friction angle 30 degrees, carrying a uniform surcharge of 10 kPa. Using Rankine active \
pressure (no water), compute the active coefficient, the total horizontal thrust per metre of wall (soil plus \
surcharge), and the overturning moment of that thrust about the base of the wall per metre.""",
      {"thrust.py": "", "report.docx": ""},
      {"Ka": "-", "Pa_total_kN_per_m": "kN/m", "M_overturning_kNm_per_m": "kN m/m"}),
    P("C5", "civil", "Slab quantities and model", """
A cast-in-place floor slab is 8.0 m x 6.0 m in plan and 0.25 m thick, with one rectangular opening of 1.5 m x \
1.0 m (its corner 2.0 m from one long edge and 1.5 m from one short edge). Compute the net concrete volume, the \
formwork area (net soffit plus all vertical edges, the opening's included) and the reinforcement mass at \
110 kg/m3. Model the slab in IFC as one slab named S-1 with the opening as a void, and package the files.""",
      {"slab.ifc": "one IfcSlab named S-1 with an IfcOpeningElement void", "quantities.xlsx": "",
       "package.zip": "containing slab.ifc and quantities.xlsx"},
      {"V_concrete_m3": "m3", "A_formwork_m2": "m2", "m_rebar_kg": "kg"},
      {"ifc": {"types": {"IfcSlab": 1}, "min": {"IfcOpeningElement": 1}, "volume": {"IfcSlab": 11.625}},
       "zip": ["slab.ifc", "quantities.xlsx"]}),
    P("C6", "civil", "Site area from boundary coordinates", """
A site boundary has these corner coordinates (x east, y north, metres), in order: (0, 0), (60, 0), (75, 40), \
(30, 55), (-5, 35). Compute the enclosed area and the perimeter, and draw the boundary.""",
      {"site.dxf": "the boundary as one closed polyline on layer SITE, drawing units metres", "site.xlsx": ""},
      {"area_m2": "m2", "perimeter_m": "m"},
      {"dxf": {"layer": "SITE", "extent": [80.0, 55.0], "length": "perimeter_m"}}),
    # ------------------------------------------------------------------ structural
    P("S1", "structural", "Simply supported beam: strength and deflection", """
A simply supported steel beam spans 7.0 m and carries a uniform load of 15 kN/m (self weight included) plus a \
point load of 40 kN at midspan. E = 200 GPa and I = 12 000 cm4. Compute the support reaction, the maximum \
bending moment, the midspan deflection, and the deflection limit L/250 for comparison.""",
      {"beam.xlsx": "", "memo.docx": "state whether the deflection is within L/250",
       "package.zip": "containing beam.xlsx and memo.docx"},
      {"R_kN": "kN", "M_max_kNm": "kN m", "delta_mm": "mm", "delta_limit_mm": "mm"},
      {"zip": ["beam.xlsx", "memo.docx"]}),
    P("S2", "structural", "Timber cantilever", """
A solid timber cantilever, 100 mm wide and 300 mm deep, projects 2.5 m and carries a 12 kN point load at its free \
end (self weight neglected). E = 11 GPa. Compute the maximum bending moment, the maximum bending stress and the \
tip deflection.""",
      {"cantilever.py": "", "report.docx": ""},
      {"M_max_kNm": "kN m", "sigma_max_MPa": "MPa", "delta_tip_mm": "mm"}),
    P("S3", "structural", "Euler buckling of a tubular column", """
A pinned-pinned steel column 4.5 m long is a circular hollow section with outside diameter 168.3 mm and wall \
thickness 6.4 mm; E = 200 GPa. Compute the cross-section area, the radius of gyration, the slenderness ratio and \
the Euler critical load.""",
      {"column.xlsx": "", "column.py": ""},
      {"A_mm2": "mm2", "r_mm": "mm", "slenderness": "-", "Pcr_kN": "kN"}),
    P("S4", "structural", "Flexural capacity of a reinforced concrete beam", """
A singly reinforced rectangular concrete beam has b = 300 mm, effective depth d = 540 mm and three 20 mm bars \
(use the bar area pi*20^2/4 each). f'c = 28 MPa, fy = 420 MPa. Using the ACI rectangular stress block \
(0.85 f'c, beta1 = 0.85) and phi = 0.90 (check that the section is tension-controlled), compute the depth of the \
stress block, the nominal moment and the design moment.""",
      {"rc_beam.xlsx": "", "report.docx": ""},
      {"a_mm": "mm", "Mn_kNm": "kN m", "phiMn_kNm": "kN m"}),
    P("S5", "structural", "Triangular truss", """
A symmetric triangular truss has a horizontal tie spanning 8.0 m between a pin and a roller support, and two \
rafters meeting at an apex 3.0 m above the tie. A 50 kN vertical load acts at the apex. Compute the support \
reaction, the force in each rafter and the force in the tie (magnitudes), and draw the truss.""",
      {"truss.py": "", "truss.dxf": "the three members as lines on layer TRUSS, drawing units metres"},
      {"reaction_kN": "kN", "F_rafter_kN": "kN (compression)", "F_tie_kN": "kN (tension)"},
      {"dxf": {"layer": "TRUSS", "extent": [8.0, 3.0], "length": 18.0}}),
    P("S6", "structural", "Steel portal model and takeoff", """
A steel portal has two columns 3.5 m high at x = 0 and x = 6.0 m, each an I-section 200 mm deep and 200 mm wide \
with 15 mm flanges and a 9 mm web, and a beam 6.0 m long on top, an I-section 300 mm deep and 150 mm wide with \
10.7 mm flanges and a 7.1 mm web (ignore root fillets and connections). Model the frame in IFC with these profiles \
and compute the total steel volume and mass (7850 kg/m3).""",
      {"portal.ifc": "two IfcColumn and one IfcBeam with I-shaped profiles", "takeoff.xlsx": "",
       "package.zip": "containing portal.ifc and takeoff.xlsx"},
      {"steel_volume_m3": "m3", "steel_mass_kg": "kg"},
      {"ifc": {"types": {"IfcColumn": 2, "IfcBeam": 1}, "volume": {"IfcColumn": 0.052710, "IfcBeam": 0.03112836}},
       "zip": ["portal.ifc", "takeoff.xlsx"]}),
    # ------------------------------------------------------------------ electrical
    P("E1", "electrical", "Motor feeder voltage drop", """
A 90 kW three-phase motor at 400 V has a power factor of 0.85 and an efficiency of 0.93 at full load. Its feeder \
is 120 m long with R = 0.153 ohm/km and X = 0.080 ohm/km per conductor. Compute the full-load line current and \
the voltage drop in volts and as a percentage of 400 V (approximate formula sqrt(3) I L (R cos + X sin)).""",
      {"feeder.xlsx": "", "report.docx": ""},
      {"I_A": "A", "dV_V": "V", "dV_pct": "%"}),
    P("E2", "electrical", "Power-factor correction", """
A plant draws 250 kW at a power factor of 0.72 lagging from a 400 V, 50 Hz three-phase supply. Size a capacitor \
bank to raise the power factor to 0.95 lagging. Compute the reactive power of the bank, the line current before and \
after correction, and the capacitance per phase of a delta-connected bank.""",
      {"pfc.xlsx": "", "pfc.py": ""},
      {"Qc_kvar": "kvar", "I_before_A": "A", "I_after_A": "A", "C_per_phase_uF": "uF"}),
    P("E3", "electrical", "Transformer secondary fault level", """
A 1000 kVA, 11/0.4 kV transformer has an impedance of 5.75 %. Assuming an infinite source, compute the secondary \
full-load current, the three-phase symmetrical short-circuit current at the secondary terminals and the \
short-circuit power.""",
      {"fault.py": "", "report.docx": ""},
      {"I_fl_A": "A", "Isc_kA": "kA", "Ssc_MVA": "MVA"}),
    P("E4", "electrical", "Office lighting by the lumen method", """
An office 14.0 m x 9.0 m needs a maintained illuminance of 500 lx on the working plane. Luminaires give 4000 lm \
each at 32 W; utilisation factor 0.60, maintenance factor 0.80. Compute the number of luminaires (rounded up), the \
illuminance with that number, and the lighting power density.""",
      {"lighting.xlsx": "", "report.docx": ""},
      {"N_luminaires": "-", "E_achieved_lx": "lx", "LPD_W_m2": "W/m2"}),
    P("E5", "electrical", "UPS battery sizing", """
A UPS supplies a 6.0 kW load for 30 minutes through an inverter of efficiency 0.92 from a 192 V battery bus made \
of 12 V blocks. Apply an ageing factor of 1.25 to the capacity. Compute the energy drawn from the battery, the \
required capacity in ampere-hours and the number of 12 V blocks in series.""",
      {"battery.py": "", "report.docx": "", "package.zip": "containing battery.py and report.docx"},
      {"E_battery_Wh": "Wh", "C_required_Ah": "Ah", "blocks": "-"},
      {"zip": ["battery.py", "report.docx"]}),
    P("E6", "electrical", "Cable route and voltage drop", """
A single-phase 230 V circuit carries 32 A along a route through these points (metres): (0, 0), (25, 0), (25, 18), \
(60, 18), (60, 40). Allow 3 % extra cable for slack. The cable is 10 mm2 copper with R = 1.83 ohm/km per conductor \
(reactance neglected). Compute the route length, the cable length and the voltage drop as a percentage of 230 V \
(both conductors).""",
      {"route.dxf": "the route as one open polyline on layer ROUTE, drawing units metres", "route.xlsx": ""},
      {"route_length_m": "m", "cable_length_m": "m", "dV_pct": "%"},
      {"dxf": {"layer": "ROUTE", "extent": [60.0, 40.0], "length": "route_length_m"}}),
    # ------------------------------------------------------------------ mechanical
    P("M1", "mechanical", "Pipe friction loss", """
Water at 20 C (density 998 kg/m3, dynamic viscosity 1.002e-3 Pa s) flows at 0.020 m3/s through 150 m of 100 mm \
internal diameter commercial steel pipe (roughness 0.045 mm). Compute the velocity, the Reynolds number, the Darcy \
friction factor (Swamee-Jain) and the head loss.""",
      {"pipe.xlsx": "", "pipe.py": ""},
      {"V_m_s": "m/s", "Re": "-", "f": "-", "hf_m": "m"}),
    P("M2", "mechanical", "Wall heat loss", """
An external wall of 30 m2 is, from outside to inside: brick 100 mm (k = 0.72 W/m K), insulation 50 mm \
(k = 0.035 W/m K) and concrete block 150 mm (k = 1.10 W/m K). Surface coefficients: outside 25 W/m2 K, inside \
8 W/m2 K. Indoor 20 C, outdoor -5 C. Compute the U-value and the heat loss.""",
      {"wall.xlsx": "", "report.docx": ""},
      {"U_W_m2K": "W/m2 K", "Q_W": "W"}),
    P("M3", "mechanical", "Solid shaft in torsion", """
A solid steel shaft transmits 45 kW at 1450 rpm. The allowable shear stress is 40 MPa and G = 80 GPa. Compute the \
torque, the minimum diameter, the diameter chosen as the next multiple of 5 mm, and the angle of twist over \
1.2 m with the chosen diameter.""",
      {"shaft.py": "", "report.docx": ""},
      {"T_Nm": "N m", "d_min_mm": "mm", "d_chosen_mm": "mm", "twist_deg": "deg"}),
    P("M4", "mechanical", "Pump power and energy cost", """
A pump delivers 0.050 m3/s of water (1000 kg/m3, g = 9.81 m/s2) against a total head of 35 m. Pump efficiency 0.75, \
motor efficiency 0.92, 4000 operating hours per year, electricity 0.12 USD/kWh. Compute the hydraulic power, the \
shaft power, the electrical input power, the annual energy and the annual cost.""",
      {"pump.xlsx": "", "report.docx": "", "package.zip": "containing pump.xlsx and report.docx"},
      {"P_hyd_kW": "kW", "P_shaft_kW": "kW", "P_elec_kW": "kW", "E_annual_kWh": "kWh", "cost_USD": "USD"},
      {"zip": ["pump.xlsx", "report.docx"]}),
    P("M5", "mechanical", "Rectangular supply duct", """
A straight supply-air duct 600 mm wide and 400 mm high, 18.0 m long, carries 1.2 m3/s. Compute the air velocity and \
the circular equivalent diameter (Huebscher: 1.30 (ab)^0.625 / (a+b)^0.25). Model the duct in IFC as one duct \
segment, a solid rectangular extrusion of its outer size.""",
      {"duct.ifc": "one IfcDuctSegment 0.6 m x 0.4 m x 18 m", "duct.xlsx": ""},
      {"V_m_s": "m/s", "De_mm": "mm"},
      {"ifc": {"types": {"IfcDuctSegment": 1}, "volume": {"IfcDuctSegment": 4.32}}}),
    P("M6", "mechanical", "Counterflow heat exchanger area", """
In a counterflow heat exchanger, oil (2.0 kg/s, cp = 2.1 kJ/kg K) is cooled from 150 C to 90 C by water (3.0 kg/s, \
cp = 4.18 kJ/kg K) entering at 25 C. The overall coefficient is 350 W/m2 K. Compute the duty, the water outlet \
temperature, the log-mean temperature difference and the required area.""",
      {"hx.py": "", "hx.xlsx": ""},
      {"Q_kW": "kW", "Tc_out_C": "C", "LMTD_K": "K", "A_m2": "m2"}),
]

BY_ID = {p["id"]: p for p in PROBLEMS}
