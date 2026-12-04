"""Exercise release guards without contacting PyPI or mutating Git refs."""

from copy import deepcopy
import importlib.util
import io
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "library_release", ROOT / "scripts/check-library-release.py"
)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / ".cache").mkdir(exist_ok=True)

    def test_company_metadata(self):
        project = release.validate_metadata(ROOT / "pyalnor")
        self.assertRegex(project["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(project["license"], "MIT")

    def test_missing_company_or_wrong_license_is_rejected(self):
        with TemporaryDirectory(
            dir=ROOT / ".cache", prefix="release-policy-"
        ) as temporary:
            folder = Path(temporary)
            self.assertEqual(folder.resolve().parent, (ROOT / ".cache").resolve())
            for name in ("LICENSE", "README.md"):
                (folder / name).write_bytes((ROOT / "pyalnor" / name).read_bytes())
            original = (ROOT / "pyalnor/pyproject.toml").read_text(encoding="utf-8")
            version = release.validate_metadata(ROOT / "pyalnor")["version"]
            for source in (
                original.replace(
                    'maintainers = [{ name = "Alnor Systemy Wentylacji Sp. z o.o." }]',
                    "maintainers = []",
                ),
                original.replace('license = "MIT"', 'license = ""'),
                original.replace(
                    f'version = "{version}"', f'version = "{version}.dev1"'
                ),
                original.replace(release.REPOSITORY, "https://example.invalid"),
            ):
                with self.subTest(source=source[:60]):
                    (folder / "pyproject.toml").write_text(source, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        release.validate_metadata(folder)

    def test_branch_preview_is_allowed_without_publication(self):
        release.validate_selection("0.1.0", "0.1.0", "refs/heads/main", False)

    def test_publication_requires_exact_library_tag_and_version(self):
        release.validate_selection("0.1.0", "0.1.0", "refs/tags/pyalnor-v0.1.0", True)
        for requested, ref in (
            ("0.1.0", "refs/heads/main"),
            ("0.1.0", "refs/tags/v1.9.76"),
            ("0.1.0", "refs/tags/pyalnor-v0.2.0"),
            ("0.2.0", "refs/tags/pyalnor-v0.1.0"),
            (None, "refs/tags/pyalnor-v0.1.0"),
        ):
            with (
                self.subTest(requested=requested, ref=ref),
                self.assertRaises(ValueError),
            ):
                release.validate_selection("0.1.0", requested, ref, True)

    def test_foreign_tag_and_input_mismatch_fail_even_in_preview(self):
        for version, ref in (
            ("0.1.0", "refs/tags/v1.9.76"),
            ("0.2.0", "refs/heads/main"),
            ("$(echo injected)", "refs/heads/main"),
        ):
            with self.subTest(version=version, ref=ref), self.assertRaises(ValueError):
                release.validate_selection("0.1.0", version, ref, False)

    def test_tag_commit_must_match_checkout(self):
        with patch.object(
            release.subprocess, "check_output", side_effect=["abc\n", "abc\n"]
        ):
            release.validate_git_tag(ROOT, "0.1.0")
        with patch.object(
            release.subprocess, "check_output", side_effect=["abc\n", "def\n"]
        ):
            with self.assertRaises(ValueError):
                release.validate_git_tag(ROOT, "0.1.0")
        with patch.object(
            release.subprocess,
            "check_output",
            side_effect=subprocess.CalledProcessError(1, "git"),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                release.validate_git_tag(ROOT, "0.1.0")

    def test_artifacts_reject_stale_files_or_mismatched_metadata(self):
        project = release.validate_metadata(ROOT / "pyalnor")
        project["version"] = (
            "0.1.0"  # Fixed artifact fixture, independent of the next release.
        )
        with TemporaryDirectory(
            dir=ROOT / ".cache", prefix="release-artifacts-"
        ) as temporary:
            folder = Path(temporary)
            self.assertEqual(folder.resolve().parent, (ROOT / ".cache").resolve())
            prefix = "pyalnor-0.1.0"

            def create(source_version="0.1.0"):
                metadata = f"Name: pyalnor\nVersion: 0.1.0\nLicense-Expression: MIT\nAuthor: {release.COMPANY}\nMaintainer: {release.COMPANY}\n"
                metadata += "".join(
                    f"Project-URL: {key}, {value}\n"
                    for key, value in project["urls"].items()
                )
                with ZipFile(folder / f"{prefix}-py3-none-any.whl", "w") as archive:
                    archive.writestr(f"{prefix}.dist-info/METADATA", metadata)
                data = metadata.replace(
                    "Version: 0.1.0", f"Version: {source_version}"
                ).encode()
                with tarfile.open(folder / f"{prefix}.tar.gz", "w:gz") as archive:
                    member = tarfile.TarInfo(f"{prefix}/PKG-INFO")
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))

            create()
            release.validate_artifacts(folder, project)
            stale = folder / "pyalnor-0.0.9.tar.gz"
            stale.write_bytes(b"old artifact")
            with self.assertRaises(ValueError):
                release.validate_artifacts(folder, project)
            stale.unlink()
            create("0.2.0")
            with self.assertRaises(ValueError):
                release.validate_artifacts(folder, project)
            create()
            changed = deepcopy(project)
            changed["urls"]["Homepage"] += "/different"
            with self.assertRaises(ValueError):
                release.validate_artifacts(folder, changed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
