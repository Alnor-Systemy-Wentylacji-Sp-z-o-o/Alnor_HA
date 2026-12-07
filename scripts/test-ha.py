"""Run real HA fixtures against a disposable custom_components installation.

Staging also prevents the integration's root select.py from shadowing stdlib
select, and prevents pytest from importing the repository as a test package.
Run with the Python from the dedicated HA environment, from any working folder.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows-import-check", action="store_true",
                        help="Noncanonical Windows check; deny any Unix OS call. Linux CI remains required.")
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    work = ROOT / ".cache" / "ha-tests"
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=work) as temporary:
        stage = Path(temporary)
        component = stage / "custom_components" / "alnor_brdg_discovery"
        component.mkdir(parents=True)
        (component.parent / "__init__.py").touch()
        # Test exactly the files shipped in the ZIP. pyalnor must be resolved
        # from site-packages, never copied from its source project in this repo.
        payload = runpy.run_path(str(ROOT / "scripts/build-integration.py"))["integration_files"]()
        for path in payload:
            target = component / path.relative_to(ROOT / "custom_components/alnor_brdg_discovery")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        assert not (component / "pyalnor").exists()
        shutil.copytree(ROOT / "tests/ha", stage / "tests_ha",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "tests/ha" / "pytest.ini", stage / "pytest.ini")
        extra = args.pytest_args
        if extra[:1] == ["--"]:
            extra = extra[1:]
        command = [sys.executable, "-I", "-m", "pytest", "-c", "pytest.ini", *extra]
        if args.windows_import_check:
            if sys.platform != "win32":
                parser.error("--windows-import-check is for Windows only")
            print("NONCANONICAL: Windows import-only Unix guards; not a supported Linux HA run", flush=True)
            bootstrap = stage / "windows_check.py"
            bootstrap.write_text('''import runpy, sys, types, socket
# Windows asyncio implements socketpair with loopback TCP, whereas HA's
# fixture permits only Unix socket creation. Allow creation only inside the
# stdlib socketpair implementation; its connect guard still permits localhost.
original_socket = socket.socket
original_socketpair = socket.socketpair
def local_socketpair(*args, **kwargs):
    guarded_socket = socket.socket
    try:
        socket.socket = original_socket
        return original_socketpair(*args, **kwargs)
    finally:
        socket.socket = guarded_socket
socket.socketpair = local_socketpair
def unavailable(*args, **kwargs):
    raise RuntimeError("Unix OS operation reached: run the HA tests on Linux")
for name, attrs in {
    "fcntl": {"flock": unavailable, "LOCK_EX": 2, "LOCK_NB": 4},
    "resource": {"getrlimit": unavailable, "setrlimit": unavailable, "RLIMIT_NOFILE": 7},
}.items():
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
sys.argv = ["pytest", *sys.argv[1:]]
runpy.run_module("pytest", run_name="__main__")
''', encoding="utf-8")
            command = [sys.executable, "-I", str(bootstrap), "-c", "pytest.ini", *extra]
        print("HA tests: isolated custom_components installation; network disabled", flush=True)
        return subprocess.call(command, cwd=stage)


if __name__ == "__main__":
    raise SystemExit(main())
