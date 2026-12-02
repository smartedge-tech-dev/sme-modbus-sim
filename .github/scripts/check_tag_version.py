"""Check that a release tag matches sme_modbus_sim.__version__ (used by release.yml).

Usage: python .github/scripts/check_tag_version.py v0.5.1

The tag without its leading "v" and __version__ are compared as PEP 440 versions,
so v0.1.0-rc1 matches __version__ = "0.1.0rc1". __version__ is read from the source
file without importing the package, so no runtime dependencies are needed.
"""

import re
import sys
from pathlib import Path

from packaging.version import InvalidVersion, Version

INIT = Path(__file__).resolve().parents[2] / "sme_modbus_sim" / "__init__.py"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    tag = argv[1]
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', INIT.read_text(encoding="utf-8"), re.M)
    if not match:
        print(f"::error::__version__ not found in {INIT}")
        return 1
    version = match.group(1)
    try:
        ok = tag.startswith("v") and Version(tag[1:]) == Version(version)
    except InvalidVersion:
        ok = False
    if not ok:
        print(f"::error::tag {tag} does not match __version__ = {version!r} (expected v{version})")
        return 1
    print(f"tag {tag} matches __version__ = {version!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
