"""Configuration model and file loading (YAML / JSON).

The strict base model, the YAML / JSON loaders, atomic writes and YAML block write-back come from
``sme_sim_common.config``; reserved expression names come from ``sme_sim_common.behaviors``.
Listener / device / point models are Modbus specific (design §2.4, §5.1).
Addresses are 0-based protocol addresses.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import ConfigDict, Field, field_validator, model_validator
from sme_sim_common import config as _common
from sme_sim_common.behaviors import ENGINE_NAMES, check_point_names, reserved_names
from .protocol.datatypes import _INT_RANGE
from .protocol.pty_port import PTY_PORT, pty_supported
from sme_sim_common.config import StrictModel, atomic_write_text, dump_yaml, replace_yaml_block

__all__ = [
    "SimulationConfig", "ListenerConfig", "IdentificationConfig", "PointConfig", "DeviceConfig", "SimConfig",
    "register_count", "check_layout", "config_problems", "check_point_names", "reserved_names", "parse_text", "load_file",
    "dump_yaml", "atomic_write_text", "replace_yaml_block",
]

TABLES = ("coil", "discrete", "input", "holding")
BIT_TABLES = ("coil", "discrete")
REGISTER_TABLES = ("input", "holding")
DATATYPES = ("bool", "bit", "uint16", "int16", "uint32", "int32", "float32",
             "uint64", "int64", "float64", "string", "enum", "sunspec_sf")
REGISTER_COUNT = {"bit": 1, "uint16": 1, "int16": 1, "enum": 1, "sunspec_sf": 1,
                  "uint32": 2, "int32": 2, "float32": 2,
                  "uint64": 4, "int64": 4, "float64": 4}
MAX_ADDRESS = 65535

Table = Literal["coil", "discrete", "input", "holding"]
Datatype = Literal["bool", "bit", "uint16", "int16", "uint32", "int32", "float32",
                   "uint64", "int64", "float64", "string", "enum", "sunspec_sf"]
SCALE_REF_TYPES = ("uint16", "int16", "uint32", "int32", "uint64", "int64")
Order = Literal["big", "little"]


_Model = StrictModel  # unknown keys are errors; fields can be filled by name or alias


SERIAL_TYPES = ("rtu", "ascii")
TLS_DEFAULT_PORT = 8020  # Modbus/TCP Security uses 802; 8020 needs no privileges (like 5020 for 502)


class SimulationConfig(_Model):
    tick_seconds: float = Field(default=1.0, gt=0.05, le=60)
    time_scale: float = Field(default=1.0, gt=0, le=3600)  # sim seconds per real second
    history_size: int = Field(default=600, ge=10, le=100000)
    running: bool = True
    # Seeds the random behaviors (random, random_walk, noise, expr random/uniform/noise/gauss) and the
    # probability / jitter of fault rules once when the engine is created; None = unseeded (issue #24).
    seed: Optional[int] = None


class ListenerConfig(_Model):
    """A Modbus server endpoint. One listener serves many unit ids (design §12 Q4).

    ``tcp`` / ``rtu_over_tcp``: ``host`` + TCP ``port`` (int). ``udp``: ``host`` + UDP ``port``, one MBAP ADU
    per datagram.
    ``tls`` (Modbus/TCP Security): MBAP over TLS 1.2+, default port 8020 (the specification's port is 802).
    ``certificate`` (PEM, may include the chain) and ``private_key`` identify the server; ``ca`` verifies
    client certificates, required unless ``client_auth: false``; ``crl`` optionally revokes them;
    ``roles`` maps the role in a client certificate to ``all``, ``read`` or a list of function codes
    (no ``roles``: no authorization). Relative paths are relative to the configuration file.
    ``rtu`` (serial line): ``port`` is a device name or pyserial URL (``COM5``, ``/dev/ttyUSB0``,
    ``socket://host:port``, ``rfc2217://...``); ``baudrate`` / ``bytesize`` / ``parity`` / ``stopbits`` /
    ``strict_timing`` apply only to it. Defaults follow Modbus over Serial Line V1.02: 8 data bits,
    even parity, and 2 stop bits when parity is ``N`` (``N`` + 1 stop bit is accepted as a widespread
    but non-conforming setting).
    ``ascii`` (serial line, Modbus ASCII): same keys as ``rtu`` except ``strict_timing``; defaults
    7 data bits, even parity; ``char_timeout`` (default 1 s) drops an unfinished frame.
    ``port: pty`` (Linux / macOS / WSL2) creates a pseudo-terminal pair instead of opening a device;
    the device under test opens the other end, reachable through the optional ``link`` symlink.
    """

    id: str = Field(min_length=1)
    type: Literal["tcp", "rtu_over_tcp", "udp", "tls", "rtu", "ascii"] = "tcp"
    host: str = "0.0.0.0"
    port: Union[int, str] = 5020
    unit_id_mode: Literal["strict", "any"] = "strict"
    unknown_unit: Literal["ignore", "exception"] = "ignore"
    default_unit: Optional[int] = Field(default=None, ge=1, le=247)
    baudrate: Optional[int] = Field(default=None, ge=300, le=4_000_000)
    bytesize: Optional[Literal[7, 8]] = None
    parity: Optional[Literal["E", "N", "O"]] = None
    stopbits: Optional[Literal[1, 2]] = None
    strict_timing: Optional[bool] = None
    link: Optional[str] = Field(default=None, min_length=1)
    char_timeout: Optional[float] = Field(default=None, gt=0, le=60)
    certificate: Optional[str] = Field(default=None, min_length=1)
    private_key: Optional[str] = Field(default=None, min_length=1)
    ca: Optional[str] = Field(default=None, min_length=1)
    client_auth: Optional[bool] = None
    crl: Optional[str] = Field(default=None, min_length=1)
    roles: Optional[Dict[str, Union[Literal["all", "read"], List[int]]]] = None

    @field_validator("port")
    @classmethod
    def _port(cls, v: Any, info: Any) -> Any:
        kind = info.data.get("type", "tcp")
        if isinstance(v, str) and v.strip().isdigit() and kind not in SERIAL_TYPES:
            v = int(v)
        if kind in SERIAL_TYPES:
            if isinstance(v, bool) or not str(v).strip():
                raise ValueError(f"type {kind} needs a serial device (e.g. COM5, /dev/ttyUSB0) or a pyserial URL")
            v = str(v).strip()
            if v.lower() == PTY_PORT:
                if not pty_supported():
                    raise ValueError("port: pty needs Linux, macOS or WSL2. On Windows use a virtual COM port pair "
                                     "(e.g. SerialLoom), a pair of USB-RS485 adapters, or type rtu_over_tcp; see "
                                     "https://smartedge-tech-dev.github.io/sme-modbus-sim/windows-serial/")
                return PTY_PORT
            return v
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 65535:
            raise ValueError(f"port must be a {'UDP' if kind == 'udp' else 'TCP'} port 1..65535 for type {kind}")
        return v

    @model_validator(mode="after")
    def _check(self) -> "ListenerConfig":
        serial_fields = ("baudrate", "bytesize", "parity", "stopbits", "strict_timing", "link", "char_timeout")
        if self.type in SERIAL_TYPES:
            if "port" not in self.model_fields_set:
                raise ValueError(f"listener {self.id!r}: type {self.type} needs port: a serial device "
                                 "(e.g. COM5, /dev/ttyUSB0) or a pyserial URL")
            if self.baudrate is None:
                self.baudrate = 19200  # Serial Line V1.02: 19200 is the default
            ascii_ = self.type == "ascii"
            if self.bytesize is None:
                self.bytesize = 7 if ascii_ else 8
            if not ascii_ and self.bytesize != 8:
                raise ValueError(f"listener {self.id!r}: type rtu needs bytesize 8 (Serial Line V1.02)")
            if self.parity is None:
                self.parity = "E"
            if self.stopbits is None:
                self.stopbits = 2 if self.parity == "N" else 1
            if ascii_:
                if self.strict_timing is not None:
                    raise ValueError(f"listener {self.id!r}: strict_timing only applies to type rtu")
                if self.char_timeout is None:
                    self.char_timeout = 1.0  # Serial Line V1.02 section 2.5.2.1
            else:
                if self.char_timeout is not None:
                    raise ValueError(f"listener {self.id!r}: char_timeout only applies to type ascii")
                if self.strict_timing is None:
                    self.strict_timing = False
            if self.link is not None and self.port != PTY_PORT:
                raise ValueError(f"listener {self.id!r}: link only applies to port: pty")
            return self
        used = [f for f in serial_fields if getattr(self, f) is not None]
        if used:
            raise ValueError(f"listener {self.id!r}: {', '.join(used)} only apply to serial listeners (type rtu / ascii)")
        tls_fields = ("certificate", "private_key", "ca", "client_auth", "crl", "roles")
        if self.type != "tls":
            used = [f for f in tls_fields if getattr(self, f) is not None]
            if used:
                raise ValueError(f"listener {self.id!r}: {', '.join(used)} only apply to type tls")
            return self
        if "port" not in self.model_fields_set:
            self.port = TLS_DEFAULT_PORT
        if self.certificate is None:
            raise ValueError(f"listener {self.id!r}: type tls needs certificate (PEM) and private_key")
        if self.client_auth is None:
            self.client_auth = True
        if self.client_auth and self.ca is None:
            raise ValueError(f"listener {self.id!r}: type tls needs ca to verify client certificates "
                             "(or client_auth: false)")
        if (self.crl is not None or self.roles is not None) and self.ca is None:
            raise ValueError(f"listener {self.id!r}: crl and roles need ca (client certificates)")
        for role, rights in (self.roles or {}).items():
            if isinstance(rights, list) and not all(1 <= fc <= 127 for fc in rights):
                raise ValueError(f"listener {self.id!r}: role {role!r}: function codes must be 1..127")
        return self


class IdentificationConfig(_Model):
    """Device identification objects served by FC 2B / MEI 0E (Read Device Identification).

    Object ids: 00 vendor_name, 01 product_code, 02 revision (basic, mandatory; defaults
    "SmartEdge" / "SME-MODBUS-SIM" / package version), 03 vendor_url, 04 product_name,
    05 model_name, 06 user_application_name (regular, optional).
    """

    model_config = ConfigDict(protected_namespaces=())  # field model_name: no pydantic "model_" warning

    vendor_name: Optional[str] = None
    product_code: Optional[str] = None
    revision: Optional[str] = None
    vendor_url: Optional[str] = None
    product_name: Optional[str] = None
    model_name: Optional[str] = None
    user_application_name: Optional[str] = None


class PointConfig(_Model):
    """A value mapped onto a contiguous address range of one table.

    ``table`` may be omitted only when the point overrides a template point of the same name.
    ``address`` may be omitted: template expansion allocates the next free address.
    """

    name: str = Field(min_length=1)
    description: Optional[str] = None
    table: Optional[Table] = None
    address: Optional[int] = Field(default=None, ge=0, le=MAX_ADDRESS)
    datatype: Optional[Datatype] = None
    count: Optional[int] = Field(default=None, ge=1, le=123)  # string: registers (2 chars each)
    bit: Optional[int] = Field(default=None, ge=0, le=15)
    byte_order: Optional[Order] = None  # None = device default
    word_order: Optional[Order] = None
    scale: float = 1.0
    offset: float = 0.0
    units: Optional[str] = None
    access: Optional[Literal["r", "rw"]] = None
    value: Any = None
    min: Optional[float] = None
    max: Optional[float] = None
    labels: Optional[Dict[int, str]] = None  # enum: raw value -> label
    # SunSpec: engineering = raw x 10^sf, sf read from the referenced ``sunspec_sf`` point at encode/decode time
    scale_ref: Optional[str] = None
    # SunSpec "not implemented" sentinel (0x8000 / 0xFFFF / 0x80000000 / 0xFFFFFFFF / NaN) <-> value null
    nullable: Optional[bool] = None
    behavior: Optional[Dict[str, Any]] = None

    @field_validator("labels", mode="before")
    @classmethod
    def _labels_are_text(cls, v: Any) -> Any:
        if isinstance(v, dict):
            for k, s in v.items():
                if isinstance(s, bool):
                    raise ValueError(f"label {k}: YAML read {s!r} as a boolean; quote it (e.g. \"ON\" / \"OFF\")")
        return v

    @field_validator("behavior")
    @classmethod
    def _behavior_type(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if v is not None and "type" not in v:
            raise ValueError("behavior needs a 'type'")
        return v

    def _derive_defaults(self) -> None:
        # datatype / access follow from the table when omitted. Set without marking them as set fields, so saving
        # (which writes the set fields only, issue #35) does not spell them out.
        if self.table not in TABLES:
            return
        derived = {"datatype": "bool" if self.table in BIT_TABLES else "uint16",
                   "access": "rw" if self.table in ("coil", "holding") else "r"}
        for key, value in derived.items():
            if key not in self.model_fields_set:
                object.__setattr__(self, key, value)

    @model_validator(mode="after")
    def _check(self) -> "PointConfig":
        self._derive_defaults()
        if self.scale == 0:
            raise ValueError(f"point {self.name!r}: scale must not be 0")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"point {self.name!r}: min > max")
        if self.table is None:
            return self  # template override; checked after merge
        dt, where = self.datatype, f"point {self.name!r}"
        if self.table in BIT_TABLES and dt != "bool":
            raise ValueError(f"{where}: table {self.table} holds single bits; datatype must be bool, got {dt}")
        if self.table in REGISTER_TABLES and dt == "bool":
            raise ValueError(f"{where}: table {self.table} holds registers; use datatype bit (with bit: 0..15) "
                             "or a numeric type instead of bool")
        if self.table in ("discrete", "input") and self.access == "rw":
            raise ValueError(f"{where}: table {self.table} is read-only; access must be r")
        if dt == "bit" and self.bit is None:
            raise ValueError(f"{where}: datatype bit needs bit: 0..15")
        if dt != "bit" and self.bit is not None:
            raise ValueError(f"{where}: bit is only valid with datatype bit")
        if dt == "string" and self.count is None:
            raise ValueError(f"{where}: datatype string needs count (number of registers)")
        if dt != "string" and self.count is not None:
            raise ValueError(f"{where}: count is only valid with datatype string")
        if self.labels is not None and dt != "enum":
            raise ValueError(f"{where}: labels are only valid with datatype enum")
        if self.scale_ref is not None and dt not in SCALE_REF_TYPES:
            raise ValueError(f"{where}: scale_ref needs an integer datatype ({', '.join(SCALE_REF_TYPES)})")
        if self.nullable and dt in ("bit", "string"):
            raise ValueError(f"{where}: nullable is not valid with datatype {dt}")
        problem = value_problem(self)
        if problem:
            raise ValueError(f"{where}: {problem}")
        return self


_FLOAT32_MAX = 3.4028234663852886e38


def value_problem(p: PointConfig) -> Optional[str]:
    """Why the initial ``value`` of a numeric point is out of range, or ``None`` (issue #45).

    Out of range = outside ``min`` / ``max``, or a raw value (after ``scale`` / ``offset``) that does not fit the
    datatype; the engine would otherwise clamp it silently at start. Non-numeric values (labels, ``null``, text
    the engine rejects later) and points whose scale comes from ``scale_ref`` (known only at run time) are left out
    of the datatype check.
    """
    v, dt = p.value, p.datatype
    if dt in (None, "bool", "bit", "string") or v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        if p.labels and v in p.labels.values():
            return None  # an enum label: always a valid raw value
        try:
            v = float(v)
        except ValueError:
            return None
    if not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)):
        return None
    if p.min is not None and v < p.min:
        return f"value {v} is below min {p.min}"
    if p.max is not None and v > p.max:
        return f"value {v} is above max {p.max}"
    enc = {"enum": "uint16", "sunspec_sf": "int16"}.get(dt, dt)
    if p.scale_ref is not None:
        return None
    scaled = p.scale != 1 or p.offset != 0
    how = f" (scale {p.scale}, offset {p.offset})" if scaled else ""
    if enc in _INT_RANGE:
        lo, hi = _INT_RANGE[enc]
        raw = int(v) if isinstance(v, int) and not scaled else round((float(v) - p.offset) / p.scale)
        if not lo <= raw <= hi:
            return f"value {v} does not fit {enc} ({lo}..{hi}){how}" + (f": raw {raw}" if scaled else "")
    elif enc == "float32" and abs((float(v) - p.offset) / p.scale) > _FLOAT32_MAX:
        return f"value {v} does not fit float32{how}"
    return None


def register_count(p: PointConfig) -> int:
    """Addresses occupied: 1 for bool / bit / 16-bit types, 2 for 32-bit, 4 for 64-bit, ``count`` for string."""
    if p.datatype == "bool":
        return 1
    if p.datatype == "string":
        return int(p.count or 1)
    return REGISTER_COUNT[p.datatype or "uint16"]


def check_layout(device: str, points: List[PointConfig]) -> None:
    """Reject overlapping address ranges within each table (``bit`` points may share a register).

    Also checks that every ``scale_ref`` names a ``sunspec_sf`` point of the same device.
    """
    sf_names = {p.name for p in points if p.datatype == "sunspec_sf"}
    for p in points:
        if p.scale_ref is not None and p.scale_ref not in sf_names:
            raise ValueError(f"{device}/{p.name}: scale_ref {p.scale_ref!r} is not a sunspec_sf point of this device")
    for table in TABLES:
        ranges: List[tuple] = []  # (start, end_exclusive, name)
        bit_regs: Dict[int, Dict[int, str]] = {}
        for p in points:
            if p.table != table or p.address is None:
                continue
            n = register_count(p)
            if p.address + n - 1 > MAX_ADDRESS:
                raise ValueError(f"{device}/{p.name}: {table} {p.address}+{n} exceeds address {MAX_ADDRESS}")
            if p.datatype == "bit":
                bits = bit_regs.setdefault(p.address, {})
                if p.bit in bits:
                    raise ValueError(f"{device}/{p.name}: {table} {p.address} bit {p.bit} already used by "
                                     f"{bits[p.bit]!r}")
                bits[p.bit] = p.name
            else:
                ranges.append((p.address, p.address + n, p.name))
        for addr, bits in bit_regs.items():
            ranges_hit = [r for r in ranges if r[0] <= addr < r[1]]
            if ranges_hit:
                raise ValueError(f"{device}/{next(iter(bits.values()))}: {table} {addr} overlaps "
                                 f"{ranges_hit[0][2]!r}")
        ranges.sort()
        for a, b in zip(ranges, ranges[1:]):
            if b[0] < a[1]:
                raise ValueError(f"{device}/{b[2]}: {table} {b[0]}..{b[1] - 1} overlaps {a[2]!r} "
                                 f"({a[0]}..{a[1] - 1})")


class DeviceConfig(_Model):
    """One Modbus unit (slave). Can be attached to several listeners (same register image)."""

    name: str = Field(min_length=1)
    description: Optional[str] = None
    unit_id: int = Field(ge=1, le=247)
    listeners: Optional[List[str]] = None  # None = all listeners
    template: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    byte_order: Order = "big"
    word_order: Order = "big"
    undefined_address: Literal["exception", "zero"] = "exception"
    identification: Optional[IdentificationConfig] = None
    points: List[PointConfig] = Field(default_factory=list)
    removed: List[str] = Field(default_factory=list)  # template points deleted by the user

    @model_validator(mode="after")
    def _check(self) -> "DeviceConfig":
        names = [p.name for p in self.points]
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:
            raise ValueError(f"device {self.name!r}: duplicate point names {dup}")
        if not self.template:
            missing = [p.name for p in self.points if p.table is None]
            if missing:
                raise ValueError(f"device {self.name!r}: points {missing} need a table")
        return self


def _default_listeners() -> List[ListenerConfig]:
    return [ListenerConfig(id="tcp1")]


class SimConfig(_Model):
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    listeners: List[ListenerConfig] = Field(default_factory=_default_listeners)
    devices: List[DeviceConfig] = Field(default_factory=list)

    def device_listeners(self, dev: DeviceConfig) -> List[str]:
        return list(dev.listeners) if dev.listeners is not None else [l.id for l in self.listeners]

    @model_validator(mode="after")
    def _check(self) -> "SimConfig":
        problems = config_problems(self.listeners, self.devices)
        if problems:
            raise ValueError(problems[0])  # the rest is reported by config_errors (issue #19, one pass)
        return self


def config_problems(listeners: List[ListenerConfig], devices: List[DeviceConfig],
                    known_ids: Optional[List[str]] = None, complete: bool = True) -> List[str]:
    """Every cross-item problem of a configuration (``SimConfig`` raises the first one).

    Also used best-effort on the valid part of an invalid configuration (issue #19): ``known_ids`` are the
    listener ids including invalid listeners (so references to them are not reported as unknown), and
    ``complete=False`` skips checks that would be wrong when some devices are missing (``default_unit``).
    """
    out: List[str] = []
    ids = [l.id for l in listeners]
    known = list(known_ids) if known_ids is not None else ids
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        out.append(f"duplicate listener id: {dup}")
    # one message per clash, naming the later listener first so the error points at its line (issue #45)
    def clashes(keyed: List[tuple], what: str) -> None:
        first: Dict[Any, str] = {}
        for key, lid in keyed:
            if key in first:
                out.append(f"listener {lid!r} and {first[key]!r} share the same {what} {key}")
            else:
                first[key] = lid

    clashes([(f"{l.host}:{l.port}" + ("/udp" if l.type == "udp" else ""), l.id)
             for l in listeners if l.type not in SERIAL_TYPES], "host:port")
    clashes([(str(l.port), l.id) for l in listeners if l.type in SERIAL_TYPES and l.port != PTY_PORT], "port")
    clashes([(l.link, l.id) for l in listeners if l.link], "link")
    names = [d.name for d in devices]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        out.append(f"duplicate device name: {dup}")
    seen: Dict[tuple, str] = {}
    for d in devices:
        for lid in (list(d.listeners) if d.listeners is not None else known):
            if lid not in known:
                out.append(f"device {d.name!r}: unknown listener {lid!r} (known: {', '.join(known)})")
                continue
            if d.unit_id is None:  # stand-in for a device that failed validation (config_errors)
                continue
            key = (lid, d.unit_id)
            if key in seen:
                out.append(f"listener {lid!r}: unit_id {d.unit_id} used by both {seen[key]!r} and {d.name!r}")
                continue
            seen[key] = d.name
    if complete:
        for l in listeners:
            if l.default_unit is not None and (l.id, l.default_unit) not in seen:
                out.append(f"listener {l.id!r}: default_unit {l.default_unit} is not a device on it")
    from .templates import expand_device  # lazy: templates imports this module

    reserved = reserved_names()
    for d in devices:  # template / override / address layout errors surface at load time
        try:
            points = expand_device(d)
            check_point_names(d.name, [p.name for p in points], reserved)
        except ValueError as e:
            out.append(str(e))
            continue
        for p in points:  # merged template overrides (own points are checked by PointConfig)
            problem = value_problem(p)
            if problem:
                out.append(f"{d.name}/{p.name}: {problem}")
    return out


# Names a behavior expression sees besides the device's own points (engine.step): point idents must not shadow them.
# ``reserved_names()`` = these + ``FUNCTIONS``; ``check_point_names(owner, names, reserved=None)`` (both common).
BEHAVIOR_NAMES = ENGINE_NAMES


def parse_text(text: str, fmt: Optional[str] = None) -> SimConfig:
    """Parse YAML or JSON text (YAML is a superset of JSON)."""
    return _common.parse_text(text, SimConfig, fmt="json" if fmt == "json" else "yaml")


def load_file(path: Union[str, Path]) -> SimConfig:
    """Load a ``.json`` file as JSON and anything else as YAML."""
    return _common.load_file(path, SimConfig)
