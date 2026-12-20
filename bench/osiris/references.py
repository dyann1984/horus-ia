"""Reference results for the OSIRIS benchmark, in closed form, written independently of PTAH and ANUBIS.

Never imported by the harness under test. Each function returns {result name: value} in the problem's units.
"""
from __future__ import annotations

import math

SQ3 = math.sqrt(3)


def C1():
    a1, a2, am = 20 * 12, 32 * 24, 26 * 18
    v = 4 / 6 * (a1 + 4 * am + a2)
    return {"V_bank_m3": v, "V_loose_m3": v * 1.25, "truck_trips": math.ceil(v * 1.25 / 12)}


def C2():
    g1, g2, L = 0.03, -0.02, 200.0
    bvc, e_bvc = 1000 - L / 2, 100.0 - g1 * L / 2
    r = (g2 - g1) / L
    x = -g1 / r
    elev = lambda xx: e_bvc + g1 * xx + r * xx * xx / 2  # noqa: E731
    return {"high_station_m": bvc + x, "high_elev_m": elev(x), "elev_1050_m": elev(1050 - bvc)}


def C3():
    D, n, S = 0.6, 0.013, 0.005
    A, R = math.pi * D * D / 4, D / 4
    v = R ** (2 / 3) * math.sqrt(S) / n
    return {"V_full_m_s": v, "Q_full_m3_s": v * A, "Q_ratio": 0.35 / (v * A)}


def C4():
    ka = (1 - math.sin(math.radians(30))) / (1 + math.sin(math.radians(30)))
    ps, pq = 0.5 * ka * 18 * 25, ka * 10 * 5
    return {"Ka": ka, "Pa_total_kN_per_m": ps + pq, "M_overturning_kNm_per_m": ps * 5 / 3 + pq * 2.5}


def C5():
    v = (8 * 6 - 1.5 * 1.0) * 0.25
    form = (8 * 6 - 1.5) + 2 * (8 + 6) * 0.25 + 2 * (1.5 + 1.0) * 0.25
    return {"V_concrete_m3": v, "A_formwork_m2": form, "m_rebar_kg": v * 110}


def C6():
    pts = [(0, 0), (60, 0), (75, 40), (30, 55), (-5, 35)]
    area = abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))) / 2
    per = sum(math.dist(pts[i], pts[i - 1]) for i in range(len(pts)))
    return {"area_m2": area, "perimeter_m": per}


def S1():
    L, w, P, EI = 7.0, 15.0, 40.0, 200e6 * 12000e-8
    return {"R_kN": w * L / 2 + P / 2, "M_max_kNm": w * L * L / 8 + P * L / 4,
            "delta_mm": (5 * w * L ** 4 / (384 * EI) + P * L ** 3 / (48 * EI)) * 1000, "delta_limit_mm": L / 250 * 1000}


def S2():
    b, h, L, P, E = 0.1, 0.3, 2.5, 12.0, 11e6
    I = b * h ** 3 / 12
    return {"M_max_kNm": P * L, "sigma_max_MPa": P * L * (h / 2) / I / 1000, "delta_tip_mm": P * L ** 3 / (3 * E * I) * 1000}


def S3():
    D, t, L, E = 168.3, 6.4, 4500.0, 200000.0
    d = D - 2 * t
    A = math.pi / 4 * (D * D - d * d)
    I = math.pi / 64 * (D ** 4 - d ** 4)
    r = math.sqrt(I / A)
    return {"A_mm2": A, "r_mm": r, "slenderness": L / r, "Pcr_kN": math.pi ** 2 * E * I / L ** 2 / 1000}


def S4():
    As, fc, fy, b, d = 3 * math.pi * 400 / 4, 28.0, 420.0, 300.0, 540.0
    a = As * fy / (0.85 * fc * b)
    mn = As * fy * (d - a / 2) / 1e6
    return {"a_mm": a, "Mn_kNm": mn, "phiMn_kNm": 0.9 * mn}


def S5():
    span, rise, P = 8.0, 3.0, 50.0
    sin = rise / math.hypot(span / 2, rise)
    f_r = P / 2 / sin
    return {"reaction_kN": P / 2, "F_rafter_kN": f_r, "F_tie_kN": f_r * (span / 2) / math.hypot(span / 2, rise)}


def _i_area(h, b, tf, tw):
    return 2 * b * tf + (h - 2 * tf) * tw


