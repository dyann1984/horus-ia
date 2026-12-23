"""Requests written in English, put into the words that the Spanish readers of HORUS look for.

brief.py and reader.py read a request with patterns, never with a model. This module only replaces words that both
languages say in one way; a word it does not know stays, so nothing is guessed and no number changes, except square feet."""
from __future__ import annotations

import re

COUNT = {"one": "un", "single": "un", "two": "dos", "three": "tres", "four": "cuatro", "five": "cinco", "six": "seis"}
_N = r"(\d+(?:[.,]\d+)*|" + "|".join(COUNT) + "|un|dos|tres|cuatro|cinco|seis)"
_MONEY = r"(\d+(?:[.,]\d+)*)\s*(million|millions|thousand|m|k)?\b"
_SCALE = {"million": "millones", "millions": "millones", "m": "millones", "thousand": "mil", "k": "mil", None: "", "": ""}
_REWORK = r"(?:extend|expand|enlarge)(?:ed)?"


def _feet(m) -> str:
    return f"{float(m.group(1).replace(',', '')) * 0.09290304:.1f} m2"


def _rules():
    """In order: a longer phrase goes before the words it is made of."""
    say = lambda pattern, to: (re.compile(pattern), to)
    count = lambda m: COUNT.get(m.group(1), m.group(1))
    return [
        say(r"(?<=\w)-(?=(?:square|storey|story|stories|storeys|bed|bath|floor|level)\w*\b)", " "),
        say(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:square\s*(?:feet|foot)|sq\.?\s*ft\.?|sqft|ft2)\b", _feet),
        say(r"\b(?:square\s*met(?:re|er)s?|sq\.?\s*m(?:et(?:re|er)s?)?|sqm)\b", "m2"),
        say(r"\bstate of mexico\b", "estado de mexico"), say(r"\bmexico city\b", "ciudad de mexico"),
        # the plot
        say(r"\b(?:lot|plot|parcel|piece of land)\b", "terreno"),
        say(r"(\d+(?:\.\d+)?)\s*(?:m|met(?:re|er)s?)?\s*(?:x|×|by)\s*(\d+(?:\.\d+)?)\s*(?:m|met(?:re|er)s?)?\s*terreno\b", r"terreno de \1 x \2 m"),
        say(r"(terreno[^.;\n]{0,25}?\d+(?:\.\d+)?)\s*(?:m|met(?:re|er)s?)?\s+by\s+(\d)", r"\1 x \2"),
        say(rf"\b{_N}\s*(?:m|met(?:re|er)s?)\s*(?:wide|of frontage|frontage|across)\b", r"\1 m de frente"),
        say(rf"\b{_N}\s*(?:m|met(?:re|er)s?)\s*(?:deep|in depth|of depth)\b", r"\1 m de fondo"),
        # the house
        say(rf"\b{_N}\s+and a half\s+bath(?:room)?s?\b", lambda m: f"{count(m)} banos y medio"),
        say(rf"\b{_N}\s*(?:storeys?|story|stories|floors?|levels?)\b", lambda m: f"{count(m)} niveles"),
        say(rf"\b{_N}\s*bed(?:room)?s?\b", lambda m: f"{count(m)} recamaras"),
        say(rf"\b{_N}\s*(?:full\s+)?bath(?:room)?s?\b", lambda m: f"{count(m)} banos"),
        say(r"\bground floor and (?:an? )?(?:upper|first|second) floor\b", "planta baja y alta"),
        say(r"\b(?:house|home|dwelling|residence|bungalow)\b", "vivienda"), say(r"\b(?:built|floor)[ -]+area\b", "superficie construida"),
        say(r"\bbuilt\b", "construidos"), say(r"\bbuild\b", "construir"),
        # what it is made of
        say(r"\b(?:beam|joist)s?[ -]and[ -](?:block|vault)s?\b", "vigueta y bovedilla"),
        say(r"\b(?:solid|cast[ -]in[ -]place|in[ -]situ)\s+(?:reinforced\s+)?(?:concrete\s+)?slabs?\b", "losa maciza"),
        say(r"\b(?:thermal(?:ly)?[ -])?insulat(?:ed|ion|ing)\b", "aislante"), say(r"\bbricks?\b", "tabique"), say(r"\bblocks?\b", "block"),
        say(r"\b(?:medium|mid[ -]range|quality|good)\s+finish(?:es)?\b", "acabados medios"), say(r"\bbasic\s+finish(?:es)?\b", "acabados basicos"),
        say(r"\b(?:affordable|low[ -]cost|inexpensive|economical)\b", "economica"),
        # the ground and the money
        say(r"\btonnes?\b|\btons\b", "toneladas"), say(r"(?<=toneladas) per (?=m2)", " por "),
        say(rf"\$?\s*{_MONEY}\s*(?:mxn|(?:mexican )?pesos)?\s*budget\b", lambda m: f" presupuesto de {m.group(1)} {_SCALE[m.group(2)]}"),
        say(rf"\bbudget\b([^.;\n\d]{{0,25}}?)\$?\s*{_MONEY}", lambda m: f"presupuesto de {m.group(2)} {_SCALE[m.group(3)]}"),
        say(rf"\bup to\s*\$?\s*{_MONEY}", lambda m: f"hasta {m.group(1)} {_SCALE[m.group(2)]}"),
        # other buildings, and work on one that exists
        say(r"\bindustrial (?:building|unit|shed)\b", "nave industrial"), say(r"\bwarehouse\b", "bodega"), say(r"\bbridge\b", "puente"), say(r"\bschool\b", "escuela"),
        say(r"\b(?:retail|commercial) (?:store|space|unit)\b|\bshop\b", "local comercial"), say(r"\boffices?\b", "oficinas"), say(r"\b(?:swimming )?pool\b", "alberca"),
        say(r"\b(?:highway|motorway)\b", "carretera"), say(r"\btower\b", "torre"), say(r"\bdam\b", "presa"), say(r"\b(a|an|the|apartment|residential)\s+building\b", r"\1 edificio"),
        say(rf"\b(?:to|can be|could be|may be|be) {_REWORK}\b", "para ampliar"), say(rf"\b{_REWORK}\b", "ampliar"),
        say(r"\b(?:an? )?extension (?:of|to)\b", "ampliacion de"), say(r"\b(?:remodel|renovat|refurbish)\w*\b", "remodelar"),
        say(r"\b(?:later(?: on)?|in the future)\b", "en el futuro"),
        # what is wanted and what is not
        say(r"\binstead of\b|\brather than\b", "en vez de"), say(r"\bwithout\b", "sin"), say(r"\bnot\b|\bdon'?t\b", "no"), say(r"\bavoid\b", "evitar"),
        say(r"\bexcept\b", "excepto"), say(r"\bbut\b", "pero"), say(r"\bprefer\b", "prefiero"), say(r"\bwith\b", "con"),
        say(r"\b(?:bill of )?quantit(?:y|ies)\b", "cantidades"), say(r"\bmaterials\b", "materiales"), say(r"\b(?:budget|estimate|quote)\b", "presupuesto"), say(r"\b(?:costs?|prices?)\b", "costo"),
        say(r"\b(?:schedule|timeline|programme)\b", "cronograma"), say(r"\b(?:floor plan|plans?|layout|drawings?|preliminary design)\b", "plano"),
        say(rf"\b({'|'.join(COUNT)})\b(?=\s+(?:recamaras|banos|niveles|m2))", count)]


