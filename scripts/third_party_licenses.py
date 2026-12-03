"""Collect the full license texts of everything a SME ModbusSim distribution ships.

Writes one plain-text file (THIRD-PARTY-LICENSES.txt) with, in this order:

1. SME ModbusSim itself (LICENSE) and the vendored SunSpec model definitions (Apache-2.0);
2. every runtime dependency, resolved transitively from requirements.txt for the platform this runs
   on (environment markers evaluated, extras followed): name, version, license, home page, and every
   license-like file the distribution installs, including whole ``licenses/`` and ``sboms/``
   directories under ``.dist-info`` (httptools' ``licenses/vendor``, pydantic_core / watchfiles SBOMs);
   a distribution whose wheel ships no license file gets the upstream text kept in scripts/licenses/<name>.txt
   (pyserial);
3. ``--extra-dist`` distributions, without their requirements (``pyinstaller`` for the bootloader embedded in
   the Windows exe; the other build tools are not shipped);
4. the CPython license (LICENSE.txt of the running interpreter), which also covers the third-party
   components bundled with CPython (OpenSSL, libffi, zlib, bzip2, xz, SQLite, Tcl/Tk, ...).

Only the standard library is needed (plus ``packaging``, or pip's vendored copy), so it also runs in the
Docker builder stage. Run it on the platform of the distribution: the dependency set differs (uvloop on
Linux, colorama on Windows).

    python scripts/third_party_licenses.py -o build/third-party/THIRD-PARTY-LICENSES.txt
    python scripts/third_party_licenses.py --prefix /install -o /licenses/THIRD-PARTY-LICENSES.txt
    python scripts/third_party_licenses.py --extra-dist pyinstaller -o ...
"""

from __future__ import annotations

import argparse
import re
import sys
import sysconfig
from email.message import Message
from importlib import metadata
from pathlib import Path

try:
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
except ImportError:  # pragma: no cover - the Docker builder has pip but not packaging
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parent.parent
RULE = "=" * 78
LICENSE_FILE = re.compile(r"(^|/)(LICEN[CS]E|COPYING|NOTICE|AUTHORS|COPYRIGHT)[^/]*$", re.IGNORECASE)
LICENSE_DIRS = ("/licenses/", "/sboms/")
FALLBACK_DIR = Path(__file__).resolve().parent / "licenses"


def _search_path(prefix: str | None) -> list[str]:
    path = list(sys.path)
    if prefix:
        scheme_vars = {"base": prefix, "platbase": prefix}
        extra = {sysconfig.get_path("purelib", vars=scheme_vars), sysconfig.get_path("platlib", vars=scheme_vars)}
        path = sorted(extra) + path
    return path


def _distributions(path: list[str]) -> dict[str, metadata.Distribution]:
    found: dict[str, metadata.Distribution] = {}
    for dist in metadata.distributions(path=path):
        name = dist.metadata["Name"]
        if name:
            found.setdefault(canonicalize_name(name), dist)  # first on the path wins, like import
    return found


def _read_requirements(path: Path) -> list[Requirement]:
    reqs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            reqs.append(Requirement(line))
    return reqs


def _wanted(req: Requirement, extras: set[str]) -> bool:
    if req.marker is None:
        return True
    return any(req.marker.evaluate({"extra": extra}) for extra in (extras or {""}))


def resolve(roots: list[Requirement], dists: dict[str, metadata.Distribution]) -> list[metadata.Distribution]:
    """Transitive closure of ``roots`` over the installed distributions, sorted by name."""
    seen: dict[str, set[str]] = {}
    queue = [(r, set()) for r in roots if _wanted(r, set())]
    while queue:
        req, _ = queue.pop()
        key = canonicalize_name(req.name)
        if key not in dists:
            raise SystemExit(f"third_party_licenses: {req.name} is required but not installed")
        extras = set(req.extras)
        if key in seen and extras <= seen[key]:
            continue
        seen.setdefault(key, set()).update(extras)
        for spec in dists[key].requires or []:
            sub = Requirement(spec)
            if _wanted(sub, seen[key]):
                queue.append((sub, set()))
    return sorted((dists[k] for k in seen), key=lambda d: canonicalize_name(d.metadata["Name"]))


def _license_of(meta: Message) -> str:
    expr = meta.get("License-Expression")
    if expr:
        return expr
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if classifiers:
        return "; ".join(classifiers)
    text = (meta.get("License") or "").strip()
    return text.splitlines()[0][:80] if text else "UNKNOWN"


