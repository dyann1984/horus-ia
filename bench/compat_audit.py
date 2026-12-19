"""Compatibility audit for the official build (Python 3.12, serve container limits).

Static checks only (no Python 3.12 interpreter is installed on this machine):
1. every project .py parses with the Python 3.12 grammar (ast feature_version);
2. no standard-library names added after 3.12 are used;
3. the serve entry point imports only the standard library, the pinned requirements and project modules;
4. no network, subprocess or file-system writes inside the PTAH engine (it runs in the serve container).
"""
from __future__ import annotations

import ast
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".venv", ".git", "bench/results", "__pycache__"}
# stdlib names introduced in 3.13+ (subset relevant here)
NEWER = {"copy.replace", "warnings.deprecated", "PythonFinalizationError", "os.process_cpu_count",
         "base64.z85encode", "math.fma", "random.binomialvariate", "queue.ShutDown", "glob.translate"}
PINNED = {"openai", "websockets"}
ENGINE_FORBIDDEN = {"socket", "subprocess", "urllib", "http", "requests", "shutil", "tempfile", "asyncio"}


def py_files():
    for base, dirs, files in os.walk(ROOT):
        rel = os.path.relpath(base, ROOT).replace("\\", "/")
        if any(rel == s or rel.startswith(s + "/") for s in SKIP):
            dirs[:] = []
            continue
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(base, f)


def main():
    report = {"syntax_3_12": [], "newer_stdlib": [], "engine_imports": {}, "serve_imports": [], "files": 0}
    local = {os.path.splitext(f)[0] for f in os.listdir(ROOT) if f.endswith(".py")} | {
        d for d in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, d, "__init__.py"))}  # ptah, thoth, ...
    stdlib = set(sys.stdlib_module_names)
    for path in py_files():
        report["files"] += 1
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        src = open(path, encoding="utf-8").read()
        try:
            tree = ast.parse(src, feature_version=(3, 12))
        except SyntaxError as exc:
            report["syntax_3_12"].append(f"{rel}: {exc}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                name = f"{node.value.id}.{node.attr}"
                if name in NEWER:
                    report["newer_stdlib"].append(f"{rel}: {name}")
            if isinstance(node, ast.Name) and node.id in NEWER:
                report["newer_stdlib"].append(f"{rel}: {node.id}")
        if rel.startswith("ptah/"):
            mods = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods.add(node.module.split(".")[0])
            report["engine_imports"][rel] = sorted(mods)
            bad = mods & ENGINE_FORBIDDEN
            if bad or "open(" in src:
                report.setdefault("engine_violations", []).append(f"{rel}: {sorted(bad)} open={'open(' in src}")
        if "/" not in rel and not rel.startswith("test"):
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module.split(".")[0]]
                for n in names:
                    if n not in stdlib and n not in PINNED and n not in local:
                        report["serve_imports"].append(f"{rel}: {n}")
    report["ok"] = not (report["syntax_3_12"] or report["newer_stdlib"] or report["serve_imports"]
                        or report.get("engine_violations"))
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
