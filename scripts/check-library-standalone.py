"""Test a built wheel using only tests shipped in the source distribution."""

import argparse
from pathlib import Path
import subprocess
import sys
import tarfile
import tomllib
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--dist-dir", type=Path, default=ROOT / "pyalnor/dist")
args = parser.parse_args()
DIST = args.dist_dir.resolve()
VERSION = tomllib.loads((ROOT / "pyalnor/pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
wheel = DIST / f"pyalnor-{VERSION}-py3-none-any.whl"
with TemporaryDirectory(prefix="pyalnor-standalone-") as temporary:
    folder = Path(temporary)
    with tarfile.open(DIST / f"pyalnor-{VERSION}.tar.gz") as archive:
        archive.extractall(folder, filter="data")
    project = folder / f"pyalnor-{VERSION}"
    installed = folder / "installed"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--target",
            str(installed),
            str(wheel),
        ],
        cwd=folder,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import sys, runpy, json
from pathlib import Path
import coverage
sys.path.insert(0, sys.argv[1])
cov = coverage.Coverage(branch=True, data_file=None,
    include=[str(p) for p in (Path(sys.argv[1]) / 'pyalnor').glob('*.py')])
cov.start()
import pyalnor
assert pyalnor.__file__.startswith(sys.argv[1]), pyalnor.__file__
assert 'homeassistant' not in sys.modules
try:
    runpy.run_path(sys.argv[2], run_name='__main__')
except SystemExit as result:
    if result.code:
        raise
finally:
    cov.stop()
cov.report(show_missing=True)
report = Path(sys.argv[1]).parent / 'coverage.json'
cov.json_report(outfile=str(report))
totals = json.loads(report.read_text(encoding='utf-8'))['totals']
assert totals['missing_lines'] == 0 and totals['missing_branches'] == 0, totals
""",
            str(installed),
            str(project / "scripts" / "test.py"),
        ],
        cwd=folder,
        check=True,
    )
print("Standalone wheel + source-distribution tests without integration: OK")
