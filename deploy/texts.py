"""Every Spanish text of the service, read from its source. `python deploy/texts.py` prints one JSON string per line;
`python deploy/texts.py write` rebuilds web/i18n/en.json and es.json from amonra/locale.
An f-string becomes a pattern: f"{n} pasos con unidades" is "{0} pasos con unidades"."""
from __future__ import annotations

import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP = {"claims.py", "reader.py", "security.py", "config.py", "store.py"}


def natural(s: str) -> bool:
    t = re.sub(r"\{\d+\}", " ", s).strip()
    if not re.search(r"[^\W\d_]{2,}", t) or re.search(r"\\[bdswW]|\(\?|^https?:|^[a-z0-9_./-]+$|\.(?:json|py|md|csv)$", t):
        return False
    return bool(re.search(r"[áéíóúñ¿¡ÁÉÍÓÚÑ]", t) or re.match(r"[A-ZÁ-Ú]", t) or " " in t)


def texts(path: pathlib.Path) -> list[str]:
    tree, out, skip = ast.parse(path.read_text(encoding="utf8")), [], set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr):
            skip.add(id(n.body[0].value))
        if isinstance(n, ast.JoinedStr):
            skip |= {id(v) for v in n.values}
        if isinstance(n, ast.Call) and ast.unparse(n.func).startswith("re."):
            skip |= {id(a) for a in ast.walk(n)}
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        s = None
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value
        elif isinstance(n, ast.JoinedStr):
            k, s = 0, ""
            for v in n.values:
                if isinstance(v, ast.Constant):
                    s += v.value
                else:
                    s, k = s + f"{{{k}}}", k + 1
        if s and natural(s):
            out.append(s.strip())
    return list(dict.fromkeys(out))


def catalogue(name: str) -> str:
    """What the page downloads: amonra/locale/<name>.*.txt as one JSON."""
    sys.path.insert(0, str(ROOT))
    from amonra.i18n import entries
    return json.dumps(entries(name), ensure_ascii=False, indent=0) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    if sys.argv[1:] == ["write"]:
        for name in ("en", "es"):
            (ROOT / "web" / "i18n" / f"{name}.json").write_text(catalogue(name), encoding="utf8", newline="\n")
        from amonra.i18n import labels
        (ROOT / "web" / "i18n" / "labels.json").write_text(json.dumps({k: es for k, (es, _) in labels().items()}, ensure_ascii=False, indent=0) + "\n", encoding="utf8", newline="\n")
        sys.exit()
    seen: set = set()
    for f in sorted((ROOT / "amonra").rglob("*.py")):
        new = [t for t in texts(f) if t not in seen] if f.name not in SKIP else []
        seen.update(new)
        if new:
            print(f"## {f.name}\n" + "\n".join(json.dumps(t, ensure_ascii=False) for t in new))
