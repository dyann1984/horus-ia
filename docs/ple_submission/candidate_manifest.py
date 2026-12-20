"""Candidate manifest using the official kit's own functions (kit.artifacts.from_ls_tree / harness_tree /
harness_files) on committed trees: the digest the PLE server would compute for each commit."""
import json
import subprocess
import sys

sys.path.insert(0, r"D:\PLE-OFICIAL\ple")
from kit import artifacts as ka  # noqa: E402

REPO = r"D:\HORUS IA"
out = {"generated_by": "kit.artifacts.harness_tree (google-research/ple 5cf736f) over git ls-tree -r -l -z",
       "candidates": {}}
for label, ref in (("v6-osiris", "v6-osiris"), ("ple-readiness (V5 AMUN baseline)", "ple-readiness")):
    commit = subprocess.run(["git", "-C", REPO, "rev-parse", ref], capture_output=True, text=True,
                            check=True).stdout.strip()
    raw = subprocess.run(["git", "-C", REPO, "ls-tree", "-r", "-l", "-z", commit], capture_output=True,
                         check=True).stdout
    entries = ka.from_ls_tree(raw)
    files = ka.harness_files(entries) or {}
    sizes = {e.path: e.size for e in entries}
    yaml = subprocess.run(["git", "-C", REPO, "show", f"{commit}:submission.yaml"], capture_output=True, text=True,
                          check=True).stdout
    out["candidates"][label] = {
        "commit": commit,
        "harness_tree": ka.harness_tree(entries),
        "harness_files": len(files),
        "harness_bytes": sum(sizes.get(p) or 0 for p in files),
        "required_root_files": {f: f in files for f in ("submission.yaml", "serve.py", "harness.py", "LICENSE",
                                                         "requirements.txt")},
        "artifacts_dir_present": any(ka.bundle_excluded(e.path) for e in entries),
        "submission_yaml": [l for l in yaml.splitlines() if l and not l.startswith("#")],
        "largest_files": sorted(((sizes.get(p) or 0, p) for p in files), reverse=True)[:5],
    }
print(json.dumps(out, indent=2, ensure_ascii=False))
