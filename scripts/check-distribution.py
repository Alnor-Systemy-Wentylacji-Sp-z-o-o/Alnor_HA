"""Check release installation layout and metadata; not a hassfest replacement."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/alnor_brdg_discovery"


def main() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    domain, version = manifest["domain"], manifest["version"]
    assert hacs["filename"] == f"{domain}.zip"
    assert hacs["zip_release"] is True and hacs["content_in_root"] is False
    assert re.fullmatch(r"\d{4}\.\d+\.\d+(?:b\d+)?", hacs["homeassistant"])
    assert manifest["codeowners"] and all(owner.startswith("@") for owner in manifest["codeowners"])
    assert all(manifest[key].startswith("https://") for key in ("documentation", "issue_tracker"))
    assert list(manifest) == ["domain", "name", *sorted(set(manifest) - {"domain", "name"})]
    assert manifest["requirements"] == ["pyalnor==0.1.0"]
    frontend = ast.parse((COMPONENT / "frontend/const.py").read_text(encoding="utf-8"))
    frontend_version = next(ast.literal_eval(node.value) for node in frontend.body
                            if isinstance(node, ast.Assign)
                            and any(isinstance(target, ast.Name) and target.id == "VERSION" for target in node.targets))
    assert version == frontend_version == json.loads((COMPONENT / "frontend/package.json").read_text(encoding="utf-8"))["version"]
    for filename in ("alnor-binding-panel.js", "alnor-ventilation-panel.js", "alnor-device-config.js", "alnor-fan-controls.js"):
        assert f'from "./alnor-localize.js?v={version}"' in (COMPONENT / "frontend/assets" / filename).read_text(encoding="utf-8")
    required = {
        "manifest.json", "__init__.py", "config_flow.py", "services.yaml", "LICENSE",
        "ASSETS_LICENSE.md", "frontend/__init__.py",
        "frontend/assets/alnor-frontend-lifecycle.js", "brand/icon.png", "translations/en.json",
        "frontend/assets/alnor-localize.js", "frontend/README.md", "firmware_messages.py",
    }
    prefix = f"custom_components/{domain}/"
    with (
        ZipFile(ROOT / "dist" / f"alnor-{version}.zip") as manual,
        ZipFile(ROOT / "dist" / hacs["filename"]) as marketplace,
    ):
        assert manual.testzip() is None and marketplace.testzip() is None
        names = marketplace.namelist()
        assert len(names) == len(set(names)), "Duplicate paths in archive"
        assert required <= set(names)
        assert all(name.startswith(prefix) for name in manual.namelist())
        assert {name.removeprefix(prefix) for name in manual.namelist()} == set(names)
        for name in names:
            path = PurePosixPath(name)
            assert not path.is_absolute() and ".." not in path.parts
            assert not set(path.parts) & {"tests", "tests_ha", "tests_adapter", "scripts", "node_modules", ".git", ".github", "__pycache__"}
            assert "pyalnor" not in path.parts, "Protocol source must come from the PyPI dependency"
            assert not any(part.startswith(".venv") for part in path.parts)
            payload = marketplace.read(name)
            assert payload == manual.read(prefix + name) == (COMPONENT / name).read_bytes(), f"Stale file: {name}"
        assert json.loads(marketplace.read("manifest.json"))["version"] == version
        assert json.loads(marketplace.read("manifest.json"))["requirements"] == ["pyalnor==0.1.0"]
    print(f"Distribution {version}: metadata, versions, both ZIP layouts and source contents OK")


if __name__ == "__main__":
    main()
