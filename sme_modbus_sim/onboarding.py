"""First-run helpers for the command line: startup listener summary, port pre-check and ``init``.

* :func:`listener_summary` - the table printed by ``run`` before the web server starts: every listener with its
  address (serial device for serial listeners), the unit ids routed to it and one copyable master command each.
* :func:`check_ports` - binds every TCP / UDP listener port and the web UI port once before the simulator starts,
  so that "address already in use" becomes one readable ``error:`` line (exit code 2) instead of a traceback.
  The check binds and closes immediately; a port taken in the short gap afterwards still fails the old way.
* :func:`init_main` - ``sme-modbus-sim init``: writes a commented starter configuration.
"""

from __future__ import annotations

import argparse
import errno
import os
import socket
import sys
from pathlib import Path
from typing import Any, List, Optional, Tuple

from .config import SERIAL_TYPES, SimConfig

INIT_DIR = Path(__file__).resolve().parent / "init_templates"
PRESETS = ("minimal", "serial", "demo")
DEFAULT_INIT_PATH = "sme-modbus-sim.yaml"

# "address already in use": Windows WSAEADDRINUSE 10048, Linux 98, macOS / BSD 48
ADDR_IN_USE = {10048, 98, 48, errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048)}

_WILDCARD = {"", "0.0.0.0", "::", "[::]"}
_MODPOLL_TABLE = {"coil": "0", "discrete": "1", "input": "3", "holding": "4"}
_MODPOLL_PARITY = {"E": "even", "N": "none", "O": "odd"}


# ------------------------------------------------------------------ summary
def _client_host(host: str) -> str:
    return "127.0.0.1" if host in _WILDCARD else host


def _units(engine: Any, lid: str) -> List[Any]:
    return sorted((d for d in engine.devices.values() if lid in d.listeners), key=lambda d: d.cfg.unit_id)


def _example(lc: Any, host: str, port: Any, units: List[Any]) -> str:
    if not units:
        return ""
    dev = units[0]
    order = ("holding", "input", "coil", "discrete")  # prefer registers: the usual first read
    point = min((p for p in dev.points if p.table in _MODPOLL_TABLE),
                key=lambda p: (order.index(p.table), p.address), default=None)
    table, addr, count = (point.table, point.address, max(1, point.n)) if point else ("holding", 0, 1)
    read = f"-a {dev.cfg.unit_id} -0 -r {addr} -c {count} -t {_MODPOLL_TABLE[table]}"
    if lc.type == "tls":
        return (f"Modbus/TCP Security: use a TLS-capable master on {_client_host(host)}:{port} "
                f"(unit {dev.cfg.unit_id}, {table} {addr})")
    if lc.type in SERIAL_TYPES:
        stop = f" -s {lc.stopbits}" if lc.stopbits and lc.stopbits != 1 else ""
        line = f"-m {lc.type} -b {lc.baudrate} -d {lc.bytesize} -p {_MODPOLL_PARITY.get(lc.parity, 'even')}{stop}"
        return f"modpoll {line} {read} <other end of {port}>"
    mode = {"tcp": "tcp", "rtu_over_tcp": "enc", "udp": "udp"}[lc.type]
    return f"modpoll -m {mode} -p {port} {read} {_client_host(host)}"


def listener_summary(engine: Any) -> str:
    """Listener table plus one master example per listener (wildcard hosts shown as 127.0.0.1)."""
    cfg: SimConfig = engine.config
    rows: List[Tuple[str, str, str, str]] = []
    examples: List[str] = []
    for lc in cfg.listeners:
        host, port = engine._listener_addr(lc)
        if lc.type in SERIAL_TYPES:
            where = f"{port} {lc.baudrate} {lc.bytesize}{lc.parity}{lc.stopbits}"
        else:
            where = f"{host}:{port}" if port else f"{host}:(assigned at start)"
        units = _units(engine, lc.id)
        rows.append((lc.id, lc.type, where,
                     ", ".join(f"{d.cfg.unit_id}={d.name}" for d in units) or "(no devices)"))
        ex = _example(lc, host, port, units)
        if ex and port:
            examples.append(ex)
    if not rows:
        return "Modbus listeners: none configured"
    w = [max(len(r[i]) for r in rows) for i in range(3)]
    lines = ["Modbus listeners (unit id = device):"]
    lines += [f"  {r[0]:<{w[0]}}  {r[1]:<{w[1]}}  {r[2]:<{w[2]}}  units {r[3]}" for r in rows]
    if examples:
        lines.append("Try a Modbus master, e.g.:")
        lines += [f"  {e}" for e in examples]
    return "\n".join(lines)


