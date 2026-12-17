"""Run with -B from the repository root. Verify saved review files separately from the code baseline."""
import hashlib
import json
import re
from pathlib import Path

audit = Path(__file__).resolve().parent
expected = json.loads((audit / 'records.json').read_text(encoding="utf-8"))
def sha(path):
    # The repository can be checked out with either CRLF or LF.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

actual = {p.name: sha(p) for p in audit.iterdir() if p.is_file() and p.name != "records.json"}
bad = sorted(k for k in set(expected) | set(actual) if expected.get(k) != actual.get(k))
if bad:
    raise SystemExit("Review files changed: " + ", ".join(bad))
for p in audit.glob("*.md"):
    for target in re.findall(r"\]\(([^)\s]+)\)", p.read_text(encoding="utf-8")):
        path = target.split("#")[0]
        if path and "://" not in path and not (audit / path).exists():
            raise SystemExit(f"Broken link in {p.name}: {target}")
print("Review files and links OK:", len(actual))
