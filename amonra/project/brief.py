"""Reads what somebody asks for in Spanish and turns it into a specification. No model: what is not written is not invented.

Each requirement keeps its origin: "texto" (read in the request), "tuyo" (edited later) or "supuesto" (proposed by HORUS).
"""
from __future__ import annotations

import re
import unicodedata

from amonra.project import prices

# key: (label, unit, default, low, high, question). A question is asked when the request does not say it.
FIELDS = {
    "area": ("Superficie construida", "m²", 120.0, 40, 400, "¿Cuántos metros cuadrados quieres construir?"),
    "levels": ("Niveles", "", 1, 1, 2, "¿Será de uno o dos niveles?"),
    "bedrooms": ("Recámaras", "", 3, 1, 5, "¿Cuántas recámaras necesitas?"),
    "bathrooms": ("Baños", "", 2, 1, 4, "¿Cuántos baños?"),
    "lot_width": ("Frente del terreno", "m", None, 4, 100, "¿Cuánto mide el frente del terreno?"),
    "lot_depth": ("Fondo del terreno", "m", None, 6, 200, "¿Cuánto mide el fondo del terreno?"),
    "height": ("Altura libre por nivel", "m", 2.5, 2.3, 3.2, ""),
    "soil_kpa": ("Capacidad admisible del suelo", "kPa", 100.0, 40, 400, "¿Tienes estudio de mecánica de suelos? ¿Qué capacidad admisible indica?"),
    "crews": ("Cuadrillas de albañilería", "", 1, 1, 4, ""),
    "budget": ("Presupuesto disponible", "MXN", None, 50_000, 50_000_000, "¿Tienes un presupuesto máximo?"),
    "indirect_pct": ("Indirectos de oficina", "%", 8.0, 0, 40, ""),
    "profit_pct": ("Utilidad", "%", 10.0, 0, 40, ""),
    "wage_factor": ("Factor de salario real", "", 1.65, 1, 2.5, ""),
}
CHOICES = {
    "wall": ("Muros", {"block": "Block de concreto de 15 cm", "tabique": "Tabique rojo de 14 cm", "block_aislado": "Block de 15 cm con aislante exterior"}, "block"),
    "roof": ("Losas", {"vigueta": "Vigueta y bovedilla", "maciza": "Losa maciza de concreto"}, "vigueta"),
    "finish": ("Acabados", {"basico": "Básicos", "medio": "Medios"}, "basico"),
}
WHOLE = ("levels", "bedrooms", "bathrooms", "crews")
WORDS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6}
N = r"(\d+(?:[.,]\d+)?|" + "|".join(WORDS) + ")"
STATES = ("Aguascalientes", "Baja California Sur", "Baja California", "Campeche", "Chiapas", "Chihuahua", "Ciudad de México", "CDMX", "Coahuila", "Colima", "Durango",
          "Estado de México", "Guanajuato", "Guerrero", "Hidalgo", "Jalisco", "Michoacán", "Morelos", "Nayarit", "Nuevo León", "Oaxaca", "Puebla",
          "Querétaro", "Quintana Roo", "San Luis Potosí", "Sinaloa", "Sonora", "Tabasco", "Tamaulipas", "Tecámac", "Tlaxcala", "Veracruz", "Yucatán", "Zacatecas", "México")
OTHER = r"\b(bodega|nave industrial|puente|carretera|hospital|escuela|edificio|oficinas?|local comercial|hotel|alberca|presa|torre)\b"
DELIVER = {"anteproyecto": r"anteproyecto|plano|planta|distribucion", "cantidades": r"cuantific|cantidades|materiales|volumetria",
           "presupuesto": r"presupuest|costo|cotiza|precio", "cronograma": r"cronograma|programa|calendario|plazo|tiempo"}


class BriefError(ValueError):
    pass


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower().replace("²", "2")).encode("ascii", "ignore").decode()


def number(text: str) -> float:
    if text in WORDS:
        return float(WORDS[text])
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
        return float(text.replace(",", ""))
    return float(text.replace(",", "."))


