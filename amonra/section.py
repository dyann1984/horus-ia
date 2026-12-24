"""Which side of a rectangular section is the base and which one the depth. A model that swaps them changes the result by h/b,
and with it whether the piece resists, so the order the person wrote decides. No model takes part."""
from __future__ import annotations

import json
import re

from ptah.units import UnitError, as_q

NUM = r"(\d+(?:\.\d+)?)\s*(mm|cm|m|in|ft)?"
PAIR = re.compile(rf"(?<![\w.]){NUM}\s*(?:x|×|\*|por|by)\s*(\d+(?:\.\d+)?)\s*(mm|cm|m|in|ft)\b", re.I)
WIDE, TALL = r"(?:base|ancho|width|wide|breadth)", r"(?:canto|peralte|altura|alto|height|depth|deep|tall|high)"
NAMES = re.compile(rf"\b(?:{WIDE}|{TALL})\b", re.I)
FLAT = re.compile(r"\b(?:acostad[ao]|de plano|eje d[eé]bil|flat(?:wise)?|weak axis|minor axis)\b", re.I)


def _m(value, unit) -> float | None:
    try:
        return as_q(f"{value} {unit}", "m").si
    except (UnitError, ValueError):
        return None


def _named(text: str, word: str) -> list[float]:
    """Lengths written right beside a word: "0.2 m de base", "base = 0.2 m"."""
    found = re.findall(rf"(?<![\w.])(\d+(?:\.\d+)?)\s*(mm|cm|m|in|ft)\s*(?:de\s+|of\s+)?{word}\b", text, re.I)
    found += re.findall(rf"\b{word}\s*(?:[bh]\s*)?[:=]?\s*(?:de\s+|of\s+)?(\d+(?:\.\d+)?)\s*(mm|cm|m|in|ft)\b", text, re.I)
    return [v for v in (_m(*f) for f in found) if v is not None]


def upright(raw, given: str):
    """(the arguments with base and depth as the person wrote them, {"b", "h"} when the order was taken from the message or None)."""
    try:
        args = json.loads(raw)
        inputs = json.loads(args["inputs"]) if isinstance(args["inputs"], str) else args["inputs"]
        s = inputs["section"] if isinstance(inputs.get("section"), dict) else inputs
        if s.get("shape") != "rectangle":
            return raw, None
        b, h = as_q(s["b"], "m").si, as_q(s["h"], "m").si
    except (ValueError, TypeError, KeyError, AttributeError):  # UnitError is a ValueError
        return raw, None
    same = lambda x, y: abs(x - y) <= 1e-6 * max(x, y)
    if same(b, h) or FLAT.search(given):
        return raw, None
    text = re.sub(r"(?<=\d),(?=\d)", ".", re.sub(r"[\u202f\u00a0\u2009]", " ", given))
    votes = {same(v, h) for v in _named(text, WIDE) if same(v, b) or same(v, h)} | {same(v, b) for v in _named(text, TALL) if same(v, b) or same(v, h)}
    if not votes and not NAMES.search(text):
        for one, u1, two, u2 in PAIR.findall(text):
            first, second = _m(one, u1 or u2), _m(two, u2)
            if first is not None and second is not None:
                votes |= {True} if same(first, h) and same(second, b) else {False} if same(first, b) and same(second, h) else set()
    if len(votes) != 1:  # not stated, or stated in two ways
        return raw, None
    if votes == {True}:
        s["b"], s["h"] = s["h"], s["b"]
        raw = json.dumps({**args, "inputs": inputs}, ensure_ascii=False)
    return raw, {"b": str(s["b"]), "h": str(s["h"])}
