"""Build an installable companion archive, without backend code or test files."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "alnor_frontend"
version = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]
out = ROOT / "dist" / f"alnor_frontend-{version}.zip"
out.parent.mkdir(exist_ok=True)
with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
    for path in sorted(COMPONENT.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            archive.write(path, path.relative_to(ROOT).as_posix())
    archive.write(ROOT / "README.md", "README.md")
print(out)
