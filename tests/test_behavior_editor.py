"""Behavior editor (sme-sim-common 1.4 feature F): datatype filter, template overrides, dirty marker,
server-side rejection of REST calls that bypass the UI."""

import pytest
import yaml
from fastapi.testclient import TestClient

from sme_modbus_sim import templates as tpl
from sme_modbus_sim.config import parse_text
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app

CONFIG = """\
listeners:
  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}
devices:
  - name: D
    unit_id: 1
    points:
      - {name: u16, table: holding, address: 0, datatype: uint16}
      - {name: i32, table: holding, address: 1, datatype: int32}
      - {name: f32s, table: holding, address: 3, datatype: float32, scale: 0.1}
      - {name: u64, table: input, address: 0, datatype: uint64}
      - {name: c, table: coil, address: 0}
      - {name: di, table: discrete, address: 0}
      - {name: b0, table: holding, address: 10, datatype: bit, bit: 0}
      - {name: s, table: holding, address: 20, datatype: string, count: 4}
      - {name: mode, table: holding, address: 30, datatype: enum, labels: {0: "OFF", 1: "ON"}}
      - {name: sf, table: holding, address: 31, datatype: sunspec_sf}
  - name: T
    unit_id: 2
    template: env_sensor
"""

ALL = {
    "sine": {"type": "sine", "min": 0, "max": 10, "period": 60},
    "random": {"type": "random", "min": 0, "max": 10},
    "random_walk": {"type": "random_walk", "min": 0, "max": 10},
    "expr": {"type": "expr", "expr": "1"},
    "follow": {"type": "follow", "target": "1", "tau": 5},
    "ramp": {"type": "ramp", "target": "1", "rate": 1},
    "counter": {"type": "counter", "rate": 1},
    "pulse": {"type": "pulse", "rate": 1},
}
BIT_OK = {"pulse", "expr", "follow"}


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "site.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    engine = Engine(parse_text(CONFIG), tmp_path, config_text=CONFIG, config_path=str(path),
                    listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    with TestClient(create_app(engine, str(path))) as c:
        c.engine, c.path = engine, path
        yield c


def put(c, dev, point, spec):
    return c.put(f"/api/devices/{dev}/points/{point}/behavior", json={"behavior": spec})


def test_editor_is_enabled(client):
    assert client.get("/api/behaviors").json()["editable"] is True


@pytest.mark.parametrize("point", ["u16", "i32", "f32s", "u64"])
@pytest.mark.parametrize("kind", list(ALL))
def test_numeric_points_take_every_behavior(client, point, kind):
    r = put(client, "D", point, ALL[kind])
    assert r.status_code == 200, r.text
    assert client.engine.devices["D"].by_name[point].behavior_type == kind


@pytest.mark.parametrize("point", ["c", "di", "b0"])
@pytest.mark.parametrize("kind", list(ALL))
def test_bit_points_take_pulse_expr_follow_only(client, point, kind):
    r = put(client, "D", point, ALL[kind])
    if kind in BIT_OK:
        assert r.status_code == 200, r.text
        assert client.engine.devices["D"].by_name[point].behavior_type == kind
    else:
        assert r.status_code == 400  # behavior_kinds of the targets hook (sme-sim-common#20)
        assert f"does not take behavior type {kind!r}" in r.json()["detail"]
        assert "(allowed: pulse, expr, follow)" in r.json()["detail"]
        assert client.engine.devices["D"].by_name[point].behavior_type is None


@pytest.mark.parametrize("point", ["s", "mode", "sf"])
@pytest.mark.parametrize("spec", [ALL["expr"], ALL["sine"], None])
def test_string_enum_sf_are_refused(client, point, spec):
    r = put(client, "D", point, spec)
    assert r.status_code == 409  # listed with editable: false (sme-sim-common#20)
    assert "cannot be edited" in r.json()["detail"]
    assert client.engine.dirty is False


def test_rest_yaml_bypass_is_refused_too(client):
    r = client.put("/api/devices/D/points/c/behavior", json={"yaml": "type: sine\nmin: 0\nmax: 1\n"})
    assert r.status_code == 400 and "does not take behavior type 'sine'" in r.json()["detail"]
    assert put(client, "D", "nope", ALL["expr"]).status_code == 404


