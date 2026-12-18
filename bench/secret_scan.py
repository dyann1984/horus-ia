"""Fails (exit 1) if a tracked file holds something shaped like a credential. Prints paths and lines only,
never the matched text.

    python bench/secret_scan.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from phoenix.guard import SECRET  # noqa: E402

ALLOW = {"tests/test_phoenix.py"}  # builds fake keys at run time, holds no literal key


def main() -> int:
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True,
                           check=True).stdout.split("\n")
    hits = []
    for path in filter(None, files):
        if path in ALLOW or not os.path.isfile(path) or os.path.getsize(path) > 5_000_000:
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    if SECRET.search(line):
                        hits.append(f"{path}:{n}")
        except (UnicodeDecodeError, OSError):
            continue
    print("\n".join(hits) if hits else "secret scan: no credential-shaped strings in tracked or new files")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
