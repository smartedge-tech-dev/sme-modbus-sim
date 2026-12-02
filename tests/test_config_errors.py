"""Locatable config errors (issue #19): path + YAML line + hint, for the CLI and ``PUT /api/config``."""
import warnings
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sme_modbus_sim.__main__ import main
from sme_modbus_sim.config_errors import ConfigError, format_errors, load_file_checked

HEAD = """listeners:
  - {id: tcp1, type: tcp, port: 5020}
devices:
  - name: PCS-1
    unit_id: 1
    points:
"""


def _write(tmp_path: Path, body: str, name: str = "sim.yaml") -> Path:
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


def _lines(tmp_path: Path, body: str, name: str = "sim.yaml") -> list:
    p = _write(tmp_path, body, name)
    with pytest.raises(ConfigError) as ei:
        load_file_checked(p)
    return ei.value.text(str(p)).splitlines()  # str() has no file name (sme-sim-common#23)


def test_type_instead_of_datatype(tmp_path):
    body = HEAD + "      - {name: a, table: holding, address: 0}\n      - name: p_setpoint\n" \
                  "        table: holding\n        address: 1\n        type: uint16\n"
    (line,) = _lines(tmp_path, body)
    assert line.startswith(f"{tmp_path / 'sim.yaml'}:11: devices[PCS-1].points[p_setpoint].type: "
                           "Extra inputs are not permitted")
    assert "'datatype:'" in line and "input_value" not in line and "errors.pydantic.dev" not in line


def test_did_you_mean(tmp_path):
    (line,) = _lines(tmp_path, HEAD + "      - {name: a, table: holding, adress: 0}\n")
    assert ":7: devices[PCS-1].points[a].adress:" in line and "did you mean 'address:'?" in line


def test_unquoted_on_off_label(tmp_path):
    body = HEAD + "      - name: st\n        table: holding\n        address: 0\n        datatype: enum\n" \
                  "        labels: {0: OFF, 1: ON}\n"
    (line,) = _lines(tmp_path, body)
    assert ":11: devices[PCS-1].points[st].labels: label 0: YAML read False as a boolean" in line


def test_unquoted_on_off_string_field(tmp_path):
    (line,) = _lines(tmp_path, HEAD + "      - {name: a, table: holding, address: 0, units: ON}\n")
    assert "devices[PCS-1].points[a].units" in line and "quote the value" in line


def test_overlap_without_loc_is_located_by_name(tmp_path):
    body = HEAD + "      - {name: p1, table: holding, address: 0, datatype: float32}\n" \
                  "      - {name: p2, table: holding, address: 1}\n"
    (line,) = _lines(tmp_path, body)
    assert ":8: devices[PCS-1].points[p2]: PCS-1/p2: holding 1..1 overlaps 'p1' (0..1)" in line
    assert "hint: move one of the points" in line


def test_address_out_of_range(tmp_path):
    (line,) = _lines(tmp_path, HEAD + "      - {name: a, table: holding, address: 70000}\n")
    assert ":7: devices[PCS-1].points[a].address:" in line and "0-based" in line
    (line,) = _lines(tmp_path, HEAD + "      - {name: a, table: holding, address: 65535, datatype: uint32}\n")
    assert "exceeds address 65535" in line and "within 0..65535" in line


def test_duplicate_unit_id_name_and_endpoint(tmp_path):
    body = HEAD + "      - {name: a, table: holding, address: 0}\n  - name: PCS-2\n    unit_id: 1\n"
    (line,) = _lines(tmp_path, body)
    assert ":8: devices[PCS-2]: listener 'tcp1': unit_id 1 used by both" in line and "different unit_id" in line
    body = HEAD + "      - {name: a, table: holding, address: 0}\n  - name: PCS-1\n    unit_id: 2\n"
    (line,) = _lines(tmp_path, body)
    assert ":8: devices[PCS-1]: duplicate device name" in line and "must be unique" in line
    body = "listeners:\n  - {id: a, port: 5020}\n  - {id: b, port: 5020}\n"
    (line,) = _lines(tmp_path, body)
    assert "share the same host:port" in line and "its own port" in line


