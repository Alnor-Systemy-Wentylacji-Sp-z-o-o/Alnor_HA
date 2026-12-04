"""Build manual-install and Marketplace/HACS archives from the same payload."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def integration_files() -> list[Path]:
    """Keep development environments and tests out of distributed packages."""
    files = [
        *ROOT.glob("*.py"),
        *[ROOT / name for name in (
            "manifest.json", "strings.json", "icons.json", "services.yaml",
            "README.md", "README_PL.md", "TESTING_HA.md", "DISTRIBUTION.md", "LICENSE", "ASSETS_LICENSE.md",
        )],
        *(ROOT / "translations").glob("*.json"),
        *(ROOT / "brand").rglob("*"),
        *(ROOT / "pyalnor").glob("*.py"), ROOT / "pyalnor/LICENSE",
        *(ROOT / "frontend").glob("*.py"), ROOT / "frontend/README.md",
        *(ROOT / "frontend/assets").rglob("*"),
    ]
    return sorted({path for path in files if path.is_file()
                   and "__pycache__" not in path.parts and path.suffix != ".pyc"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-tag", default=os.environ.get("RELEASE_TAG") or None,
                        help="Require the tag to match manifest.json (optional v prefix).")
    parser.add_argument("--stage-path", type=Path,
                        help="Also copy the payload to a new .cache directory for hassfest.")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    version, domain = manifest["version"], manifest["domain"]
    if not re.fullmatch(r"[a-z0-9_-]+", domain) or hacs["filename"] != f"{domain}.zip":
        parser.error("The Marketplace asset must be named <domain>.zip")
    if "/" in version or "\\" in version:
        parser.error("The manifest version cannot contain path separators")
    if args.release_tag is not None and args.release_tag not in {version, f"v{version}"}:
        parser.error("Release tag does not match manifest.json version")
    stage = None
    if args.stage_path is not None:
        stage = args.stage_path.resolve()
        cache = (ROOT / ".cache").resolve()
        if not stage.is_relative_to(cache) or stage == cache:
            parser.error("Staging must use a subdirectory of this repository's .cache")
        if stage.exists() and any(stage.iterdir()):
            parser.error("Staging directory must be new or empty; existing files will not be deleted")
    files = integration_files()
    for required in ("LICENSE", "ASSETS_LICENSE.md"):
        if ROOT / required not in files:
            parser.error(f"Missing publication file: {required}")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with (
        ZipFile(output / f"alnor-{version}.zip", "w", compression=ZIP_DEFLATED) as manual,
        ZipFile(output / hacs["filename"], "w", compression=ZIP_DEFLATED) as marketplace,
    ):
        for path in files:
            name = path.relative_to(ROOT).as_posix()
            manual.write(path, f"custom_components/{domain}/{name}")
            marketplace.write(path, name)
            if stage is not None:
                target = stage / "custom_components" / domain / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
    print(output / f"alnor-{version}.zip")
    print(output / hacs["filename"])


if __name__ == "__main__":
    main()
