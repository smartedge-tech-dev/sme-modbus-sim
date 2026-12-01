"""First-run CLI: ``init`` presets, the startup listener summary, the port pre-check and the ``--help`` text."""
import socket
from pathlib import Path

import pytest

from sme_modbus_sim import onboarding
from sme_modbus_sim.__main__ import DEFAULT_CONFIG, main
from sme_modbus_sim.config import load_file
from sme_modbus_sim.engine import Engine


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tcp_cfg(tmp_path: Path, port: int, kind: str = "tcp") -> Path:
    p = tmp_path / "sim.yaml"
    p.write_text(f"""
listeners:
  - {{id: lst1, type: {kind}, host: 127.0.0.1, port: {port}}}
devices:
  - name: d
    unit_id: 7
    points:
      - {{name: v, table: holding, address: 3, datatype: uint16}}
""", encoding="utf-8")
    return p


# ----------------------------------------------------------------------- init
@pytest.mark.parametrize("preset", onboarding.PRESETS)
def test_init_preset_passes_validate(tmp_path, capsys, preset):
    out = tmp_path / "cfg.yaml"
    assert main(["init", str(out), "--preset", preset]) == 0
    assert "#" in out.read_text(encoding="utf-8")  # commented starter, not a dump
    assert main(["validate", str(out)]) == 0
    assert "OK" in capsys.readouterr().out


def test_init_default_path_and_no_overwrite(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    target = tmp_path / onboarding.DEFAULT_INIT_PATH
    assert target.is_file()
    target.write_text("# mine\n", encoding="utf-8")
    assert main(["init"]) == 2
    assert "already exists" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "# mine\n"
    assert main(["init", "--force", "--preset", "serial"]) == 0
    assert "type: rtu" in target.read_text(encoding="utf-8")


def test_init_demo_is_the_bundled_demo(tmp_path):
    out = tmp_path / "demo.yaml"
    assert main(["init", str(out), "--preset", "demo"]) == 0
    assert out.read_text(encoding="utf-8") == DEFAULT_CONFIG.read_text(encoding="utf-8")


def test_init_templates_ship_as_package_data():
    for preset in ("minimal", "serial"):
        assert (onboarding.INIT_DIR / f"{preset}.yaml").is_file()
    text = Path(__file__).resolve().parents[1].joinpath("pyproject.toml").read_text(encoding="utf-8")
    assert "init_templates/*.yaml" in text


# -------------------------------------------------------------------- summary
def test_summary_lists_listeners_units_and_masters():
    engine = Engine(load_file(DEFAULT_CONFIG), DEFAULT_CONFIG.parent)
    text = onboarding.listener_summary(engine)
    assert "tcp1" in text and "0.0.0.0:5020" in text and "1=PCS-1" in text
    gw = next(line for line in text.splitlines() if line.strip().startswith("gw1"))
    assert "4=Env-1" in gw and "rtu_over_tcp" in gw
    tcp = next(line for line in text.splitlines() if line.strip().startswith("tcp1"))
    assert "Env-1" not in tcp  # Env-1 is only on gw1
    assert "modpoll -m tcp -p 5020 -a 1 -0" in text and text.rstrip().endswith("127.0.0.1")
    assert "modpoll -m enc -p 5021" in text


def test_summary_serial_and_udp(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("""
listeners:
  - {id: r1, type: ascii, port: COM9, parity: N, stopbits: 2}
  - {id: u1, type: udp, host: 0.0.0.0, port: 5030}
devices:
  - {name: d, unit_id: 5, points: [{name: c, table: coil, address: 2}]}
""", encoding="utf-8")
    text = onboarding.listener_summary(Engine(load_file(p), tmp_path))
    assert "COM9 19200 7N2" in text and "5=d" in text
    assert "modpoll -m ascii -b 19200 -d 7 -p none -s 2 -a 5 -0 -r 2 -c 1 -t 0 <other end of COM9>" in text
    assert "modpoll -m udp -p 5030 -a 5 -0 -r 2 -c 1 -t 0 127.0.0.1" in text


# ----------------------------------------------------------------- port check
@pytest.mark.parametrize("kind, stype", [("tcp", socket.SOCK_STREAM), ("rtu_over_tcp", socket.SOCK_STREAM),
                                         ("udp", socket.SOCK_DGRAM)])
def test_listener_port_in_use_is_one_error_line(tmp_path, capsys, kind, stype):
    with socket.socket(socket.AF_INET, stype) as busy:
        busy.bind(("127.0.0.1", 0))
        if stype == socket.SOCK_STREAM:
            busy.listen()
        port = busy.getsockname()[1]
        cfg = _tcp_cfg(tmp_path, port, kind)
        rc = main(["-c", str(cfg), "--no-browser", "--http-port", str(_free_port())])
    out = capsys.readouterr()
    assert rc == 2
    assert out.err.startswith("error: listener 'lst1'") and f"port {port}" in out.err
    assert "listeners[].port" in out.err and "Traceback" not in out.err
    assert "web UI:" not in out.out  # nothing claims the simulator started


def test_web_port_in_use_suggests_http_port(tmp_path, capsys):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        rc = main(["-c", str(_tcp_cfg(tmp_path, _free_port())), "--no-browser", "--http-port", str(port)])
    out = capsys.readouterr()
    assert rc == 2
    assert f"web UI port {port}" in out.err and "--http-port" in out.err
    assert "web UI:" not in out.out


def test_free_ports_pass_the_check(tmp_path):
    engine = Engine(load_file(_tcp_cfg(tmp_path, _free_port())), tmp_path)
    assert onboarding.check_ports(engine, "127.0.0.1", _free_port(), None) is None


def test_other_bind_errors_keep_the_os_text(monkeypatch):
    engine = Engine(load_file(DEFAULT_CONFIG), DEFAULT_CONFIG.parent)

    def deny(host, port, kind):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(onboarding, "_try_bind", deny)
    msg = onboarding.check_ports(engine, "127.0.0.1", 8081, None)
    assert msg == "listener 'tcp1': cannot bind 0.0.0.0:5020: Permission denied"


# ----------------------------------------------------------------------- help
def test_help_lists_transports_and_subcommands(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for word in ("TCP", "UDP", "TLS", "RTU over TCP", "serial RTU", "serial ASCII",
                 "validate", "templates", "init", "scan", "record", "listeners"):
        assert word in out
    assert "TCP / RTU over TCP device simulator" not in out
