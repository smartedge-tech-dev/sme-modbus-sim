"""CSV point table: the ``Points`` sheet of the Excel point table as one CSV file (issue #21).

Same columns, converters, Modicon address handling and row checks as the Excel import (``xlsx.POINT_COLUMNS``,
``xlsx._build``); only reading / writing the cells differs. Listeners, devices and the simulation settings are
not in the CSV: an import keeps those of the running configuration. A device with rows in the CSV gets exactly
those points (own points / template overrides replaced); a device without any row keeps its points unchanged
and is named in a warning. A ``device`` that is not configured is an error.

Export is UTF-8 with BOM (Excel opens it without mojibake); import accepts UTF-8 with or without BOM. Like in
Excel, numeric-looking cells are read as numbers; a leading apostrophe keeps a cell as text (``'40001`` is the
Modicon holding register 0, ``'0123`` a string value). Rows whose first non-empty cell starts with ``#`` are
comments.
"""

from __future__ import annotations

import csv
import dataclasses
import io
import re
from typing import Any, Dict, List, Optional, Tuple

from sme_sim_common.xlsx import RowError, RowMessage, SheetRow, parse_row_error

from . import xlsx
from .config import SimConfig

EXPORT_FILE = "sme-modbus-sim-points.csv"
_INT = re.compile(r"^[+-]?\d+$")
_FLOAT = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_NUMERIC_KINDS = ("int", "float", "number", "address", "value")


def _number(s: str) -> Any:
    if _INT.match(s):
        return int(s)
    if _FLOAT.match(s):
        return float(s)
    return None


def _cell(kind: str, s: str) -> Any:
    """CSV text -> cell value as openpyxl would give it for a typed Excel cell."""
    if s.startswith("'"):
        return s[1:]  # forced text
    t = s.strip()
    if not t:
        return None
    if kind in _NUMERIC_KINDS:
        n = _number(t)
        if n is not None:
            return n
        if kind == "value" and t.lower() in ("true", "false"):
            return t.lower() == "true"
    return s


