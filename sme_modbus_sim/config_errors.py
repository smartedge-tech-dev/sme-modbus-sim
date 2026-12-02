"""Locatable config errors (issue #19): one line per error with a readable field path, the YAML line when it can
be found, and a short fix hint for common mistakes.

``devices.2.points.5.datatype`` (pydantic ``loc``) becomes ``devices[PCS-1].points[p_setpoint].datatype``: list
items are named by their ``name`` / ``id``. Line numbers come from re-composing the text with PyYAML
(``yaml.compose``) and walking the same path through the node tree (best effort: flow style, anchors and merge
keys may point at the enclosing item). Model-level errors without a ``loc`` (address overlap, duplicate unit_id,
...) are located from the device / point / listener names in their message. JSON text is YAML, so it gets
line numbers too; anything that cannot be located is printed without one.

One pass: pydantic stops at the first failing level (a bad point hides its device's template and every
cross-device check; ``SimConfig`` itself raises one problem at a time). :func:`partial_problems` re-runs those
checks best-effort on the items that do validate, so one ``validate`` / ``run`` / ``PUT /api/config`` reports as
many independent errors as possible.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import yaml
from pydantic import ValidationError

__all__ = ["ConfigError", "LocatedError", "locate_errors", "format_errors", "load_file_checked",
           "partial_problems"]


class LocatedError:
    """One config error: readable ``path``, pydantic ``loc_path`` (``devices.0.name``), 1-based ``line``,
    ``message`` (without pydantic's ``Value error, `` prefix) and an optional ``hint``."""

    __slots__ = ("path", "loc_path", "line", "column", "message", "hint")

    def __init__(self, message: str, path: str = "", loc_path: str = "", line: Optional[int] = None,
                 column: Optional[int] = None, hint: Optional[str] = None) -> None:
        self.path, self.loc_path, self.line, self.column = path, loc_path, line, column
        self.message, self.hint = message, hint

    def text(self, source: Optional[str] = None) -> str:
        """``<source>:<line>: <path>: <message> (hint: ...)``; without a source the location is ``line N: ``."""
        where = ""
        if source:
            where = f"{source}:{self.line}:" if self.line else f"{source}:"
            if self.line and self.column:
                where += f"{self.column}:"
            where += " "
        elif self.line:
            where = f"line {self.line}: "
        body = f"{self.path}: {self.message}" if self.path else self.message
        return where + body + (f" (hint: {self.hint})" if self.hint else "")


class ConfigError(ValueError):
    """A config that does not parse or validate; ``str()`` is one formatted line per error."""

    def __init__(self, errors: Sequence[LocatedError], source: Optional[str] = None) -> None:
        self.errors, self.source = list(errors), source
        super().__init__("\n".join(e.text(source) for e in self.errors))


# ------------------------------------------------------------------ path / line lookup

def _item_label(item: Any, index: int) -> str:
    if isinstance(item, dict):
        for key in ("name", "id"):
            v = item.get(key)
            if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v):
                return str(v)
    return str(index)


def _walk(data: Any, node: Any, loc: Sequence[Any]) -> Tuple[str, Optional[int]]:
    """Readable path and 1-based line of ``loc`` (the deepest node found gives the line)."""
    path, line = "", None
    for x in loc:
        if isinstance(data, list) and isinstance(x, int) and 0 <= x < len(data):
            path += f"[{_item_label(data[x], x)}]"
            data = data[x]
            if isinstance(node, yaml.SequenceNode) and x < len(node.value):
                node = node.value[x]
                line = node.start_mark.line + 1
            else:
                node = None
            continue
        if isinstance(x, int) and not isinstance(data, dict):
            path += f"[{x}]"  # list index without data (or past its end)
        else:
            path += f".{x}" if path else str(x)
        if isinstance(data, dict):
            data = next((v for k, v in data.items() if str(k) == str(x)), None)
        else:
            data = None
        if isinstance(node, yaml.MappingNode):
            hit = next(((k, v) for k, v in node.value if isinstance(k, yaml.ScalarNode) and k.value == str(x)), None)
            if hit:
                line, node = hit[0].start_mark.line + 1, hit[1]
                continue
        node = None
    return path, line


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


def _loc_from_message(msg: str, data: Any) -> Tuple[Any, ...]:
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

