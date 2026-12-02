"""Point write API validation (issue #44): ``bad()``-shaped 400 for malformed bodies, strict bit/bool,
string and enum values, the same verdicts on the bulk ``/api/write``."""

import pytest
from fastapi.testclient import TestClient

from sme_modbus_sim.config import parse_text
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app

CONFIG = """
simulation: {tick_seconds: 0.1, time_scale: 1}
listeners:
  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}
devices:
  - name: D
    unit_id: 1
    points:
      - {name: run, table: coil, address: 0}
      - {name: flag, table: holding, address: 0, datatype: bit, bit: 3}
      - {name: sn, table: holding, address: 1, datatype: string, count: 4, value: "X"}
      - {name: mode, table: holding, address: 10, datatype: enum, labels: {0: "OFF", 1: "ON", 2: "AUTO"}, value: 0}
      - {name: sp, table: holding, address: 11, datatype: int16}
"""


@pytest.fixture()
def client(tmp_path):
    path = tmp_path / "site.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    eng = Engine(parse_text(CONFIG), tmp_path, config_text=CONFIG,
                 listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    with TestClient(create_app(eng, path)) as c:
        c.engine = eng
        yield c


def write(client, point, value):
    return client.post(f"/api/devices/D/points/{point}/write", json={"value": value})


def assert_bad(r):
    assert r.status_code == 400, r.text
    body = r.json()
    assert isinstance(body["detail"], str) and body["detail"]
    assert isinstance(body["error"], str) and body["error"]


@pytest.mark.parametrize("body", [{}, {"val": 1}, [1], 5, "x"])
def test_single_write_malformed_body_is_400(client, body):
    assert_bad(client.post("/api/devices/D/points/sp/write", json=body))


def test_single_write_invalid_json_is_400(client):
    assert_bad(client.post("/api/devices/D/points/sp/write", content=b"{nope",
                           headers={"content-type": "application/json"}))
    assert_bad(client.post("/api/devices/D/points/sp/write"))


@pytest.mark.parametrize("body", [{"writes": 5}, {}, {"writes": [1]}, {"writes": "x"},
                                  {"writes": [], "atomic": "yes"}, [1]])
def test_bulk_write_malformed_body_is_400(client, body):
    assert_bad(client.post("/api/write", json=body))


BIT_BAD = [-1, 2, 40000, 1.5, [1], {}, None]
BIT_OK = [(True, True), (False, False), (0, False), (1, True), ("on", True), ("off", False)]
STRING_BAD = [{"a": 1}, [1, 2], None]
STRING_OK = [("ABC", "ABC"), (12, "12")]
ENUM_BAD = [1.5, "1.5", 70000, -1]
ENUM_OK = [(40000, 40000), (7, 7), ("AUTO", 2)]


@pytest.mark.parametrize("point", ["run", "flag"])
@pytest.mark.parametrize("value", BIT_BAD)
def test_bit_bool_rejects_non_boolean(client, point, value):
    before = client.engine._point("D", point).read()
    assert_bad(write(client, point, value))
    assert client.engine._point("D", point).read() == before


@pytest.mark.parametrize("point", ["run", "flag"])
@pytest.mark.parametrize("value,expected", BIT_OK)
def test_bit_bool_accepts_boolean(client, point, value, expected):
    r = write(client, point, value)
    assert r.status_code == 200, r.text
    assert r.json()["value"] is expected


@pytest.mark.parametrize("value", STRING_BAD)
def test_string_rejects_structures_and_null(client, value):
    assert_bad(write(client, "sn", value))
    assert client.engine._point("D", "sn").read() == "X"


@pytest.mark.parametrize("value,expected", STRING_OK)
def test_string_accepts_text_and_numbers(client, value, expected):
    r = write(client, "sn", value)
    assert r.status_code == 200, r.text
    assert r.json()["value"] == expected


@pytest.mark.parametrize("value", ENUM_BAD)
def test_enum_rejects_non_integer_and_out_of_range(client, value):
    assert_bad(write(client, "mode", value))
    assert client.engine._point("D", "mode").read() == 0


@pytest.mark.parametrize("value,expected", ENUM_OK)
def test_enum_accepts_integers_and_labels(client, value, expected):
    r = write(client, "mode", value)
    assert r.status_code == 200, r.text
    assert r.json()["value"] == expected


BAD_CASES = ([("run", v) for v in BIT_BAD] + [("sn", v) for v in STRING_BAD]
             + [("mode", v) for v in ENUM_BAD])


@pytest.mark.parametrize("point,value", BAD_CASES)
def test_bulk_write_skips_invalid_values(client, point, value):
    r = client.post("/api/write", json={"writes": [{"device": "D", "point": point, "value": value},
                                                   {"device": "D", "point": "sp", "value": 3}]})
    assert r.status_code == 200, r.text
    res = r.json()
    assert [(s["device"], s["point"]) for s in res["skipped"]] == [("D", point)]
    assert [a["point"] for a in res["applied"]] == ["sp"]


@pytest.mark.parametrize("point,value", BAD_CASES)
def test_bulk_write_atomic_rejects_invalid_values(client, point, value):
    r = client.post("/api/write", json={"atomic": True,
                                        "writes": [{"device": "D", "point": point, "value": value},
                                                   {"device": "D", "point": "sp", "value": 3}]})
    assert r.status_code == 400, r.text  # the existing atomic shape: detail {message, errors}, error str
    errors = r.json()["detail"]["errors"]
    assert len(errors) == 1 and errors[0].startswith(f"D/{point}: ")
    assert isinstance(r.json()["error"], str)
    assert client.engine._point("D", "sp").read() == 0


def test_bulk_write_accepts_valid_values(client):
    writes = ([{"device": "D", "point": "run", "value": v} for v, _ in BIT_OK]
              + [{"device": "D", "point": "sn", "value": v} for v, _ in STRING_OK]
              + [{"device": "D", "point": "mode", "value": v} for v, _ in ENUM_OK])
    r = client.post("/api/write", json={"writes": writes, "atomic": True})
    assert r.status_code == 200, r.text
    assert r.json()["skipped"] == [] and len(r.json()["applied"]) == len(writes)
