"""Modbus specifics of the located config errors (issue #19); the generic part (path / line lookup, formatting,
"did you mean", the ON / OFF boolean hint, ``ConfigError``) lives in ``sme_sim_common.config_errors`` (1.5.0,
sme-sim-common#23). This module provides the three hooks passed as ``config_errors=`` to ``make_base_app`` and
``run_validate`` (:data:`CONFIG_ERRORS`):

* ``locate``: model-level errors without a ``loc`` (address overlap, duplicate unit_id, ...) are located from the
  device / point / listener names in their message (:func:`loc_from_message`).
* ``hints``: protocol hints (addresses, register counts, unit ids, listener endpoints, ...) (:func:`hints`).
* ``extra``: one pass: pydantic stops at the first failing level (a bad point hides its device's template and every
  cross-device check; ``SimConfig`` itself raises one problem at a time). :func:`partial_problems` re-runs those
  checks best-effort on the items that do validate, so one ``validate`` / ``run`` / ``PUT /api/config`` reports as
  many independent errors as possible.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from sme_sim_common import config_errors as _common
from sme_sim_common.config_errors import ConfigError, LocatedError

__all__ = ["CONFIG_ERRORS", "ConfigError", "LocatedError", "format_errors", "hints", "load_file_checked",
           "loc_from_message", "locate_errors", "partial_problems"]


def _index(items: Any, key: str, value: str, last: bool = False) -> Optional[int]:
    if not isinstance(items, list):
        return None
    hits = [i for i, it in enumerate(items) if isinstance(it, dict) and str(it.get(key)) == value]
    return (hits[-1] if last else hits[0]) if hits else None


_DEV_POINT_RE = re.compile(r"^(?P<dev>[^/\s']+)/(?P<pt>[^:\s]+): ")
_UNIT_RE = re.compile(r"^listener '[^']+': unit_id \d+ used by both '[^']+' and '(?P<dev>[^']+)'")
_DEVICE_RE = re.compile(r"^device '(?P<dev>[^']+)'")
_LISTENER_RE = re.compile(r"^listener '(?P<lis>[^']+)'")
_DUP_DEV_RE = re.compile(r"^duplicate device name: \['(?P<dev>[^']+)'")
_DUP_LIS_RE = re.compile(r"^duplicate listener id: \['(?P<lis>[^']+)'")
_OWNER_RE = re.compile(r"^(?P<dev>[^/\s':]+): ")  # "<device>: unknown template ..." (sme-sim-common)


def loc_from_message(msg: str, data: Any) -> Tuple[Any, ...]:
    """A model-level error has no ``loc``: find the device / point / listener its message names."""
    if not isinstance(data, dict):
        return ()
    devices, listeners = data.get("devices"), data.get("listeners")

    def device(name: str, last: bool = False) -> Tuple[Any, ...]:
        i = _index(devices, "name", name, last)
        return () if i is None else ("devices", i)

    def listener(name: str, last: bool = False) -> Tuple[Any, ...]:
        i = _index(listeners, "id", name, last)
        return () if i is None else ("listeners", i)

    if m := _DEV_POINT_RE.match(msg):
        loc = device(m["dev"])
        if loc:
            j = _index(devices[loc[1]].get("points"), "name", m["pt"])
            if j is not None:
                loc += ("points", j)
        return loc
    if m := _UNIT_RE.match(msg):
        return device(m["dev"], last=True)
    if m := _DEVICE_RE.match(msg):
        return device(m["dev"])
    if m := _LISTENER_RE.match(msg):
        return listener(m["lis"])
    if m := _DUP_DEV_RE.match(msg):
        return device(m["dev"], last=True)
    if m := _DUP_LIS_RE.match(msg):
        return listener(m["lis"], last=True)
    if m := _OWNER_RE.match(msg):
        return device(m["dev"])
    return ()


# ------------------------------------------------------------------ hints

def hints(err: Dict[str, Any], loc: Sequence[Any], msg: str) -> Optional[str]:
    """Protocol hints, tried before common's generic ones ("did you mean", ON / OFF read as booleans)."""
    kind, last = err.get("type", ""), (loc[-1] if loc else None)
    if kind == "extra_forbidden" and last == "type" and "points" in loc:
        return "a point's data type is 'datatype:' ('type:' is for listeners and behaviors)"
    if last == "address" and kind in ("less_than_equal", "greater_than_equal", "int_parsing", "int_type"):
        return "addresses are 0-based protocol addresses 0..65535 (e.g. holding register 40001 = address 0)"
    if " overlaps " in msg:
        return ("move one of the points: a point occupies 1 address (16-bit), 2 (32-bit / float32), "
                "4 (64-bit) or count (string)")
    if "exceeds address" in msg:
        return "address + register count must stay within 0..65535"
    if "already used by" in msg and " bit " in msg:
        return "give each bit point of this register its own bit: 0..15"
    if "unit_id" in msg and "used by both" in msg:
        return "devices on the same listener need different unit_id values (1..247)"
    if "unknown template" in msg:
        return ("'templates' lists the known templates; user templates are loaded from --templates-dir, "
                "$SME_MODBUS_SIM_TEMPLATES and ~/.sme-modbus-sim/templates")
    if msg.startswith("duplicate device name"):
        return "device names must be unique"
    if msg.startswith("duplicate listener id"):
        return "listener ids must be unique"
    if "share the same host:port" in msg:
        return "give each TCP / UDP / TLS listener its own port (or host)"
    if "share the same port" in msg or "share the same link" in msg:
        return "each serial listener needs its own port / link"
    if "duplicate point names" in msg:
        return "point names must be unique within a device"
    return None