def _home_of(meta: Message) -> str:
    if meta.get("Home-page"):
        return meta["Home-page"]
    for url in meta.get_all("Project-URL") or []:
        label, _, link = url.partition(",")
        if label.strip().lower() in ("homepage", "home", "source", "repository", "source code"):
            return link.strip()
    return ""


def _license_files(dist: metadata.Distribution) -> list[tuple[str, str]]:
    out = []
    for f in dist.files or []:
        posix = "/" + str(f).replace("\\", "/")
        if ".dist-info/" not in posix and ".egg-info/" not in posix:
            continue  # only files the wheel declares as metadata, not e.g. a package's own LICENSE module
        if any(d in posix for d in LICENSE_DIRS) or LICENSE_FILE.search(posix):
            located = Path(f.locate())
            if located.is_file():
                out.append((str(f).replace("\\", "/"), located.read_text(encoding="utf-8", errors="replace")))
    fallback = FALLBACK_DIR / f"{canonicalize_name(dist.metadata['Name'])}.txt"
    if not out and fallback.is_file():
        out.append((f"scripts/licenses/{fallback.name} (upstream LICENSE)", fallback.read_text(encoding="utf-8")))
    return sorted(out)


def _section(title: str, header: list[str], files: list[tuple[str, str]]) -> str:
    parts = [RULE, title, RULE, *header, ""]
    if not files:
        parts.append("(no license file shipped; see the license and home page above)\n")
    for name, text in files:
        parts += [f"----- {name} -----", text.rstrip("\n"), ""]
    return "\n".join(parts) + "\n"


def _python_license() -> tuple[str, str] | None:
    for candidate in (Path(sys.base_prefix) / "LICENSE.txt", Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"):
        if candidate.is_file():
            return (candidate.name, candidate.read_text(encoding="utf-8", errors="replace"))
    return None


def build(requirements: Path, prefix: str | None, extra_dists: list[str]) -> str:
    dists = _distributions(_search_path(prefix))
    runtime = resolve(_read_requirements(requirements), dists)
    missing = [n for n in extra_dists if canonicalize_name(n) not in dists]
    if missing:
        raise SystemExit(f"third_party_licenses: --extra-dist {', '.join(missing)} is not installed")
    extras = [d for d in (dists[canonicalize_name(n)] for n in extra_dists) if d not in runtime]

    out = [
        "THIRD-PARTY LICENSES of SME ModbusSim\n",
        "Generated by scripts/third_party_licenses.py for "
        f"{sys.platform} / Python {sys.version.split()[0]}. See THIRD-PARTY-NOTICES for the summary.\n\n",
    ]
    out.append(_section("SME ModbusSim (MIT)", [], [("LICENSE", (ROOT / "LICENSE").read_text(encoding="utf-8"))]))
    sunspec = ROOT / "sme_modbus_sim" / "data" / "sunspec" / "LICENSE"
    out.append(_section(
        "SunSpec model definitions (Apache-2.0)",
        ["Vendored in sme_modbus_sim/data/sunspec/ from https://github.com/sunspec/models (no NOTICE upstream)."],
        [("sme_modbus_sim/data/sunspec/LICENSE", sunspec.read_text(encoding="utf-8"))],
    ))
    for dist in runtime + extras:
        meta = dist.metadata
        header = [f"Version: {meta['Version']}", f"License: {_license_of(meta)}", f"Home page: {_home_of(meta)}"]
        if dist in extras:
            header.append("Included as: bootloader / runtime code embedded by the build tool")
        out.append(_section(f"{meta['Name']} {meta['Version']}", header, _license_files(dist)))
    py = _python_license()
    out.append(_section(
        f"Python {sys.version.split()[0]} (PSF-2.0)",
        ["The interpreter and standard library; LICENSE.txt also lists the third-party components bundled with",
         "CPython (OpenSSL, libffi, zlib, bzip2, xz, SQLite, Tcl/Tk, ...)."],
        [py] if py else [],
    ))
    return "".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-r", "--requirements", type=Path, default=ROOT / "requirements.txt")
    ap.add_argument("--prefix", help="also look for distributions installed with `pip install --prefix PREFIX`")
    ap.add_argument("--extra-dist", action="append", default=[], help="add a distribution (and its requirements)")
    ap.add_argument("-o", "--output", type=Path, required=True)
    args = ap.parse_args(argv)
    text = build(args.requirements, args.prefix, args.extra_dist)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.output} ({text.count(RULE) // 2} sections)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