RULES = _rules()
MARK = re.compile(r"\b(?:house|home|dwelling|residence|bungalow|bedrooms?|bathrooms?|storeys?|stor(?:y|ies)|floors?|lot|plot|square|budget|slab|with|the|build|extend|warehouse|bridge|building|soil)\b")


def brief(text: str) -> str:
    """text: lower case and without accents. A request with no English word comes back as it is."""
    if not MARK.search(text):
        return text
    for rx, to in RULES:
        text = rx.sub(to, text)
    return text


# ---------------------------------------------------------------- unit prices: the phrases of a statement, not its descriptions
_FIG = r"\$?\d[\d,]*(?:\.\d+)?"
PRICE = [(re.compile(p, re.I), to) for p, to in (
    (r"\bunit price(?: analysis)?\b", "precio unitario"), (r"\bfor (?:each|every)\s+(?=\w+[²³23]?\s*:)", "por cada "),
    (r"\bmaterials(?:\s+per\s+(\w+[²³23]?))?\s*:", lambda m: f"materiales{' por ' + m.group(1) if m.group(1) else ''}:"),
    (r"\b(?:crew|labou?r)\s*:", "cuadrilla:"), (r"\b(?:equipment|machinery)\s*:", "equipo:"),
    (r"\breal wage factor(?:\s*\(\s*(?:RWF|FSR)\s*\))?|\bRWF\b", "factor de salario real"), (r"\bVAT\b", "IVA"),
    (r"\b(?:small|minor|hand) tools\b", "herramienta menor"), (r"\b(?:indirect costs?|indirects|overheads?)\b", "indirectos"), (r"\bfinancing\b", "financiamiento"),
    (r"\bprofit\b", "utilidad"), (r"\b(?:productivity|output|yield)\b", "rendimiento"), (r"(?<=%)\s+of (?:the )?labou?r\b", " de la mano de obra"),
    (rf"\bwith\s+({_FIG})\s*%\s+(?:of\s+)?waste\b", r"con \1 % de desperdicio"),
    (rf"\bat\s+(?={_FIG})", "a "), (r"\s*(?:/|\bper\s+|\ba\s+(?=day\b|hour\b))\s*(?:day|shift)\b", " por jornada"), (r"\s*(?:/|\bper\s+)\s*hour\b", " por hora"),
    (r"\s+each\b", " cada uno"), (r"\bper\s+(?=\w)", "por "), (rf"\bof\s+(?={_FIG})", "de "), (rf",?\s+and\s+(?={_FIG}|herramienta|indirectos|financiamiento|utilidad|IVA|factor)", " y "),
    (r"\bis\s+(?=\d)", "de "))]


def _cased(m, said: str) -> str:
    """A sentence keeps its capital: the reader tells a full stop from a decimal point by it."""
    return said[:1].upper() + said[1:] if m.group(0)[:1].isupper() else said


def price(text: str) -> str:
    """The statement of a unit price in the form that reader.apu knows. Any other text comes back as it is."""
    if not re.search(r"\bunit price\b", text, re.I):
        return text
    for rx, to in PRICE:
        text = rx.sub(lambda m, to=to: _cased(m, to(m) if callable(to) else m.expand(to)), text)
    return text
