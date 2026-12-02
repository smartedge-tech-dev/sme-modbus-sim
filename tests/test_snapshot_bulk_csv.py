"""Issue #21: scenario snapshots / named scenarios, bulk write, CSV point table."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sme_modbus_sim import scenarios as scn
from sme_modbus_sim.__main__ import DEFAULT_CONFIG
from sme_modbus_sim.config import load_file, parse_text
from sme_modbus_sim.csvtable import export_csv, import_csv
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app
from sme_modbus_sim.xlsx import export_xlsx, import_xlsx

CONFIG = """
simulation: {tick_seconds: 0.1, time_scale: 1}
listeners:
  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}
devices:
  - name: D
    unit_id: 1
    points:
      - {name: sp, table: holding, address: 0, datatype: int16, scale: 0.1, min: -50, max: 50}
      - {name: b0, table: holding, address: 1, datatype: bit, bit: 0}
      - {name: b3, table: holding, address: 1, datatype: bit, bit: 3}
      - {name: mode, table: holding, address: 2, datatype: enum, labels: {0: "Stopped", 2: "Running"}}
      - {name: sf, table: holding, address: 3, datatype: sunspec_sf, value: -1}
      - {name: w, table: holding, address: 4, datatype: int16, scale_ref: sf, value: 10}
      - {name: opt, table: holding, address: 5, datatype: float32, nullable: true}
      - {name: elapsed, table: input, address: 0, datatype: float32, behavior: {type: expr, expr: t}}
  - name: E
    unit_id: 2
    points:
      - {name: x, table: holding, address: 0, value: 1}