def test_several_errors_one_line_each(tmp_path):
    body = "listeners:\n  - {id: tcp1, type: tcpp, port: 5020, bogus: 1}\n"
    lines = _lines(tmp_path, body)
    assert len(lines) == 2
    assert ":2: listeners[tcp1].type: Input should be" in lines[0]
    assert ":2: listeners[tcp1].bogus: Extra inputs are not permitted" in lines[1]


def test_yaml_syntax_error_names_the_file(tmp_path):
    (line,) = _lines(tmp_path, "listeners:\n  - {id: tcp1, type: tcp, port: 5020\ndevices:\n")
    assert line.startswith(f"{tmp_path / 'sim.yaml'}:3:") and "YAML syntax error" in line
    assert "<unicode string>" not in line


def test_json_config_is_located_too(tmp_path):
    lines = _lines(tmp_path, '{"listeners": [{"id": "x", "port": "abc"}]}', "sim.json")
    assert lines[0].startswith(f"{tmp_path / 'sim.json'}:1: listeners[x].port:")


def test_unlocatable_degrades_without_line():
    from pydantic import ValidationError
    from sme_modbus_sim.config import SimConfig
    with pytest.raises(ValidationError) as ei:
        SimConfig.model_validate({"devices": [{"name": "X"}]})
    assert format_errors(ei.value) == ["devices[0].unit_id: Field required"]
    assert format_errors(ei.value, "{not yaml: [") == ["devices[0].unit_id: Field required"]
    assert format_errors(ei.value, "devices:\n  - name: X\n") == ["line 2: devices[X].unit_id: Field required"]


def test_cli_validate_and_run_print_located_lines(tmp_path, capsys):
    p = _write(tmp_path, HEAD + "      - {name: a, table: holding, address: 0, type: uint16}\n")
    assert main(["validate", str(p)]) == 2
    err = capsys.readouterr().err
    assert f"{p}: invalid, 1 error(s)\n{p}:7: devices[PCS-1].points[a].type:" in err
    assert main(["-c", str(p)]) == 2
    err = capsys.readouterr().err
    assert f"config error: {p}: 1 error(s)\n{p}:7: devices[PCS-1].points[a].type:" in err


def test_no_protected_namespace_warning():
    from pydantic import BaseModel
    from sme_modbus_sim.config import IdentificationConfig
    assert IdentificationConfig.model_config.get("protected_namespaces") == ()
    with warnings.catch_warnings():  # same field on a fresh model: no "model_" namespace warning
        warnings.simplefilter("error")

        class _Id(IdentificationConfig):
            pass


@pytest.fixture()
def client(tmp_path):
    from sme_modbus_sim.config import parse_text
    from sme_modbus_sim.engine import Engine
    from sme_modbus_sim.web import create_app
    cfg = "listeners:\n  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}\n"
    path = _write(tmp_path, cfg, "site.yaml")
    eng = Engine(parse_text(cfg), tmp_path, config_text=cfg,
                 listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    with TestClient(create_app(eng, path)) as c:
        yield c


def test_web_put_config_located(client: TestClient):
    r = client.put("/api/config", content=HEAD + "      - {name: a, table: holding, address: 0, type: uint16}\n")
    assert r.status_code == 400
    body = r.json()
    assert body["detail"] == body["error"] and isinstance(body["detail"], str)
    assert body["detail"].startswith("line 7: devices[PCS-1].points[a].type: Extra inputs are not permitted")
    assert body["errors"] == [body["detail"]]
    (d,) = body["error_details"]
    assert d["sheet"] == "config" and d["line"] == 7 and d["path"] == "devices[PCS-1].points[a].type"
    r = client.put("/api/config", content="listeners: [\n")
    assert r.status_code == 400 and r.json()["detail"].startswith("line ") and "YAML syntax error" in r.json()["detail"]
