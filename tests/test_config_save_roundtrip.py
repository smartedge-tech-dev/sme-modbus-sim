"""Saving keeps the hand-written YAML (issue #35, sme-sim-common 1.5.0 #21): comments, key order, quoting and flow
style of unchanged nodes survive, defaults are not spelled out, and the saved file reads back to the same config
(template override scale / offset, enum labels, behaviors)."""

import pytest
import yaml
from fastapi.testclient import TestClient

from sme_modbus_sim.config import parse_text
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app

CONFIG = """\
# Site config written by hand (issue #35)
listeners:
  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}   # main listener

devices:
  # the inverter
  - name: PCS-1
    unit_id: 1
    points:
      - name: p_active   # active power, kW
        table: holding
        address: 0
        datatype: int16
        scale: 0.1
      - {name: run, table: coil, address: 0}
      - name: mode
        table: holding
        address: 1
        datatype: enum
        labels: {0: "OFF", 1: "ON", 2: 'STANDBY'}   # quoted: ON / OFF would be booleans
      - name: soc
        table: input
        address: 0
        behavior: {type: sine, min: 20, max: 80, period: 600}   # slow swing
  # a template device with one override
  - name: ENV
    unit_id: 2
    template: env_sensor
    points:
      - {name: temperature, behavior: {type: random, min: 20, max: 30}}
"""


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "site.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    engine = Engine(parse_text(CONFIG), tmp_path, config_text=CONFIG, config_path=str(path),
                    listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    with TestClient(create_app(engine, str(path))) as c:
        c.engine, c.path = engine, path
        yield c


def _save(c) -> str:
    assert c.post("/api/config/save").status_code == 200
    return c.path.read_text(encoding="utf-8")


def _same_config(text: str, tmp_path) -> Engine:
    """The saved text reads back to the running config."""
    eng = Engine(parse_text(text), tmp_path, config_text=text)
    return eng


def test_load_save_is_unchanged(client):
    client.engine.config_changed()  # regenerate the text as an edit would, without changing anything
    assert _save(client) == CONFIG


def test_defaults_are_not_spelled_out(client):
    assert client.put("/api/devices/PCS-1/points/p_active/behavior",
                      json={"behavior": {"type": "counter", "rate": 1}}).status_code == 200
    text = _save(client)
    for default in ("access:", "offset:", "byte_order:", "word_order:", "datatype: bool", "datatype: uint16",
                    "unit_id_mode:", "scale: 1.0"):
        assert default not in text, default


def test_edit_one_point_keeps_comments_and_layout(client, tmp_path):
    spec = {"type": "counter", "rate": 1}
    r = client.put("/api/devices/PCS-1/points/p_active/behavior", json={"behavior": spec})
    assert r.status_code == 200
    text = _save(client)
    # only the edited point gained lines (its behavior); everything else is byte for byte the same
    added = [ln for ln in text.splitlines() if ln not in CONFIG.splitlines()]
    assert added == ["        behavior:", "          type: counter", "          rate: 1"]
    assert [ln for ln in CONFIG.splitlines() if ln not in text.splitlines()] == []
    assert yaml.safe_load(text)["devices"][0]["points"][0]["behavior"] == spec
    rt = _same_config(text, tmp_path).devices["PCS-1"].by_name
    assert rt["p_active"].behavior_type == "counter" and rt["p_active"].cfg.scale == 0.1


def test_template_override_keeps_template_scale(client, tmp_path):
    assert client.put("/api/devices/ENV/points/humidity/behavior",
                      json={"behavior": {"type": "expr", "expr": "55"}}).status_code == 200
    text = _save(client)
    assert "# a template device with one override" in text
    own = {p["name"]: p for p in yaml.safe_load(text)["devices"][1]["points"]}
    assert own["humidity"] == {"name": "humidity", "behavior": {"type": "expr", "expr": "55"}}
    assert own["temperature"] == {"name": "temperature", "behavior": {"type": "random", "min": 20, "max": 30}}
    rt = _same_config(text, tmp_path).devices["ENV"].by_name
    running = client.engine.devices["ENV"].by_name
    for name in ("temperature", "humidity"):  # scale / offset come from the template, not model defaults
        assert (rt[name].cfg.scale, rt[name].cfg.offset) == (running[name].cfg.scale, running[name].cfg.offset)
    assert rt["temperature"].cfg.scale == 0.1
    assert rt["humidity"].behavior_type == "expr" and rt["temperature"].behavior_type == "random"


def test_enum_labels_and_behavior_round_trip(client, tmp_path):
    assert client.put("/api/devices/PCS-1/points/run/behavior",
                      json={"behavior": {"type": "pulse", "rate": 1}}).status_code == 200
    text = _save(client)
    assert """labels: {0: "OFF", 1: "ON", 2: 'STANDBY'}   # quoted: ON / OFF would be booleans""" in text
    assert "behavior: {type: sine, min: 20, max: 80, period: 600}   # slow swing" in text
    rt = _same_config(text, tmp_path).devices["PCS-1"].by_name
    assert rt["mode"].cfg.labels == {0: "OFF", 1: "ON", 2: "STANDBY"}
    assert rt["soc"].behavior_type == "sine" and rt["run"].behavior_type == "pulse"
    assert parse_text(text) == client.engine.config


def test_device_edit_via_common_route_keeps_comments(client):
    yml = client.get("/api/devices/PCS-1/config").text
    r = client.put("/api/devices/PCS-1/config", content=yml.replace("unit_id: 1", "unit_id: 7"))
    assert r.status_code == 200, r.text
    text = _save(client)
    assert "# the inverter" in text and "# active power, kW" in text and "# main listener" in text
    assert "    unit_id: 7\n" in text and text.replace("unit_id: 7", "unit_id: 1") == CONFIG
