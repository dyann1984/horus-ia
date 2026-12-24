"""The language of a request, and the catalogue that turns a text into it when it is written.

The service writes Spanish and the engine writes English. locale/en.*.txt turns the first into English and locale/es.*.txt the
second into Spanish; web/i18n/core.ts applies the same rules to the page. No number is ever rewritten: only whole texts, and
patterns whose holes keep their value."""
from __future__ import annotations

import contextvars
import functools
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent / "locale"
LANGS = ("es", "en")
_lang: contextvars.ContextVar[str] = contextvars.ContextVar("horus-lang", default="es")
_LEAD = re.compile(r"[.,;:] ")
_HOLE = re.compile(r"\{(\d+)\}")
_WORD = re.compile(r"[^\W\d_]{2,}")
_UNIT = r"(?:kN|N|mm|cm|km|m|kPa|MPa|GPa|Pa|kWh|kW|MW|W|kVA|VA|kvar|var|kV|V|A|kJ|J|kg|g|t|s|h|K|L|l|Hz|MXN|USD|EUR|rad)"
_FIGURE = re.compile(rf"^\W*\d[\d.,]*\s?{_UNIT}(?:[·*/^²³\d-]|{_UNIT})*\W*$")
SEPARATORS = ("\n", "; ", " | ", ". ", ": ", ", ", " y ")


class Verbatim(str):
    """Words of the visitor or of the model: they are written as they came, whatever the language."""


def pick(header: str | None) -> str:
    return "en" if (header or "").strip().lower()[:2] == "en" else "es"


def use(lang: str):
    return _lang.set(lang if lang in LANGS else "es")


def reset(token) -> None:
    _lang.reset(token)


def lang() -> str:
    return _lang.get()


@functools.lru_cache(maxsize=1)
def labels() -> dict[str, tuple[str, str]]:
    """{name of a quantity in the engine: (Spanish, English)}"""
    rows = (line.split(" | ") for line in (HERE / "labels.txt").read_text(encoding="utf8").splitlines() if line and not line.startswith("# "))
    return {k: (es, en) for k, es, en in rows}


def label(path: str, calc: str = "") -> str:
    """The name of a value of a result: "reactions[1].force" is "Reacciones 1, Fuerza". The same letter means something else in another
    calculator: V is a voltage, a shear force or a volume."""
    known, out, before = labels(), [], ""
    for part in path.split("."):
        key, _, rest = part.partition("[")
        name = (key, key) if f"{calc}.{before}.*" in known else known.get(f"{before}.{key}") or known.get(f"{calc}.{key}") or known.get(key)
        out.append((name[lang() == "en"] if name else key.replace("_", " ")) + (" " + rest.replace("][", " ").rstrip("]") if rest else ""))
        before = key
    return ", ".join(out)


def entries(name: str) -> dict[str, str]:
    """The catalogue as written. The same source with two translations is a mistake, not a choice."""
    out: dict[str, str] = {}
    for f in sorted(HERE.glob(f"{name}.*.txt")):
        for n, line in enumerate(f.read_text(encoding="utf8").splitlines(), 1):
            if not line.strip() or line.startswith("# "):
                continue
            a, sep, b = line.partition(" => ")
            if not sep or not a or not b:
                raise ValueError(f"{f.name}:{n}: {line!r} has no translation")
            if out.setdefault(a, b) != b:
                raise ValueError(f"{f.name}:{n}: {a!r} is both {out[a]!r} and {b!r}")
            if sorted(_HOLE.findall(a)) != sorted(_HOLE.findall(b)):
                raise ValueError(f"{f.name}:{n}: {a!r} and {b!r} do not have the same holes")
    if name == "en":
        for es, en in labels().values():
            if es != "*":
                out.setdefault(es, en)
    return out


@functools.lru_cache(maxsize=2)
def _book(name: str):
    exact, patterns = {}, []
    for a, b in entries(name).items():
        if not _HOLE.search(a):
            exact[a] = b
            continue
        words = _HOLE.sub("", a)
        body = "([\\s\\S]*?)".join(re.escape(p) for p in re.split(r"\{\d+\}", a))
        patterns.append((len(words), re.compile(body), b, max(map(len, re.findall(r"[^\W\d_]+", words)), default=0) < 4))
    return exact, sorted(patterns, key=lambda p: -p[0])


def _plain(s: str) -> bool:
    return not _WORD.search(s) or bool(_FIGURE.match(s))