"""


def _engine(text=CONFIG):
    return Engine(parse_text(text), None, config_text=text,
                  listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})


@pytest.fixture()
def client(tmp_path):
    path = tmp_path / "site.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    eng = _engine()
    with TestClient(create_app(eng, path)) as c:
        c.engine, c.path = eng, path
        yield c


def _vals(c):
    return {(d["name"], p["name"]): p["value"] for d in c.get("/api/state").json()["devices"] for p in d["points"]}


# ---------------------------------------------------------------- (a) snapshots

def test_snapshot_round_trip_lossless(client):
    e = client.engine
    e.set_points([{"device": "D", "point": "sp", "value": 12.3}, {"device": "D", "point": "b3", "value": True},
                  {"device": "D", "point": "mode", "value": "Running"}, {"device": "D", "point": "sf", "value": -2},
                  {"device": "D", "point": "w", "value": 1.5}, {"device": "D", "point": "opt", "value": None},
                  {"device": "E", "point": "x", "value": 7}])
    snap = client.get("/api/snapshot").json()
    assert snap["version"] == 1 and snap["fingerprint"] == scn.fingerprint(e)
    assert snap["behaviors"] == {"D": {"elapsed": "expr"}}
    assert snap["values"]["D"]["opt"] is None and snap["values"]["D"]["mode"] == 2
    before = _vals(client)
    # scramble, then restore
    e.set_points([{"device": "D", "point": "sp", "value": -1}, {"device": "D", "point": "b3", "value": False},
                  {"device": "D", "point": "b0", "value": True}, {"device": "D", "point": "mode", "value": 0},
                  {"device": "D", "point": "sf", "value": 0}, {"device": "D", "point": "w", "value": 3},
                  {"device": "D", "point": "opt", "value": 4.5}, {"device": "E", "point": "x", "value": 0}])
    r = client.post("/api/snapshot", json=snap).json()
    assert r["skipped"] == [] and r["applied"] == sum(len(v) for v in snap["values"].values())
    assert any("D/elapsed" in w and "expr" in w for w in r["warnings"])
    after = _vals(client)
    for k, v in before.items():
        if k != ("D", "elapsed"):
            assert after[k] == pytest.approx(v) if isinstance(v, float) else after[k] == v, k
    assert e.devices["D"].store.get("holding", 1) == [0b1000]  # bits restored per point, not per word


def test_snapshot_foreign_points_skipped_with_fingerprint_warning(client):
    snap = client.get("/api/snapshot").json()
    snap["values"]["D"]["sp"] = 5
    snap["values"]["D"]["gone"] = 1
    snap["values"]["Z"] = {"y": 2}
    snap["values"]["E"]["x"] = "not a number"
    r = client.post("/api/snapshot", json=snap).json()
    reasons = {(s["device"], s["point"]): s["reason"] for s in r["skipped"]}
    assert set(reasons) == {("D", "gone"), ("Z", "y"), ("E", "x")}
    assert "not found" in reasons[("Z", "y")]
    assert _vals(client)[("D", "sp")] == pytest.approx(5)
    snap["fingerprint"] = "0000000000000000"
    assert any("fingerprint" in w for w in client.post("/api/snapshot", json=snap).json()["warnings"])
    assert client.post("/api/snapshot", json={"values": []}).status_code == 400
    assert client.post("/api/snapshot", json={"version": 9, "values": {}}).status_code == 400


def test_named_scenarios(client, tmp_path):
    client.post("/api/devices/D/points/sp/write", json={"value": 4.2})
    r = client.post("/api/scenarios", json={"name": "full-load_1.0"})
    assert r.status_code == 200 and Path(r.json()["path"]) == tmp_path / "scenarios" / "full-load_1.0.json"
    assert client.post("/api/scenarios", json={"name": "full-load_1.0"}).status_code == 409
    assert client.post("/api/scenarios", json={"name": "full-load_1.0", "overwrite": True}).status_code == 200
    for bad in ("", "a/b", "..", "x" * 65, "a b", "日本"):
        assert client.post("/api/scenarios", json={"name": bad}).status_code == 400, bad
    lst = client.get("/api/scenarios").json()
    assert lst["dir"] == str(tmp_path / "scenarios")
    assert [(s["name"], s["matches"]) for s in lst["scenarios"]] == [("full-load_1.0", True)]
    client.post("/api/devices/D/points/sp/write", json={"value": -3})
    r = client.post("/api/scenarios/full-load_1.0/restore").json()
    assert r["name"] == "full-load_1.0" and r["skipped"] == []
    assert _vals(client)[("D", "sp")] == pytest.approx(4.2)
    dl = client.get("/api/scenarios/full-load_1.0?download=true")
    assert 'filename="full-load_1.0.json"' in dl.headers["content-disposition"] and dl.json()["name"] == "full-load_1.0"
    up = client.post("/api/scenarios", json={"name": "uploaded", "snapshot": dl.json()})
    assert up.status_code == 200
    assert "attachment" in client.get("/api/snapshot?download=true").headers["content-disposition"]
    assert client.post("/api/scenarios/nope/restore").status_code == 404
    assert client.delete("/api/scenarios/uploaded").json() == {"ok": True}
    assert client.delete("/api/scenarios/uploaded").status_code == 404


def test_scenarios_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert scn.scenarios_dir(tmp_path / "cfg" / "site.yaml") == tmp_path / "cfg" / "scenarios"
    user = tmp_path / "home" / ".sme-modbus-sim" / "scenarios"
    assert scn.scenarios_dir(None) == user
    assert scn.scenarios_dir(DEFAULT_CONFIG) == user  # bundled demo: never the package / install directory
    pkg = Path(scn.__file__).resolve().parent
    assert scn.scenarios_dir(pkg / "configs" / "x.yaml") == user


# ---------------------------------------------------------------- (b) bulk write

def test_bulk_write_skips_and_lists(client):
    ev = len(client.engine.events)
    r = client.post("/api/write", json={"writes": [
        {"device": "D", "point": "sp", "value": 1.5}, {"device": "D", "point": "nope", "value": 1},
        {"device": "D", "point": "mode", "value": 99999}, {"device": "E", "point": "x", "value": 9}]})
    body = r.json()
    assert r.status_code == 200
    assert [(a["device"], a["point"]) for a in body["applied"]] == [("D", "sp"), ("E", "x")]
    assert {(s["device"], s["point"]) for s in body["skipped"]} == {("D", "nope"), ("D", "mode")}
    v = _vals(client)
    assert v[("D", "sp")] == pytest.approx(1.5) and v[("E", "x")] == 9
    assert [e["message"] for e in list(client.engine.events)[ev:] if e["level"] == "write"] ==         ["bulk write: 2 point(s) written, 2 skipped"]  # one summary event


def test_bulk_write_only_listed_points_change(client):
    # The UI sends only the selected AND visible points: a filtered-out selection is simply not in the request,
    # and the API never touches points that are not listed.
    before = _vals(client)
    client.post("/api/write", json={"writes": [{"device": "D", "point": "sp", "value": 2}]})
    after = _vals(client)
    changed = {k for k in before if k != ("D", "elapsed") and after[k] != before[k]}
    assert changed == {("D", "sp")}


def test_bulk_write_atomic(client):
    before = _vals(client)
    r = client.post("/api/write", json={"atomic": True, "writes": [
        {"device": "D", "point": "sp", "value": 3}, {"device": "D", "point": "sp2", "value": 1}]})
    assert r.status_code == 400 and r.json()["detail"]["errors"] == ["D/sp2: point D/sp2 not found"]
    assert _vals(client)[("D", "sp")] == before[("D", "sp")]
    assert client.post("/api/write", json={"atomic": True, "writes": [
        {"device": "D", "point": "sp", "value": 3}]}).json()["skipped"] == []


# ---------------------------------------------------------------- (c) CSV point table


@pytest.mark.parametrize("src", ["demo", "rich", "local"])
def test_csv_round_trip_matches_xlsx(src):
    if src == "demo":
        cfg = load_file(Path(__file__).resolve().parents[1] / "configs" / "demo-site.yaml")
    elif src == "rich":
        from tests.test_xlsx import RICH as rich
        cfg = parse_text(rich)
    else:
        cfg = parse_text(CONFIG)
    data = export_csv(cfg)
    assert data.startswith(b"\xef\xbb\xbf")
    back, warnings = import_csv(data, cfg)
    assert back is not None, warnings
    assert warnings == []
    via_xlsx, _ = import_xlsx(export_xlsx(cfg)[0], cfg)
    assert back.model_dump() == via_xlsx.model_dump() == cfg.model_dump()
    # without BOM too
    back2, _ = import_csv(data[3:], cfg)
    assert back2.model_dump() == cfg.model_dump()


def test_csv_text_cells_and_modicon():
    base = parse_text(CONFIG)
    text = ("device,table,address,name,datatype,count,value\r\n"
            "# comment row\r\n"
            "D,,'40011,h,,,'0123\r\n"
            "D,holding,40011,big,,,\r\n"
            "D,holding,20,s,string,2,'0123\r\n"
            "E,coil,0,c,,,TRUE\r\n")
    cfg, warns = import_csv(text.encode("utf-8"), base)
    assert cfg is not None, warns
    assert len(warns) == 1 and warns[0].startswith("CSV: missing column(s) description, bit,")  # issue #46
    pts = {(d.name, p.name): p for d in cfg.devices for p in d.points}
    assert set(pts) == {("D", "h"), ("D", "big"), ("D", "s"), ("E", "c")}  # listed devices: replaced
    assert (pts[("D", "h")].table, pts[("D", "h")].address) == ("holding", 10)
    assert pts[("D", "big")].address == 40011
    assert pts[("D", "s")].value == "0123" and pts[("E", "c")].value is True
    # string value survives an export / import round trip
    back, _ = import_csv(export_csv(cfg), cfg)
    assert back.model_dump() == cfg.model_dump()


def test_csv_errors_name_row_and_column():
    base = parse_text(CONFIG)
    text = ("device,table,address,name\nD,holding,abc,p1\nZ,holding,1,p2\nD,holding,2,p1\n").encode()
    cfg, errs = import_csv(text, base)
    assert cfg is None
    assert any(e.startswith("CSV row 2, column 'address'") for e in errs), errs
    assert any("CSV row 3, column 'device'" in e and "not a configured device" in e for e in errs), errs
    cfg, errs = import_csv(b"\xff\xfe", base)
    assert cfg is None and "UTF-8" in errs[0]


def test_csv_import_and_export_routes(client):
    r = client.get("/api/config/csv")
    assert r.status_code == 200 and "sme-modbus-sim-points.csv" in r.headers["content-disposition"]
    data = r.content.replace(b"D,holding,0,sp,", b"D,holding,0,sp_renamed,")
    up = client.post("/api/config/import", files={"file": ("points.csv", io.BytesIO(data), "text/csv")})
    # sme-sim-common >= 1.4 adds an undo token to the import response; check only the fields this product owns.
    body = up.json()
    assert up.status_code == 200 and body["ok"] is True and body["warnings"] == []
    assert "sp_renamed" in client.engine.devices["D"].by_name
    bad = client.post("/api/config/import", files={"file": ("p.csv", io.BytesIO(b"device,name\nZ,q\n"), "text/csv")})
    assert bad.status_code == 400 and isinstance(bad.json()["detail"]["errors"], list)
    assert all(isinstance(e, str) for e in bad.json()["detail"]["errors"])


def test_csv_devices_without_rows_keep_their_points():
    base = parse_text(CONFIG)
    only_e = b"device,table,address,name,value\nE,holding,0,x,5\nE,holding,1,y,6\n"
    cfg, warns = import_csv(only_e, base)
    assert cfg is not None, warns
    assert warns[0].startswith("CSV: missing column(s) ") and len(warns) == 2  # issue #46: no longer silent
    assert warns[1] == "device(s) not in the CSV, points kept unchanged: D"
    assert cfg.devices[0].model_dump() == base.devices[0].model_dump()  # D untouched
    assert [(p.name, p.value) for p in cfg.devices[1].points] == [("x", 5), ("y", 6)]  # E replaced


def test_csv_route_warns_about_kept_devices(client):
    up = client.post("/api/config/import", files={"file": ("e.csv", io.BytesIO(b"device,table,address,name\nE,holding,3,z\n"),
                                                           "text/csv")})
    assert up.status_code == 200 and up.json()["warnings"][-1] == "device(s) not in the CSV, points kept unchanged: D"
    assert {w["sheet"] for w in up.json()["warning_details"]} == {"CSV"}  # issue #46
    assert "sp" in client.engine.devices["D"].by_name and set(client.engine.devices["E"].by_name) == {"z"}


def test_bulk_write_readable_reasons_and_behavior_warning(client):
    body = client.post("/api/write", json={"writes": [
        {"device": "D", "point": "sp", "value": "hello"}, {"device": "D", "point": "w", "value": None},
        {"device": "D", "point": "sp", "value": 99}, {"device": "D", "point": "elapsed", "value": 1.0}]}).json()
    reasons = [s["reason"] for s in body["skipped"]]
    assert reasons[0] == "invalid value for int16: 'hello'"
    assert reasons[1] == "invalid value for int16: None"
    assert "outside" in reasons[2]  # the existing readable range message is kept
    assert [a["point"] for a in body["applied"]] == ["elapsed"]
    assert body["warnings"] == ["D/elapsed: driven by behavior 'expr', the written value is overwritten on the next tick"]


def test_csv_errors_sorted_by_row():
    text = b"device,table,address,name\nZ,holding,1,p2\nD,holding,abc,p1\nD,holding,5,x\nD,holding,6,x\n"
    cfg, errs = import_csv(text, parse_text(CONFIG))
    assert cfg is None
    rows = [int(e.split()[2].rstrip(",:")) for e in errs]
    assert rows == sorted(rows) and len(rows) >= 3, errs


def _post_csv(client, text: str):
    return client.post("/api/config/import", files={"file": ("p.csv", io.BytesIO(text.encode()), "text/csv")})


def test_csv_missing_columns_are_named_in_warnings(client):
    """Issue #46: a column missing from the CSV is no longer dropped silently."""
    up = _post_csv(client, "device,table,name\nD,holding,sp\n")
    assert up.status_code == 200, up.json()
    body = up.json()
    assert body["warnings"][0].startswith("CSV: missing column(s) address, description,")
    assert "scale" in body["warnings"][0] and "datatype" in body["warnings"][0]
    assert {w["sheet"] for w in body["warning_details"]} == {"CSV"}


