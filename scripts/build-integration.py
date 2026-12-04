"""Build a single custom integration including UI assets and the bundled library."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
ROOT = Path(__file__).resolve().parents[1]
version = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["version"]
out = ROOT / "dist" / f"alnor-{version}.zip"
out.parent.mkdir(exist_ok=True)
files = [*ROOT.glob("*.py"), *[ROOT/name for name in (
    "manifest.json", "strings.json", "icons.json", "services.yaml", "README.md", "README_PL.md", "TESTING_HA.md")],
    *(ROOT/"translations").glob("*.json"), *(ROOT/"brand").rglob("*"),
    *(ROOT/"pyalnor").glob("*.py"), ROOT/"pyalnor/LICENSE", *(ROOT/"frontend").glob("*.py"),
    *(ROOT/"frontend/assets").rglob("*")]
with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
    for path in sorted(set(files)):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            archive.write(path, "custom_components/alnor_brdg_discovery/" + path.relative_to(ROOT).as_posix())
print(out)