def _first(pattern: str, text: str):
    m = re.search(pattern, text)
    return number(next(g for g in m.groups() if g)) if m else None


def read(text: str) -> dict:
    """{key: value} for what the request really says."""
    t, out = plain(text), {}
    m2 = r"(?:m2|m\^2|mts2|mts\.? cuadrados|metros? cuadrados?)"
    out["area"] = _first(rf"(?:construir|construccion|construid[oa]s?|vivienda|casa)[^.;\n]{{0,40}}?{N}\s*{m2}", t) or _first(rf"(?<!terreno de ){N}\s*{m2}", t)
    out["levels"] = _first(rf"\b{N}\s*(?:niveles|nivel|plantas?|pisos)\b", t)
    if out["levels"] is None and re.search(r"planta baja y (?:planta )?alta|duplex", t):
        out["levels"] = 2
    out["bedrooms"] = _first(rf"\b{N}\s*(?:recamaras?|habitaciones|habitacion|dormitorios?|cuartos?)\b", t)
    out["bathrooms"] = _first(rf"\b{N}\s*(?:banos?|sanitarios?)\b", t)
    lot = re.search(r"(?:terreno|lote|predio)[^.;\n]{0,25}?(\d+(?:[.,]\d+)?)\s*(?:m|mts|metros)?\.?\s*(?:x|por|×)\s*(\d+(?:[.,]\d+)?)", t.replace("×", "x"))
    if lot:
        out["lot_width"], out["lot_depth"] = sorted(number(g) for g in lot.groups())
    out["lot_width"] = out.get("lot_width") or _first(rf"\b{N}\s*(?:m|mts|metros)\s*de frente|frente de\s*{N}", t)
    out["lot_depth"] = out.get("lot_depth") or _first(rf"\b{N}\s*(?:m|mts|metros)\s*de fondo|fondo de\s*{N}", t)
    out["soil_kpa"] = _first(rf"{N}\s*kpa", t)
    tons = _first(rf"{N}\s*(?:t|ton|toneladas)\s*(?:/|por)\s*m2", t)
    if out["soil_kpa"] is None and tons:
        out["soil_kpa"] = round(tons * 9.81, 1)
    money = re.search(r"(?:presupuesto|maximo|hasta|cuento con|tengo)[^.;\n]{0,30}?\$?\s*(\d+(?:[.,]\d+)*)\s*(millones|millon|mdp|mil)?\s*(?:de )?(?:pesos|mxn)?", t)
    if money:
        raw, scale = money.groups()
        value = float(raw.replace(",", "")) if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", raw) else number(raw) if raw.count(",") + raw.count(".") < 2 else 0
        value *= {"mil": 1e3, None: 1}.get(scale, 1e6)
        out["budget"] = value if value >= 50_000 else None
    for key, pattern, value in (("wall", r"aislad|aislante|termic", "block_aislado"), ("wall", r"tabique|ladrillo", "tabique"), ("wall", r"\bblock|\bbloque", "block"),
                                ("roof", r"vigueta|bovedilla", "vigueta"), ("roof", r"losa maciza|losa de concreto|losa llena", "maciza"),
                                ("finish", r"acabados? (?:medios?|de calidad|residencial)|nivel medio|tipo medio", "medio"), ("finish", r"acabados? basic|interes social|economic", "basico")):
        if out.get(key) is None and re.search(pattern, t):
            out[key] = value
    place = next((s for s in STATES if re.search(rf"\b{plain(s)}\b", t)), None)
    if place:
        out["place"] = "México" if place == "México" else place
    return {k: v for k, v in out.items() if v is not None}


