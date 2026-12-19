"""Replay the frozen L audit with the new expected successful recovery."""
from pathlib import Path

source = Path("docs/mvc2-evaluation/audits/2026-12-16-a24/L_probe.py")
code = source.read_text(encoding="utf8")
assert 'run({},True)["preliminary"]' in code
code = code.replace('print("partial schema1 fallback",run({},True)["preliminary"])',
                    'assert not run({}).get("preliminary", False)')
exec(compile(code, str(source), "exec"), {"__file__": str(source), "__name__": "__main__"})
