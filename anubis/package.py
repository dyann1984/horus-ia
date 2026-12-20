"""ZIP packages of technical deliverables, with a manifest a reviewer can check.

`build_zip` takes {member path: bytes}, refuses unsafe paths (absolute, drive letters, '..', backslashes,
duplicates that differ only in case), writes members in a fixed order with a fixed timestamp (the same inputs
give the same bytes), adds MANIFEST.json (size and SHA-256 per member) unless told not to, and checks the
result with AEGIS GATE 6 (ptah.deliverables), including each member that is itself a docx/xlsx/ifc/pdf/zip.
"""
from __future__ import annotations

import hashlib
import io
import json
import posixpath
import re
import zipfile

from ptah import deliverables

MAX_TOTAL = 300 << 20
STAMP = (2026, 1, 1, 0, 0, 0)
STORED_EXT = ("zip", "png", "jpg", "jpeg", "gif", "docx", "xlsx", "xlsm", "pdf")


def safe_member(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("member names must be non-empty strings")
    if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValueError(f"unsafe member path {name!r} (use relative paths with '/')")
    norm = posixpath.normpath(name)
    if norm.startswith("..") or "/../" in f"/{norm}/" or norm in (".", ""):
        raise ValueError(f"unsafe member path {name!r}")
    if any(ord(c) < 32 for c in norm):
        raise ValueError(f"control characters in member path {name!r}")
    return norm


def build_zip(members: dict, *, manifest: bool = True, meta: dict | None = None) -> tuple[bytes, dict]:
    if not isinstance(members, dict) or not members:
        raise ValueError("give at least one member")
    clean, seen = {}, {}
    for name, data in members.items():
        n = safe_member(name)
        if n.lower() in seen:
            raise ValueError(f"{name!r} and {seen[n.lower()]!r} differ only in case")
        seen[n.lower()] = name
        if isinstance(data, str):
            data = data.encode("utf-8")
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError(f"member {name!r} must be bytes or text")
        clean[n] = bytes(data)
    if sum(len(v) for v in clean.values()) > MAX_TOTAL:
        raise ValueError(f"members exceed {MAX_TOTAL} bytes")
    entries = [{"path": n, "bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in sorted(clean.items())]
    if manifest:
        if "MANIFEST.json" in clean:
            raise ValueError("MANIFEST.json is written by the packager; do not pass one")
        clean["MANIFEST.json"] = json.dumps({"files": entries, **({"meta": meta} if meta else {})}, indent=2,
                                            ensure_ascii=False, sort_keys=True).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in sorted(clean):
            info = zipfile.ZipInfo(n, date_time=STAMP)
            info.compress_type = zipfile.ZIP_STORED if n.rsplit(".", 1)[-1].lower() in STORED_EXT \
                else zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, clean[n])
    data = buf.getvalue()
    return data, {"bytes": len(data), "files": entries, "gate6": check_zip(data)}


def check_zip(data: bytes) -> dict:
    """GATE 6 on the archive and on every member of a checked type; a member's FAIL fails the package."""
    top = deliverables.binary_integrity("package.zip", len(data), data)
    out = {"status": top["status"], "findings": list(top.get("findings") or []), "members": {}}
    if top["status"] == "FAIL":
        return out
    z = zipfile.ZipFile(io.BytesIO(data))
    for info in z.infolist():
        ext = info.filename.rsplit(".", 1)[-1].lower()
        if ext in deliverables.BINARY_EXT and info.file_size <= 100 << 20:
            res = deliverables.binary_integrity(info.filename, info.file_size, z.read(info))
            out["members"][info.filename] = res["status"]
            if res["status"] == "FAIL":
                out["status"] = "FAIL"
                out["findings"] += [f"{info.filename}: {f}" for f in res.get("findings") or []]
            elif res["status"] == "UNKNOWN" and out["status"] == "PASS":
                out["status"] = "UNKNOWN"
        if ext == "json" and info.filename == "MANIFEST.json":
            try:
                man = json.loads(z.read(info))
                for f in man.get("files", []):
                    got = hashlib.sha256(z.read(f["path"])).hexdigest()
                    if got != f["sha256"]:
                        out["status"] = "FAIL"
                        out["findings"].append(f"manifest hash differs for {f['path']}")
            except (ValueError, KeyError, TypeError) as exc:
                out["status"] = "FAIL"
                out["findings"].append(f"MANIFEST.json unreadable or names a missing member: {exc}")
    return out