def _text(kind: str, v: Any) -> str:
    """Cell value -> CSV text (inverse of :func:`_cell`)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        if v.startswith("'") or (kind in _NUMERIC_KINDS and _cell(kind, v) != v):
            return "'" + v
        return v
    return str(v)


def _csv_message(text: str) -> RowMessage:
    """``text`` with its ``error_details`` / ``warning_details`` item on the ``"CSV"`` sheet (issue #46)."""
    detail = parse_row_error(text)
    if not detail.sheet:
        msg = detail.message
        detail = dataclasses.replace(detail, sheet="CSV", message=msg[5:] if msg.startswith("CSV: ") else msg)
    return RowMessage(text, detail)


def _row_key(msg: str) -> Tuple[int, int]:
    m = re.match(r"CSV row (\d+)", msg)
    return (1, int(m.group(1))) if m else (0, 0)


class _Rows:
    """Minimal worksheet for ``XlsxSchema.read_sheet``."""

    def __init__(self, title: str, rows: List[Tuple[Any, ...]]):
        self.title = title
        self._rows = rows

    def iter_rows(self, values_only: bool = True):
        return iter(self._rows)


def export_csv(cfg: SimConfig) -> bytes:
    """The Points rows of ``cfg`` (template devices: their overrides) as UTF-8 CSV with BOM."""
    sheet = xlsx.SCHEMA.sheets[xlsx.POINTS]
    headers = sheet.headers
    kinds = {h: k for h, (k, _) in xlsx.POINT_COLUMNS.items()}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(headers)
    for d in xlsx._export_rows(cfg)[xlsx.POINTS]:
        row = xlsx.SCHEMA.row(xlsx.POINTS, d)
        w.writerow([_text(kinds[h], row.get(h)) for h in headers])
    return buf.getvalue().encode("utf-8-sig")


def import_csv(data: bytes, base: SimConfig) -> Tuple[Optional[SimConfig], List[str]]:
    """``(config, warnings)`` or ``(None, errors)``; errors name the CSV row (1-based line) and column."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        return None, [f"not UTF-8 text: {e}"]
    kinds = {h: k for h, (k, _) in xlsx.POINT_COLUMNS.items()}
    # Each record is placed at the index of its first physical line (blank rows padded in), so a row number is
    # the file line even after a quoted cell spanning several lines (issue #46).
    lines: List[Tuple[int, List[str]]] = []
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        end = 0
        for cells in reader:
            lines.append((end + 1, cells))
            end = reader.line_num
    except csv.Error as e:
        return None, [f"not a readable CSV file: {e}"]
    rows: List[Tuple[Any, ...]] = []
    header: Optional[List[str]] = None
    for line_no, cells in lines:
        rows.extend(() for _ in range(line_no - 1 - len(rows)))
        if header is None and any(c.strip() for c in cells) and not cells[0].lstrip().startswith("#"):
            header = [c.strip().lower().replace(" ", "_").replace("-", "_") for c in cells]
            rows.append(tuple(cells))
            continue
        if header is None:
            rows.append(tuple(cells))
            continue
        rows.append(tuple(_cell(kinds.get(header[i], "str") if i < len(header) else "str", c)
                          for i, c in enumerate(cells)))
    errors: List[str] = []
    warnings: List[str] = []
    points = xlsx.SCHEMA.read_sheet(_Rows(xlsx.POINTS, rows), errors, warnings, xlsx.POINTS)
    if not points and not errors:
        return None, [_csv_message("CSV: no point rows (the file is empty or has only the header)")]
    if header is not None and not errors:
        # A missing column leaves that field unset on every imported point (no error, the running values are not
        # kept): said in a warning instead of silently (issue #46).
        have = {h for h in header if h}
        missing = [c for c in xlsx.SCHEMA.sheets[xlsx.POINTS].headers
                   if c not in have and not (c == "table" and "address" in have)]  # a Modicon address has the table
        if missing:
            warnings.append(f"CSV: missing column(s) {', '.join(missing)}: "
                            f"those fields are left unset on the imported points")
    devices: List[SheetRow] = []
    for i, dev in enumerate(base.devices, 1):
        d = dev.model_dump(mode="json", exclude_unset=True, exclude_none=True)
        d.pop("points", None)
        d = {"name": dev.name, "unit_id": dev.unit_id, **d}
        devices.append(SheetRow(i, d, dict(d)))
    # Devices without any row in the CSV keep their points unchanged: their current rows are added as-is.
    named = {r.values.get("device") for r in points}
    kept = [dev.name for dev in base.devices if dev.name not in named and dev.points]  # nothing to keep otherwise
    for d in xlsx._export_rows(base)[xlsx.POINTS]:
        if d["device"] in kept:
            v = dict(d)
            if "address" in v:
                v["address"] = (v["address"], None)  # parse_address result shape
            points.append(SheetRow(0, v, dict(d)))
    tables: Dict[str, List[SheetRow]] = {xlsx.LISTENERS: [], xlsx.DEVICES: devices, xlsx.POINTS: points}
    try:
        cfg = xlsx._build(tables, base, errors, warnings)  # also run after cell errors (all rows reported)
        if errors:
            cfg = None
    except ValueError as e:
        errors.append(f"CSV: {e}")
        cfg = None
    def fix(m: str) -> str:
        """Points-sheet wording -> CSV wording; a structured message (sme-sim-common ``RowMessage``) keeps its
        detail (pydantic ``path``) with the sheet renamed, so ``error_details`` / ``warning_details`` match."""
        text = (str(m).replace("Points row", "CSV row")
                .replace("is not in the Devices sheet", "is not a configured device")
                .replace("Points: unknown column", "CSV: unknown column"))
        detail = getattr(m, "detail", None)
        if not isinstance(detail, RowError):
            return _csv_message(text)
        sheet = "CSV" if detail.sheet in ("", xlsx.POINTS) else detail.sheet
        return RowMessage(text, dataclasses.replace(
            detail, sheet=sheet, message=detail.message.replace("is not in the Devices sheet",
                                                                "is not a configured device")))

    if cfg is None:
        msgs = [fix(m) for m in (errors or ["CSV: no configuration built"])]
        return None, sorted(msgs, key=_row_key)  # stable: file-level messages first, then by CSV row
    if kept:
        warnings.append(f"device(s) not in the CSV, points kept unchanged: {', '.join(kept)}")
    return cfg, [fix(m) for m in warnings]


def csv_import_hook(engine, uploads: Dict[str, bytes]):
    """``make_base_app(import_hooks={".csv": ...})``: the first uploaded file is the point table."""
    data = next(iter(uploads.values()))
    return import_csv(data, engine.config)
