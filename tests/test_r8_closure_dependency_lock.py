"""R8C-NEW-05: every declared requirement must be satisfiable by the validated lock.

The clean-environment install (install.ps1) runs `pip install -r requirements*.txt -c
constraints-r8.txt`. A requirement whose range excludes the pinned version (av<17 vs the
validated av 18.1.1) or a requirement with no pin makes the install fail or drift from
the environment every gate ran on.
"""
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def _norm(name):
    return name.lower().replace("_", "-")


def _pins():
    pins = {}
    for line in (ROOT / "constraints-r8.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            assert _norm(name) not in pins, f"duplicate pin {name}"
            pins[_norm(name)] = version.strip()
    return pins


def test_every_requirement_is_pinned_and_satisfied_by_the_lock():
    pins = _pins()
    problems = []
    files = sorted(ROOT.glob("requirements*.txt"))
    assert files
    for file in files:
        for line in file.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if not line or line.startswith("-"):
                continue
            requirement = Requirement(line)
            version = pins.get(_norm(requirement.name))
            if version is None:
                problems.append(f"{file.name}: {requirement} has no pin")
            elif not requirement.specifier.contains(version, prereleases=True):
                problems.append(f"{file.name}: {requirement} excludes pinned {version}")
    assert not problems, problems


def test_installer_lines_outside_requirement_files_are_satisfied_too():
    pins = _pins()
    text = (ROOT / "install.ps1").read_text(encoding="utf-8")
    assert "faster-whisper>=1.1,<2" in text
    assert Requirement("faster-whisper>=1.1,<2").specifier.contains(pins["faster-whisper"])