def normal(spec: dict) -> dict:
    """A complete, valid specification, or BriefError with what is wrong."""
    out, extra = {}, set(spec) - set(FIELDS) - set(CHOICES) - {"name", "place", "prices", "start"}
    if extra:
        raise BriefError(f"dato desconocido: {sorted(extra)[0][:40]}")
    for k, (label, unit, default, lo, hi, _) in FIELDS.items():
        v = spec.get(k)
        v = default if v is None else v
        if v is None:
            out[k] = None
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            raise BriefError(f"{label}: escribe un número")
        if not lo <= v <= hi:
            raise BriefError(f"{label}: HORUS admite de {lo:,} a {hi:,} {unit}".rstrip())
        if k in WHOLE and v != int(v):
            raise BriefError(f"{label}: debe ser un número entero")
        out[k] = int(v) if k in WHOLE else float(v)
    for k, (label, options, default) in CHOICES.items():
        out[k] = spec.get(k) or default
        if out[k] not in options:
            raise BriefError(f"{label}: opción desconocida")
    own = spec.get("prices") or {}
    for k, v in own.items():
        if k not in prices.CATALOG:
            raise BriefError(f"precio desconocido: {str(k)[:40]}")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v < 1e7:
            raise BriefError(f"{prices.CATALOG[k][0]}: el precio debe ser mayor que cero")
    out.update(prices={k: float(v) for k, v in own.items()}, name=str(spec.get("name") or "Vivienda")[:120], place=str(spec.get("place") or "")[:80],
               start=str(spec["start"]) if spec.get("start") else None)
    if out["start"] and not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])", out["start"]):
        raise BriefError("Fecha de inicio: usa el formato AAAA-MM-DD")
    return out


def analyse(text: str) -> dict:
    """The specification proposed for a request, what was read, what is assumed and what should be asked."""
    if len(text.strip()) < 8:
        raise BriefError("Describe el proyecto en una o dos frases.")
    said, t, notes = read(text), plain(text), []
    other = re.search(OTHER, t)
    house = re.search(r"\b(vivienda|casa|hogar|residencia|casa habitacion|duplex)\b", t)
    if other and not house:
        return {"supported": False, "kind": other.group(1), "said": said, "spec": None, "questions": [], "notes": [
            f"El flujo automático todavía cubre solo vivienda de uno o dos niveles. Para «{other.group(1)}» puedes usar las consultas y las calculadoras de cada especialidad."]}
    kept = {}
    for k, v in said.items():
        if k in FIELDS:
            label, unit, _, lo, hi, _ = FIELDS[k]
            if not lo <= v <= hi or (k in WHOLE and v != int(v)):
                notes.append(f"{label}: leí {v:g} {unit}".rstrip() + f", fuera de lo que HORUS admite ({lo:,} a {hi:,}). Queda como dato por confirmar.")
                continue
        kept[k] = v
    if "area" not in kept and "bedrooms" in kept:
        kept_area = min(400.0, 45.0 + 25.0 * kept["bedrooms"])
        notes.append(f"No dijiste la superficie. Con {kept['bedrooms']:g} recámaras propongo {kept_area:g} m²; cámbiala si no es lo que buscas.")
        spec = normal({**kept, "area": kept_area})
    else:
        spec = normal(kept)
        if "bedrooms" not in kept:
            spec["bedrooms"] = 1 if spec["area"] < 55 else 2 if spec["area"] < 85 else 3 if spec["area"] < 170 else 4
        if "bathrooms" not in kept:
            spec["bathrooms"] = 1 if spec["area"] < 75 else 2 if spec["area"] < 190 else 3
        if "levels" not in kept and spec["area"] > 180:
            spec["levels"] = 2
    spec["name"] = f"Vivienda de {spec['area']:g} m²" + (f", {spec['place']}" if spec["place"] else "")
    asked = [{"key": k, "question": q, "label": FIELDS[k][0], "unit": FIELDS[k][1], "proposal": spec[k]} for k, (*_, q) in FIELDS.items() if q and k not in kept]
    if not spec["place"] or spec["place"] == "México":
        asked.append({"key": "place", "question": "¿En qué ciudad o municipio se construirá?", "label": "Ubicación", "unit": "", "proposal": spec["place"]})
    wanted = [k for k, p in DELIVER.items() if re.search(p, t)]
    return {"supported": True, "kind": "vivienda", "said": kept, "spec": spec, "questions": asked, "notes": notes, "deliverables": wanted or list(DELIVER)}
