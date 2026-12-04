"""Validate release metadata, selected Git tag and exact PyPI artifacts.

Read-only: does not create tags, contact PyPI or upload files.
"""

from __future__ import annotations

import argparse
from email.parser import Parser
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPANY = "Alnor Systemy Wentylacji Sp. z o.o."
REPOSITORY = "https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA"


def validate_metadata(folder: Path) -> dict:
    project = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    if project["name"] != "pyalnor" or not re.fullmatch(
        r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", project["version"]
    ):
        raise ValueError("Expected pyalnor with a final X.Y.Z release version")
    if project.get("license") != "MIT" or project.get("license-files") != ["LICENSE"]:
        raise ValueError("The approved MIT license and SPDX license-files are required")
    license_text = (folder / "LICENSE").read_text(encoding="utf-8")
    if COMPANY not in license_text or "MIT License" not in license_text:
        raise ValueError("LICENSE must contain the approved MIT company notice")
    for role in ("authors", "maintainers"):
        if not any(person.get("name") == COMPANY for person in project.get(role, [])):
            raise ValueError(f"Missing company {role}")
    for label in (
        "Homepage",
        "Documentation",
        "Source Code",
        "Bug Tracker",
        "Changelog",
    ):
        url = project.get("urls", {}).get(label, "")
        if url != REPOSITORY and not url.startswith(REPOSITORY + "/"):
            raise ValueError(f"Missing or incorrect company project URL: {label}")
    if project.get("requires-python") != ">=3.11" or project.get("dependencies") != [
        "aiohttp>=3.9,<4"
    ]:
        raise ValueError(
            "Review the Python/runtime dependency policy before publishing"
        )
    if "Private :: Do Not Upload" in project.get("classifiers", []):
        raise ValueError("Private publication blocker is present")
    if project.get("readme") != {"file": "README.md", "content-type": "text/markdown"}:
        raise ValueError("An explicit Markdown README is required")
    if not (folder / "README.md").read_text(encoding="utf-8").strip():
        raise ValueError("README must not be empty")
    return project


def validate_selection(
    version: str, requested: str | None, ref: str | None, require_tag: bool
) -> None:
    if requested is not None and requested != version:
        raise ValueError("Requested version does not match pyproject.toml")
    expected = f"refs/tags/pyalnor-v{version}"
    if require_tag and (requested is None or ref != expected):
        raise ValueError(
            f"Publishing requires version {version} and selecting tag {expected}"
        )
    if ref and ref.startswith("refs/tags/") and ref != expected:
        raise ValueError(f"The selected tag does not match {expected}")


def validate_git_tag(root: Path, version: str) -> None:
    """The selected release tag must identify this exact checkout."""

    def resolve(ref: str) -> str:
        return subprocess.check_output(
            ["git", "rev-parse", "--verify", ref], cwd=root, text=True, encoding="utf-8"
        ).strip()

    tag = resolve(f"refs/tags/pyalnor-v{version}^{{commit}}")
    if tag != resolve("HEAD"):
        raise ValueError("Release tag does not point to the checked-out commit")


def validate_artifacts(folder: Path, project: dict) -> None:
    version = project["version"]
    wheel = f"pyalnor-{version}-py3-none-any.whl"
    sdist = f"pyalnor-{version}.tar.gz"
    if {path.name for path in folder.iterdir()} != {wheel, sdist}:
        raise ValueError(
            "Release directory must contain exactly this version's wheel and sdist"
        )
    prefix = f"pyalnor-{version}"
    with ZipFile(folder / wheel) as archive:
        if archive.testzip() is not None:
            raise ValueError("Wheel CRC verification failed")
        wheel_metadata = archive.read(f"{prefix}.dist-info/METADATA").decode("utf-8")
    with tarfile.open(folder / sdist) as archive:
        metadata_file = archive.extractfile(f"{prefix}/PKG-INFO")
        if metadata_file is None:
            raise ValueError("Missing source-distribution metadata")
        source_metadata = metadata_file.read().decode("utf-8")
    for text in (wheel_metadata, source_metadata):
        metadata = Parser().parsestr(text)
        if metadata["Name"] != project["name"] or metadata["Version"] != version:
            raise ValueError("Built artifact name/version differs from pyproject.toml")
        if (
            metadata["License-Expression"] != "MIT"
            or metadata["Author"] != COMPANY
            or metadata["Maintainer"] != COMPANY
        ):
            raise ValueError("Built artifact has incorrect license/company metadata")
        urls = metadata.get_all("Project-URL", [])
        if any(f"{label}, {url}" not in urls for label, url in project["urls"].items()):
            raise ValueError("Built project URLs differ from source metadata")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=os.environ.get("RELEASE_VERSION"))
    parser.add_argument("--ref", default=os.environ.get("RELEASE_REF"))
    parser.add_argument(
        "--require-tag",
        action="store_true",
        default=os.environ.get("PUBLISH_REQUESTED") == "true",
    )
    parser.add_argument("--dist-dir", type=Path)
    args = parser.parse_args()
    try:
        project = validate_metadata(ROOT / "pyalnor")
        validate_selection(project["version"], args.version, args.ref, args.require_tag)
        if args.ref and args.ref.startswith("refs/tags/"):
            validate_git_tag(ROOT, project["version"])
        if args.dist_dir is not None:
            validate_artifacts(args.dist_dir, project)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as err:
        parser.exit(1, f"Release validation failed: {err}\n")
    print(
        f"pyalnor {project['version']}: metadata and release selection OK; upload not performed"
    )


if __name__ == "__main__":
    main()