def _short(s: str) -> bool:
    """A figure with its unit, or nothing to read: what a pattern of almost no words may hold."""
    return len(_WORD.findall(s)) <= any(c.isdigit() for c in s)


def _swap(s: str) -> str:
    return (s[0].lower() if s[0] == s[0].upper() else s[0].upper()) + s[1:]


def _exactly(exact: dict, s: str) -> str | None:
    if s in exact:
        return exact[s]
    other = exact.get(_swap(s)) if len(s) > 1 else None
    if other:
        return (other[0].upper() if s[0] == s[0].upper() else other[0].lower()) + other[1:]
    if s[-1:] in ".:," and len(s) > 2:
        cut = _exactly(exact, s[:-1])
        return None if cut is None else cut + s[-1]
    return None


def _find(name: str, s: str, depth: int = 0) -> str | None:
    exact, patterns = _book(name)
    known = _exactly(exact, s)
    if known is not None or depth > 4:
        return known
    for _, rx, to, weak in patterns:
        m = rx.fullmatch(s)
        if not m:
            continue
        parts = m.groups()
        if weak and not all(_short(x) or _exactly(exact, x.strip()) is not None for x in parts):
            continue
        return _HOLE.sub(lambda h: _inner(name, parts[int(h[1])], depth + 1), to)
    for sep in SEPARATORS:
        if sep not in s:
            continue
        parts = s.split(sep)
        done = [x if _plain(x) else _find(name, x.strip(), depth + 1) for x in parts]
        if all(x is not None for x in done) and not all(map(_plain, parts)):
            return (f" {_exactly(exact, 'y') or 'y'} " if sep == " y " else sep).join(done)
    return None


def _inner(name: str, s: str, depth: int) -> str:
    t = s.strip()
    return s.replace(t, _find(name, t, depth) or t, 1) if t and not _plain(t) else s


@functools.lru_cache(maxsize=4096)
def _render(name: str, s: str) -> str:
    t = " ".join(s.split())
    if not t or (_plain(t) and t not in _book(name)[0]):
        return s
    lead = _LEAD.match(t)  # the end of a sentence whose beginning is a figure or a link
    hit = _find(name, t)
    if hit is None and lead:
        rest = _find(name, t[lead.end():])
        hit = None if rest is None else lead[0] + rest
    if hit is None or hit == t:
        return s
    return s[:len(s) - len(s.lstrip())] + hit + s[len(s.rstrip()):]


def tr(s, to: str | None = None):
    """The text in the language of the request. Anything that is not a text comes back as it is."""
    return _render(to or lang(), s) if isinstance(s, str) and not isinstance(s, Verbatim) else s


_ES = re.compile(r"\b(?:el|la|los|las|del|de|con|por|para|una?|que|se|es|no|sin|según|y)\b", re.I)
_EN = re.compile(r"\b(?:the|of|and|with|is|are|for|this|which|by|from|not|was|were|an?|to|in)\b", re.I)


def other_language(text: str, to: str | None = None) -> bool:
    """A reply written in the language that was not chosen. Short texts and quotations do not decide."""
    es, en = len(_ES.findall(text)), len(_EN.findall(text))
    mine, theirs = (en, es) if (to or lang()) == "en" else (es, en)
    return theirs >= 8 and theirs > 2 * mine


def day(d, to: str | None = None) -> str:
    """A date nobody reads the wrong way round."""
    return f"{d:%Y-%m-%d}" if (to or lang()) == "en" else f"{d:%d/%m/%Y}"


def tr_deep(node, keep=(), to: str | None = None):
    """Every sentence and label of a structure. Codes in lower case, and what is under a key of keep, stay as they are."""
    if isinstance(node, dict):
        return {k: v if k in keep else tr_deep(v, keep, to) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [tr_deep(v, keep, to) for v in node]
    return tr(node, to) if isinstance(node, str) and (" " in node or node[:1].isupper()) else node


def tr_lines(text: str, to: str | None = None) -> str:
    """A reply written by HORUS, line by line, keeping its Markdown marks."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"^(\s*(?:[-*]\s+|#+\s+|\d+\.\s+|\*\*)?)(.*?)(\*\*)?$", line)
        body = m[2]
        said = body if _exactly(_book(to or lang())[0], body or " ") else " ".join(tr(p, to) for p in re.split(r"(?<=[.?!])\s+", body))
        said = tr(body, to) if said == body else said
        out.append(m[1] + said + (m[3] or ""))
    return "\n".join(out)