# ------------------------------------------------------------------ one pass (later-round checks)

def _dup_point_names(raw: Dict[str, Any]) -> Optional[str]:
    names = [p.get("name") for p in raw.get("points") or [] if isinstance(p, dict) and isinstance(p.get("name"), str)]
    dup = sorted({n for n in names if names.count(n) > 1})
    return f"device {raw.get('name')!r}: duplicate point names {dup}" if dup else None


def _stand_in(raw: Dict[str, Any]) -> Any:
    """A device that failed validation, reduced to what the name / unit_id checks need (``unit_id`` ``None``
    when invalid; no template or points, so nothing else is checked on it). ``None`` without a usable name."""
    from .config import DeviceConfig

    name, unit, lis = raw.get("name"), raw.get("unit_id"), raw.get("listeners")
    if not isinstance(name, str) or not name:
        return None
    if isinstance(unit, bool) or not isinstance(unit, int) or not 1 <= unit <= 247:
        unit = None
    if not (lis is None or (isinstance(lis, list) and all(isinstance(x, str) for x in lis))):
        lis = []  # unusable listener list: no unit_id / reference checks
    return DeviceConfig.model_construct(name=name, unit_id=unit, listeners=lis)


def partial_problems(data: Any) -> List[str]:
    """Cross-item problems of a configuration that did not validate, found on the parts that do.

    Each listener / device is validated on its own; :func:`sme_modbus_sim.config.config_problems` runs on the
    valid ones (template resolution, address layout, duplicate names, unit_id / endpoint clashes, listener
    references). For a device that fails validation, only checks that cannot be wrong on partial data run:
    its template name, duplicate point names, and (from the raw ``name`` / ``unit_id`` / ``listeners``, issue #45)
    duplicate device names and unit_id clashes. Never raises: malformed input yields fewer problems.
    """
    from .config import DeviceConfig, ListenerConfig, SimConfig, config_problems
    from .templates import get_template, registry

    if not isinstance(data, dict):
        return []
    out: List[str] = []
    try:
        raw_lis = data["listeners"] if "listeners" in data else [{"id": l.id} for l in SimConfig().listeners]
        raw_dev = data.get("devices") or []
        if not isinstance(raw_lis, list) or not isinstance(raw_dev, list):
            return []
        listeners, devices, complete = [], [], True
        for raw in raw_lis:
            try:
                listeners.append(ListenerConfig.model_validate(raw))
            except Exception:
                pass
        for raw in raw_dev:
            try:
                devices.append(DeviceConfig.model_validate(raw))
                continue
            except Exception:
                complete = False
            if not isinstance(raw, dict):
                continue
            stand_in = _stand_in(raw)
            if stand_in is not None:
                devices.append(stand_in)
            name, tpl = raw.get("name"), raw.get("template")
            if isinstance(name, str) and name and isinstance(tpl, str) and tpl and get_template(tpl) is None:
                out.append(f"{name}: unknown template {tpl!r} (known: {', '.join(registry.names())})")
            dup = _dup_point_names(raw)
            if dup:
                out.append(dup)
        known = [r["id"] for r in raw_lis if isinstance(r, dict) and isinstance(r.get("id"), str)]
        out[:0] = config_problems(listeners, devices, known_ids=known, complete=complete)
    except Exception:  # best effort: never hide the pydantic errors behind a crash here
        pass
    return out


# ------------------------------------------------------------------ entry points

#: ``config_errors=`` for ``make_base_app`` / ``run_validate`` (and common's ``locate_errors``)
CONFIG_ERRORS: Dict[str, Any] = {"locate": loc_from_message, "hints": hints, "extra": partial_problems}


def _model() -> type:
    from .config import SimConfig

    return SimConfig


def _tidy(errors: Sequence[LocatedError]) -> List[LocatedError]:
    """Errors in line order (unlocated ones last), without a ``<device>: `` message prefix that repeats the last
    path item (``devices[zz]: zz: unknown template ...`` -> ``devices[zz]: unknown template ...``) (issue #45)."""
    out = []
    for e in errors:
        m = re.search(r"\[([^\]]+)\]$", e.path or "")
        if m and e.message.startswith(f"{m[1]}: "):
            e = dataclasses.replace(e, message=e.message[len(m[1]) + 2:])
        out.append(e)
    return sorted(out, key=lambda e: (e.line is None, e.line or 0))


def locate_errors(exc: BaseException, text: Optional[str] = None) -> List[LocatedError]:
    """Common's ``locate_errors`` with the Modbus root model and hooks, in line order (:func:`_tidy`)."""
    return _tidy(_common.locate_errors(exc, text, model=_model(), **CONFIG_ERRORS))


def format_errors(exc: BaseException, text: Optional[str] = None, source: Optional[str] = None) -> List[str]:
    """One formatted line per error (``LocatedError.text``)."""
    return [e.text(source) for e in locate_errors(exc, text)]


def load_file_checked(path: Union[str, Path]):
    """Load a config file (``.json`` as JSON, anything else as YAML); YAML / JSON syntax and validation errors raise
    :class:`ConfigError`, one located line per error (``str()`` has no file name, ``.text(source)`` adds it)."""
    try:
        return _common.load_file_checked(path, _model(), **CONFIG_ERRORS)
    except ConfigError as e:
        raise ConfigError(_tidy(e.errors)) from e.__cause__


