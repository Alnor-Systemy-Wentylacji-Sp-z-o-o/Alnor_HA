"""Measure standalone library tests, excluding HA adapter tests and test helpers."""
import asyncio  # Load networking before the integration select.py can shadow it.
from pathlib import Path
import runpy
import sys
import coverage
import json

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "pyalnor"
OUTPUT = ROOT / "htmlcov" / "library"
sys.path.insert(0, str(ROOT))
cov = coverage.Coverage(
    branch=True,
    data_file=str(ROOT / ".coverage.library"),
    include=[str(path) for path in LIBRARY.glob("*.py")],
)
cov.start()
try:
    try:
        runpy.run_path(str(LIBRARY / "scripts" / "test.py"), run_name="__main__")
    except SystemExit as result:
        if result.code:
            raise
finally:
    cov.stop()
    cov.save()
    cov.report(show_missing=True)
    cov.html_report(directory=str(OUTPUT))
    cov.json_report(outfile=str(OUTPUT / "coverage.json"))
totals = json.loads((OUTPUT / "coverage.json").read_text(encoding="utf-8"))["totals"]
if totals["missing_lines"] or totals["missing_branches"]:
    raise SystemExit("Library coverage must be 100% of statements and branches")
print(f"HTML report: {OUTPUT / 'index.html'}")