def S6():
    v = 2 * _i_area(0.2, 0.2, 0.015, 0.009) * 3.5 + _i_area(0.3, 0.15, 0.0107, 0.0071) * 6.0
    return {"steel_volume_m3": v, "steel_mass_kg": v * 7850}


def E1():
    P, V, pf, eff, L, R, X = 90e3, 400.0, 0.85, 0.93, 0.120, 0.153, 0.080
    i = P / (SQ3 * V * pf * eff)
    dv = SQ3 * i * L * (R * pf + X * math.sqrt(1 - pf * pf))
    return {"I_A": i, "dV_V": dv, "dV_pct": dv / V * 100}


def E2():
    P, V, f = 250e3, 400.0, 50.0
    t1, t2 = math.tan(math.acos(0.72)), math.tan(math.acos(0.95))
    qc = P * (t1 - t2)
    return {"Qc_kvar": qc / 1000, "I_before_A": P / (SQ3 * V * 0.72), "I_after_A": P / (SQ3 * V * 0.95),
            "C_per_phase_uF": qc / (3 * 2 * math.pi * f * V * V) * 1e6}


def E3():
    ifl = 1000e3 / (SQ3 * 400)
    return {"I_fl_A": ifl, "Isc_kA": ifl / 0.0575 / 1000, "Ssc_MVA": 1.0 / 0.0575}


def E4():
    area = 14 * 9
    n = math.ceil(500 * area / (4000 * 0.6 * 0.8))
    return {"N_luminaires": n, "E_achieved_lx": n * 4000 * 0.6 * 0.8 / area, "LPD_W_m2": n * 32 / area}


def E5():
    e = 6000 * 0.5 / 0.92
    return {"E_battery_Wh": e, "C_required_Ah": e / 192 * 1.25, "blocks": 192 // 12}


def E6():
    pts = [(0, 0), (25, 0), (25, 18), (60, 18), (60, 40)]
    route = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    cable = route * 1.03
    return {"route_length_m": route, "cable_length_m": cable, "dV_pct": 2 * 32 * cable / 1000 * 1.83 / 230 * 100}


def M1():
    Q, D, L, rho, mu, eps = 0.020, 0.100, 150.0, 998.0, 1.002e-3, 0.045e-3
    v = Q / (math.pi * D * D / 4)
    re = rho * v * D / mu
    f = 0.25 / math.log10(eps / (3.7 * D) + 5.74 / re ** 0.9) ** 2
    return {"V_m_s": v, "Re": re, "f": f, "hf_m": f * L / D * v * v / (2 * 9.81)}


def M2():
    r = 1 / 25 + 0.1 / 0.72 + 0.05 / 0.035 + 0.15 / 1.10 + 1 / 8
    return {"U_W_m2K": 1 / r, "Q_W": 30 * 25 / r}


def M3():
    T = 45e3 / (1450 * 2 * math.pi / 60)
    dmin = (16 * T / (math.pi * 40e6)) ** (1 / 3) * 1000
    d = math.ceil(dmin / 5) * 5
    J = math.pi * (d / 1000) ** 4 / 32
    return {"T_Nm": T, "d_min_mm": dmin, "d_chosen_mm": d, "twist_deg": math.degrees(T * 1.2 / (80e9 * J))}


def M4():
    ph = 1000 * 9.81 * 0.050 * 35 / 1000
    ps, pe = ph / 0.75, ph / 0.75 / 0.92
    return {"P_hyd_kW": ph, "P_shaft_kW": ps, "P_elec_kW": pe, "E_annual_kWh": pe * 4000, "cost_USD": pe * 4000 * 0.12}


def M5():
    a, b = 600.0, 400.0
    return {"V_m_s": 1.2 / (0.6 * 0.4), "De_mm": 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25}


def M6():
    q = 2.0 * 2.1 * (150 - 90)
    tco = 25 + q / (3.0 * 4.18)
    d1, d2 = 150 - tco, 90 - 25
    lmtd = (d1 - d2) / math.log(d1 / d2)
    return {"Q_kW": q, "Tc_out_C": tco, "LMTD_K": lmtd, "A_m2": q * 1000 / (350 * lmtd)}


REF = {name: fn for name, fn in globals().items() if callable(fn) and name[:1] in "CSEM" and name[1:].isdigit()}


def reference(pid: str) -> dict:
    return REF[pid]()