def _fields_at(loc: Sequence[Any]) -> List[str]:
    """Field names of the model that owns the last element of ``loc`` (for "did you mean" hints)."""
    from .config import (DeviceConfig, IdentificationConfig, ListenerConfig, PointConfig, SimConfig,
                         SimulationConfig)

    parent = [x for x in loc[:-1] if not isinstance(x, int)]
    model = {"points": PointConfig, "devices": DeviceConfig, "listeners": ListenerConfig,
             "simulation": SimulationConfig, "identification": IdentificationConfig}.get(
        parent[-1] if parent else "", SimConfig if not parent else None)
    if model is None:
        return []
    names = set(model.model_fields)
    names.update(f.alias for f in model.model_fields.values() if f.alias)
    return sorted(names)


def _hint(err: Dict[str, Any], loc: Sequence[Any], msg: str) -> Optional[str]:
    kind, last = err.get("type", ""), (loc[-1] if loc else None)
    if kind == "extra_forbidden" and isinstance(last, str):
        if last == "type" and "points" in loc:
            return "a point's data type is 'datatype:' ('type:' is for listeners and behaviors)"
        near = difflib.get_close_matches(last, _fields_at(loc), n=1, cutoff=0.75)
        if near:
            return f"did you mean '{near[0]}:'?"
        return None
    if isinstance(err.get("input"), bool) and kind in ("string_type", "literal_error"):
        return "YAML reads unquoted ON / OFF / yes / no as booleans; quote the value (e.g. \"ON\")"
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
        return "'templates' lists the built-in and user templates (user templates need --templates-dir)"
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


def partial_problems(data: Any) -> List[str]:
    """Cross-item problems of a configuration that did not validate, found on the parts that do.

    Each listener / device is validated on its own; :func:`sme_modbus_sim.config.config_problems` runs on the
    valid ones (template resolution, address layout, duplicate names, unit_id / endpoint clashes, listener
    references). For a device that fails validation, only checks that cannot be wrong on partial data run:
    its template name and duplicate point names. Never raises: malformed input yields fewer problems.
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

def locate_errors(exc: BaseException, text: Optional[str] = None) -> List[LocatedError]:
    """Turn a YAML syntax error or a pydantic ``ValidationError`` into :class:`LocatedError` items (``text`` = the
    config source, for line numbers). Other exceptions become one item with ``str(exc)``."""
    if isinstance(exc, yaml.MarkedYAMLError):
        mark = exc.problem_mark or exc.context_mark
        what = " ".join(s for s in (exc.context, exc.problem) if s) or str(exc)
        return [LocatedError(f"YAML syntax error: {what}", line=mark.line + 1 if mark else None,
                             column=mark.column + 1 if mark else None,
                             hint="check indentation, ':' after keys and closing brackets / quotes")]
    if not isinstance(exc, ValidationError):
        return [LocatedError(str(exc))]
    data, node = None, None
    if text is not None:
        try:
            data, node = yaml.safe_load(text), yaml.compose(text)
        except yaml.YAMLError:
            data, node = None, None
    out: List[LocatedError] = []
    for err in exc.errors():
        loc = tuple(err.get("loc") or ())
        msg = str(err.get("msg", "")).removeprefix("Value error, ")
        where = loc or _loc_from_message(msg, data)
        path, line = _walk(data, node, where) if where else ("", None)
        out.append(LocatedError(msg, path=path, loc_path=".".join(str(x) for x in loc), line=line,
                                hint=_hint(err, loc, msg)))
    seen = {e.message for e in out}
    for msg in partial_problems(data):  # errors pydantic would only report in a later round (issue #19)
        if msg in seen:
            continue
        seen.add(msg)
        where = _loc_from_message(msg, data)
        path, line = _walk(data, node, where) if where else ("", None)
        out.append(LocatedError(msg, path=path, line=line, hint=_hint({}, (), msg)))
    return out


def format_errors(exc: BaseException, text: Optional[str] = None, source: Optional[str] = None) -> List[str]:
    """One formatted line per error (see :meth:`LocatedError.text`)."""
    return [e.text(source) for e in locate_errors(exc, text)]


def load_file_checked(path: Union[str, Path]):
    """:func:`sme_modbus_sim.config.load_file` that raises :class:`ConfigError` (one located line per error)
    for YAML syntax and validation errors. Other errors (missing file, ...) pass through."""
    from .config import parse_text

    p = Path(path)
    text = p.read_text(encoding="utf-8")
    try:
        return parse_text(text, "json" if p.suffix.lower() == ".json" else None)
    except (yaml.YAMLError, ValidationError) as e:
        raise ConfigError(locate_errors(e, text), source=str(path)) from e
