"""License files and copyright holder (#67)."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOLDER = "smartedge-tech.com"


def test_license_copyright_holder():
    assert f"Copyright (c) 2026 {HOLDER}" in (ROOT / "LICENSE").read_text(encoding="utf-8")


def test_footer_copyright_follows_common():
    """The footer / About copyright is sme-sim-common's default (sme-sim-common#62): app.js does not override it,
    and that default names the copyright holder in every UI language."""
    js = (ROOT / "sme_modbus_sim" / "static" / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"^\s*copyright:", js, re.MULTILINE), "app.js should not override PRODUCT.copyright"
    import sme_sim_common

    shell = (Path(sme_sim_common.__file__).parent / "static" / "shell" / "shell.js").read_text(encoding="utf-8")
    defaults = re.findall(r'"shell\.footer\.copyright":\s*"([^"]+)"', shell)
    assert len(defaults) == 3 and all(HOLDER in d for d in defaults), defaults


def test_pyproject_license_metadata():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "MIT"
    assert not [c for c in project.get("classifiers", []) if c.startswith("License ::")]
    files = project["license-files"]
    assert {"LICENSE", "THIRD-PARTY-NOTICES", "sme_modbus_sim/data/sunspec/LICENSE"} <= set(files)
    for name in files:
        assert (ROOT / name).is_file(), name


def test_notices_cover_distributions():
    text = (ROOT / "THIRD-PARTY-NOTICES").read_text(encoding="utf-8")
    for needle in ("SunSpec", "PyInstaller", "CPython", "uvloop", "python:3.12-slim", "Debian",
                   "THIRD-PARTY-LICENSES.txt", HOLDER):
        assert needle in text, needle
    # every direct runtime dependency is listed
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        name = re.split(r"[\[<>=!~ ;]", line.strip(), maxsplit=1)[0]
        if name:
            assert re.search(rf"^\s+{re.escape(name)}\s", text, re.MULTILINE | re.IGNORECASE), name


def test_generator_collects_full_texts(tmp_path):
    out = tmp_path / "THIRD-PARTY-LICENSES.txt"
    subprocess.run(
        [sys.executable, "-m", "sme_sim_common.third_party_licenses", "-r", "requirements.txt",
         "--include", "SME ModbusSim (MIT)=LICENSE",
         "--include", "SunSpec model definitions (Apache-2.0)=sme_modbus_sim/data/sunspec/LICENSE",
         "--fallback-dir", "scripts/licenses", "--name", "SME ModbusSim", "-o", str(out)],
        check=True, cwd=ROOT,
    )
    text = out.read_text(encoding="utf-8")
    for needle in ("SME ModbusSim (MIT)", "SunSpec model definitions (Apache-2.0)", "fastapi ", "uvicorn ",
                   "pyserial ", "scripts/licenses/pyserial.txt", "sboms/", "PSF-2.0"):
        assert needle in text, needle
    assert "(no license file shipped" not in text