def test_behavior_targets_list_kinds_and_reasons(client):
    body = client.get("/api/devices/D/behavior-targets").json()
    targets = {t["point"]: t for t in body["targets"]}
    assert set(targets) == {"u16", "i32", "f32s", "u64", "c", "di", "b0", "s", "mode", "sf"}
    assert sorted(body["points"]) == ["b0", "c", "di", "f32s", "i32", "u16", "u64"]
    assert targets["u16"] == {"point": "u16", "editable": True}  # numeric: every behavior type
    assert targets["c"]["behavior_kinds"] == ["pulse", "expr", "follow"] and targets["c"]["editable"]
    for name in ("s", "mode", "sf"):
        assert targets[name]["editable"] is False and "cannot be edited" in targets[name]["reason"]
        assert "behavior_kinds" not in targets[name]


def test_point_info_tells_the_ui_what_is_editable(client):
    pts = {p["name"]: p for d in client.get("/api/state").json()["devices"] if d["name"] == "D" for p in d["points"]} \
        if "devices" in client.get("/api/state").json() else {p.name: p.info() for p in client.engine.devices["D"].points}
    assert {k: pts[k]["behavior_edit"] for k in pts} == {
        "u16": "all", "i32": "all", "f32s": "all", "u64": "all", "c": "bit", "di": "bit", "b0": "bit",
        "s": None, "mode": None, "sf": None}


def test_apply_sets_dirty_and_save_clears(client):
    assert client.engine.dirty is False
    assert put(client, "D", "u16", ALL["sine"]).status_code == 200
    assert client.get("/api/state").json()["dirty"] is True
    assert client.post("/api/config/save").status_code == 200
    assert client.get("/api/state").json()["dirty"] is False
    assert put(client, "D", "u16", None).status_code == 200
    assert client.engine.devices["D"].by_name["u16"].behavior_type is None
    assert "behavior" not in client.get("/api/config").text.split("name: u16", 1)[1].split("\n", 1)[0]


def test_template_point_edit_is_a_device_override(client, tmp_path):
    before = tpl.get_template("env_sensor")
    r = put(client, "T", "temperature", ALL["random"])
    assert r.status_code == 200 and r.json()["override"] is True
    r = put(client, "T", "humidity", None)  # the template's follow behavior is switched off on this device
    assert r.status_code == 200
    assert tpl.get_template("env_sensor") == before
    assert client.post("/api/config/save").status_code == 200

    saved = yaml.safe_load(client.path.read_text(encoding="utf-8"))
    dev = next(d for d in saved["devices"] if d["name"] == "T")
    assert dev["template"] == "env_sensor"
    own = {p["name"]: p for p in dev["points"]}
    assert own["temperature"] == {"name": "temperature", "behavior": ALL["random"]}
    assert own["humidity"] == {"name": "humidity", "behavior": {"type": "none"}}

    text = client.path.read_text(encoding="utf-8")
    eng = Engine(parse_text(text), tmp_path, config_text=text, config_path=str(client.path))
    rt = eng.devices["T"].by_name
    assert rt["temperature"].behavior_type == "random" and rt["temperature"].datatype == "int16"
    assert rt["temperature"].cfg.scale == 0.1  # the template's scale survives the override round trip
    assert rt["humidity"].behavior_type is None

    # removing the behavior of a template point that has one keeps an override switching it off
    assert put(client, "T", "temperature", None).status_code == 200
    data = yaml.safe_load(client.get("/api/config").text)
    own = {p["name"]: p for p in next(d for d in data["devices"] if d["name"] == "T")["points"]}
    assert own["temperature"]["behavior"] == {"type": "none"}
    assert client.engine.devices["T"].by_name["temperature"].behavior_type is None


def test_behavior_targets_unknown_device_is_404(client):
    """``behavior_targets`` raises KeyError for a device that is not configured; common answers 404
    (sme-sim-common#45), not 400 / 500 and not an empty list."""
    r = client.get("/api/devices/NOPE/behavior-targets")
    assert r.status_code == 404, r.text
    assert client.put("/api/devices/NOPE/points/x/behavior", json={"behavior": {"type": "none"}}).status_code == 404