def test_csv_behavior_error_has_row_and_column(client):
    up = _post_csv(client, 'device,table,address,name,behavior\nD,holding,0,sp,"{type: nope}"\n')
    assert up.status_code == 400
    det = up.json()["detail"]["error_details"]
    assert any(d["sheet"] == "CSV" and d["row"] == 2 and d["column"] == "behavior" for d in det), det


def test_csv_overlap_points_at_the_later_row(client):
    up = _post_csv(client, "device,table,address,name\nD,holding,0,sp\nD,holding,0,ro\n")
    assert up.status_code == 400
    errs = up.json()["detail"]["errors"]
    assert any(e.startswith("CSV row 3: ") and "overlaps" in e and "(also row 2)" in e for e in errs), errs


def test_csv_row_is_the_physical_line(client):
    text = ('device,table,address,name,description,datatype\n'
            'D,holding,0,sp,"multi\nline",int16\n'
            'D,holding,1,q,,nope\n')
    up = _post_csv(client, text)
    assert up.status_code == 400
    errs = up.json()["detail"]["errors"]
    assert any(e.startswith("CSV row 4, column 'datatype'") for e in errs), errs


@pytest.mark.parametrize("text", ["", "\ufeff", "device,table,address,name\n", "device,name\n\n# note\n"])
def test_csv_empty_or_header_only_is_refused(client, text):
    up = _post_csv(client, text)
    assert up.status_code == 400
    det = up.json()["detail"]
    assert any("no point rows" in e for e in det["errors"]), det
    assert {d["sheet"] for d in det["error_details"]} == {"CSV"}