# --------------------------------------------------------------- port check
def _try_bind(host: str, port: int, kind: int) -> None:
    """Bind like the real servers do (asyncio.start_server / uvicorn for TCP, ``udp_socket`` for UDP), then close.

    TCP: every address ``host`` resolves to, SO_REUSEADDR on POSIX only (as asyncio), IPV6_V6ONLY for IPv6.
    UDP: the first resolved address, no SO_REUSEADDR."""
    infos = socket.getaddrinfo(host or None, port, socket.AF_UNSPEC, kind, 0, socket.AI_PASSIVE)
    if kind == socket.SOCK_DGRAM:
        infos = infos[:1]
    socks = []
    try:
        for fam, typ, proto, _, addr in infos:
            s = socket.socket(fam, typ, proto)
            socks.append(s)
            if kind == socket.SOCK_STREAM and os.name == "posix" and sys.platform != "cygwin":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if fam == socket.AF_INET6 and hasattr(socket, "IPPROTO_IPV6"):
                s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            s.bind(addr)
    finally:
        for s in socks:
            s.close()


def _in_use(e: OSError) -> bool:
    return e.errno in ADDR_IN_USE or getattr(e, "winerror", None) == 10048


def check_ports(engine: Any, http_host: str, http_port: int, config_path: Optional[str]) -> Optional[str]:
    """``None`` when every network listener port and the web UI port can be bound, else the error text."""
    where = f" in {config_path}" if config_path else ""
    for lc in engine.config.listeners:
        if lc.type in SERIAL_TYPES:
            continue
        host, port = engine._listener_addr(lc)
        if not port:
            continue
        proto = "UDP" if lc.type == "udp" else "TCP"
        try:
            _try_bind(host, port, socket.SOCK_DGRAM if lc.type == "udp" else socket.SOCK_STREAM)
        except OSError as e:
            if _in_use(e):
                return (f"listener {lc.id!r} ({lc.type}): {proto} port {port} on {host} is already in use. "
                        f"Stop the other program or change listeners[].port of {lc.id!r}{where}.")
            return f"listener {lc.id!r}: cannot bind {host}:{port}: {e.strerror or e}"
    try:
        _try_bind(http_host, http_port, socket.SOCK_STREAM)
    except OSError as e:
        if _in_use(e):
            return (f"web UI port {http_port} on {http_host} is already in use. "
                    f"Start with another port, e.g. --http-port {http_port + 1}.")
        return f"web UI: cannot bind {http_host}:{http_port}: {e.strerror or e}"
    return None


# --------------------------------------------------------------------- init
def preset_text(preset: str, demo: Path) -> str:
    """Text of an ``init`` preset; ``demo`` is the bundled demo config (``__main__.DEFAULT_CONFIG``)."""
    if preset == "demo":
        return demo.read_text(encoding="utf-8")
    return (INIT_DIR / f"{preset}.yaml").read_text(encoding="utf-8")


def init_main(argv, prog: str, demo: Path) -> int:
    ap = argparse.ArgumentParser(prog=f"{prog} init",
                                 description="write a commented starter configuration, then edit it and start "
                                             f"with: {prog} -c PATH")
    ap.add_argument("path", nargs="?", default=DEFAULT_INIT_PATH, help=f"output file (default ./{DEFAULT_INIT_PATH})")
    ap.add_argument("--preset", choices=PRESETS, default="minimal",
                    help="minimal: one Modbus TCP listener and two devices (default); serial: a serial RTU "
                         "listener; demo: a copy of the bundled demo site")
    ap.add_argument("--force", action="store_true", help="overwrite an existing file")
    args = ap.parse_args(argv)
    out = Path(args.path)
    if out.exists() and not args.force:
        print(f"error: {out} already exists (use --force to overwrite)", file=sys.stderr)
        return 2
    try:
        text = preset_text(args.preset, demo)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    except OSError as e:
        print(f"error: cannot write {out}: {e.strerror or e}", file=sys.stderr)
        return 2
    print(f"wrote {out} (preset {args.preset})\n"
          f"check it:  {prog} validate {out}\n"
          f"start it:  {prog} -c {out}")
    return 0
