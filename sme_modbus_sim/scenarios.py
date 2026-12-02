"""Scenario snapshots: the current value of every point, saved and restored as JSON (issue #21).

A snapshot is runtime state, never part of the YAML config::

    {"version": 1, "name": "full-load", "created": "2026-12-02T10:00:00+00:00",
     "fingerprint": "<16 hex>", "values": {"<device>": {"<point>": <value>}},
     "behaviors": {"<device>": {"<point>": "<behavior type>"}}}

Values are ``PointRuntime.json_value()`` (as ``/api/state`` shows them; NaN / not-implemented is ``null``).
``fingerprint`` is a hash of the set of ``device/point`` names, so restoring a snapshot taken with another
configuration warns. Restoring writes through ``Engine.set_points`` (not atomic): points that do not exist or
reject their value are skipped and listed; points driven by a behavior are written but listed in ``warnings``
because the behavior overwrites them on the next tick (they are not frozen).

Named scenarios are files ``<name>.json`` in :func:`scenarios_dir`: ``scenarios/`` next to the config file given
with ``-c``; ``~/.sme-modbus-sim/scenarios/`` when the bundled demo config (or no config) is used, so nothing is
ever written below the package directory.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import atomic_write_text

VERSION = 1
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_PKG = Path(__file__).resolve().parent


def scenarios_dir(config_path: Optional[str | Path]) -> Path:
    """Directory of the named scenarios for a run started with ``config_path`` (see module docstring)."""
    from .__main__ import DEFAULT_CONFIG, user_data_dir

    if config_path:
        p = Path(config_path).resolve()
        frozen = getattr(sys, "_MEIPASS", None)  # Windows exe: temporary extraction directory
        bundled = (p == DEFAULT_CONFIG.resolve() or _PKG in p.parents
                   or (frozen is not None and Path(frozen).resolve() in p.parents))
        if not bundled:
            return p.parent / "scenarios"
    return user_data_dir() / "scenarios"


def check_name(name: Any) -> str:
    if not isinstance(name, str) or not NAME_RE.match(name) or name in (".", ".."):
        raise ValueError("name: 1-64 characters of A-Z a-z 0-9 . _ -")
    return name


def fingerprint(engine) -> str:
    names = sorted(f"{d}/{p.name}" for d, dev in engine.devices.items() for p in dev.points)
    return hashlib.sha256("\n".join(names).encode("utf-8")).hexdigest()[:16]


def take(engine, name: Optional[str] = None) -> Dict[str, Any]:
    """Snapshot of all current point values."""
    values: Dict[str, Dict[str, Any]] = {}
    behaviors: Dict[str, Dict[str, str]] = {}
    for dname, dev in engine.devices.items():
        values[dname] = {p.name: p.json_value() for p in dev.points}
        b = {p.name: p.behavior_type for p in dev.points if p.behavior is not None}
        if b:
            behaviors[dname] = b
    snap: Dict[str, Any] = {"version": VERSION}
    if name:
        snap["name"] = name
    snap.update({"created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "fingerprint": fingerprint(engine), "values": values, "behaviors": behaviors})
    return snap


def validate(snap: Any) -> Dict[str, Any]:
    """Shape check of an uploaded snapshot; raises ``ValueError``."""
    if not isinstance(snap, dict):
        raise ValueError("a snapshot is a JSON object")
    if snap.get("version", VERSION) != VERSION:
        raise ValueError(f"unsupported snapshot version {snap.get('version')!r} (expected {VERSION})")
    values = snap.get("values")
    if not isinstance(values, dict) or not all(isinstance(v, dict) for v in values.values()):
        raise ValueError("values: expected {device: {point: value}}")
    return snap


def restore(engine, snap: Dict[str, Any]) -> Dict[str, Any]:
    """Write the snapshot's values; ``{"applied": N, "skipped": [...], "warnings": [str]}``."""
    validate(snap)
    warnings: List[str] = []
    fp = snap.get("fingerprint")
    if fp and fp != fingerprint(engine):
        warnings.append("the snapshot was taken with a different set of points (configuration fingerprint "
                        "differs): matching points are restored, the others are skipped")
    items = [{"device": d, "point": p, "value": v}
             for d, pts in snap["values"].items() for p, v in pts.items()]
    label = f"scenario {snap['name']!r}" if snap.get("name") else "snapshot"
    res = engine.set_points(items, atomic=False, source=f"{label} restored")
    for a in res["applied"]:
        p = engine._point(a["device"], a["point"])
        if p.behavior is not None:
            warnings.append(f"{a['device']}/{a['point']}: driven by behavior {p.behavior_type!r}, "
                            "the restored value is overwritten on the next tick")
    return {"applied": len(res["applied"]), "skipped": res["skipped"], "warnings": warnings}


class ScenarioStore:
    """Named scenario files ``<name>.json`` in one directory (created on the first save)."""

    def __init__(self, directory: Path):
        self.dir = Path(directory)

    def path(self, name: str) -> Path:
        return self.dir / f"{check_name(name)}.json"

    def list(self, current_fp: Optional[str] = None) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        if not self.dir.is_dir():
            return out
        for f in sorted(self.dir.glob("*.json"), key=lambda x: x.name.lower()):
            if not NAME_RE.match(f.stem):
                continue
            entry: Dict[str, Any] = {"name": f.stem}
            try:
                snap = validate(json.loads(f.read_text(encoding="utf-8")))
                entry.update({"created": snap.get("created"),
                              "points": sum(len(v) for v in snap["values"].values()),
                              "fingerprint": snap.get("fingerprint")})
                if current_fp is not None:
                    entry["matches"] = snap.get("fingerprint") == current_fp
            except (OSError, ValueError) as e:
                entry["error"] = str(e)
            out.append(entry)
        return out

    def load(self, name: str) -> Dict[str, Any]:
        p = self.path(name)
        if not p.is_file():
            raise KeyError(f"scenario {name!r} not found")
        try:
            return validate(json.loads(p.read_text(encoding="utf-8")))
        except ValueError as e:
            raise ValueError(f"{p.name}: {e}") from None

    def save(self, name: str, snap: Dict[str, Any], overwrite: bool = False) -> Path:
        p = self.path(name)
        if p.exists() and not overwrite:
            raise FileExistsError(f"scenario {name!r} already exists (set overwrite to replace it)")
        p.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(p, json.dumps({**snap, "name": name}, indent=2, ensure_ascii=False) + "\n")
        return p

    def delete(self, name: str) -> None:
        p = self.path(name)
        if not p.is_file():
            raise KeyError(f"scenario {name!r} not found")
        p.unlink()
