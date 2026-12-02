"""sme-sim-common 1.4 integration: unsaved-changes tracking (A), undo (C), structured import errors (D),
snapshot events for the log filter (E) and the optional token auth (I, issue #22)."""

import io

import pytest
from fastapi.testclient import TestClient
from sme_sim_common.auth import TokenAuthMiddleware
from starlette.websockets import WebSocketDisconnect

import sme_modbus_sim.__main__ as cli
import sme_modbus_sim.web as web
from sme_modbus_sim.config import parse_text
from sme_modbus_sim.csvtable import export_csv
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app

CONFIG = """\
listeners:
  - {id: tcp1, type: tcp, host: 127.0.0.1, port: 15020}
devices:
  - name: D   # comment kept by import undo
    unit_id: 1
    points:
      - {name: sp, table: holding, address: 0, datatype: uint16, value: 5}
  - name: E
    unit_id: 2
    points:
      - {name: q, table: holding, address: 0, datatype: uint16, value: 1}
"""


@pytest.fixture
def cfg_file(tmp_path):
    p = tmp_path / "site.yaml"
    p.write_text(CONFIG, encoding="utf-8")
    return p


def _client(cfg_file, token=None):
    engine = Engine(parse_text(CONFIG), cfg_file.parent, config_text=CONFIG, config_path=str(cfg_file),
                    listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    app = create_app(engine, str(cfg_file))
    c = TestClient(TokenAuthMiddleware(app, token) if token else app)
    c.engine = engine
    return c


# ---- A: unsaved changes

def test_dirty_follows_config_edits_and_save(cfg_file):
    with _client(cfg_file) as c:
        st = c.get("/api/state").json()
        assert st["dirty"] is False and st["has_file"] is True
        r = c.post("/api/devices/D/duplicate")
        assert r.status_code == 200, r.text
        assert c.get("/api/state").json()["dirty"] is True
        assert c.post("/api/config/save").status_code == 200
        assert c.get("/api/state").json()["dirty"] is False
        # runtime values are not config: a point write and pausing keep it clean
        assert c.post("/api/devices/D/points/sp/write", json={"value": 9}).status_code == 200
        assert c.post("/api/simulation", json={"running": False}).status_code == 200
        assert c.get("/api/state").json()["dirty"] is False


def test_csv_import_is_dirty_and_undoable(cfg_file):
    with _client(cfg_file) as c:
        data = export_csv(c.engine.config).replace(b",sp,", b",sp2,", 1)
        r = c.post("/api/config/import", files={"file": ("points.csv", io.BytesIO(data), "text/csv")})
        assert r.status_code == 200, r.text
        assert c.engine.dirty and "sp2" in c.engine.devices["D"].by_name
        u = c.post(f"/api/undo/{r.json()['undo']}")
        assert u.status_code == 200 and u.json()["runtime_restored"] is False
        assert c.engine.config_text == CONFIG, "undo restores the text from before the import (comments kept)"
        assert not c.engine.dirty


def test_import_undo_conflicts_after_a_later_edit(cfg_file):
    with _client(cfg_file) as c:
        data = export_csv(c.engine.config)
        token = c.post("/api/config/import", files={"file": ("p.csv", io.BytesIO(data), "text/csv")}).json()["undo"]
        assert c.delete("/api/devices/E").status_code == 200
        assert c.post(f"/api/undo/{token}").status_code == 409


def test_device_delete_undo_restores_position(cfg_file):
    with _client(cfg_file) as c:
        r = c.delete("/api/devices/D")
        assert r.status_code == 200 and set(r.json()) == {"ok", "undo"}
        assert [d.name for d in c.engine.config.devices] == ["E"]
        assert c.post(f"/api/undo/{r.json()['undo']}").status_code == 200
        assert [d.name for d in c.engine.config.devices] == ["D", "E"]
        assert c.post(f"/api/undo/{r.json()['undo']}").status_code == 404, "a token is used once"



def test_device_delete_undo_after_another_edit_restores_text(tmp_path):
    """sme-sim-common#52: undoing a delete after a later edit puts the device back as written (comment, quoted
    number, spelled-out default), because ``Engine.yaml_normalize`` makes coerced / default values compare equal."""
    text = CONFIG.replace("unit_id: 1\n", "unit_id: \"1\"   # quoted\n    byte_order: big\n", 1).replace(
        "value: 5}", "value: \"5\", scale: 1.0}  # pt") + (
        "  - name: F\n    unit_id: 3\n    points:\n      - {name: r, table: holding, address: 0, datatype: uint16}\n")
    block = text.split("  - name: E")[0].split("devices:\n")[1]
    p = tmp_path / "site.yaml"
    p.write_text(text, encoding="utf-8")
    engine = Engine(parse_text(text), tmp_path, config_text=text, config_path=str(p),
                    listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})
    with TestClient(create_app(engine, str(p))) as c:
        token = c.delete("/api/devices/D").json()["undo"]
        assert c.delete("/api/devices/F").status_code == 200
        assert c.post(f"/api/undo/{token}").status_code == 200
        assert [d.name for d in engine.config.devices] == ["D", "E"]
        assert block in engine.config_text, engine.config_text


# ---- D: structured import errors

def test_csv_import_errors_are_structured(cfg_file):
    bad = b"device,table,address,name\nD,holding,abc,p1\nZ,holding,1,p2\n"
    with _client(cfg_file) as c:
        r = c.post("/api/config/import", files={"file": ("p.csv", io.BytesIO(bad), "text/csv")})
        assert r.status_code == 400
        body = r.json()
        assert all(isinstance(e, str) for e in body["errors"])
        assert len(body["error_details"]) == len(body["errors"])
        addr = next(d for d in body["error_details"] if d.get("column") == "address")
        assert addr["sheet"] == "CSV" and addr["row"] == 2
        dev = next(d for d in body["error_details"] if d.get("column") == "device")
        assert "not a configured device" in dev["message"]
        assert not c.engine.dirty, "a failed import changes nothing"


# ---- E: events in the snapshot (log filter / CSV export)

def test_snapshot_carries_events(cfg_file):
    with _client(cfg_file) as c:
        c.delete("/api/devices/E")
        events = c.get("/api/state").json()["events"]
        assert events and all("message" in e for e in events)


# ---- I: optional token auth (issue #22)

def test_no_token_changes_nothing(cfg_file):
    with _client(cfg_file) as c:
        assert c.get("/api/state").status_code == 200
        with c.websocket_connect("/ws", headers={"Origin": "http://evil.example"}) as ws:
            assert ws.receive_json()["type"] == "snapshot"


def test_token_protects_http_and_ws(cfg_file):
    with _client(cfg_file, token="s3cret") as c:
        assert c.get("/healthz").status_code == 200
        r = c.get("/api/state")
        assert r.status_code == 401
        assert c.post("/api/config/save").status_code == 401
        assert c.get("/api/state", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.get("/api/state", headers={"Authorization": "Bearer s3cret"}).status_code == 200
        with pytest.raises(WebSocketDisconnect) as e:
            with c.websocket_connect("/ws") as ws:
                ws.receive_json()
        assert e.value.code == 1008
        # browser flow: /?token= sets the cookie and redirects without the token
        r = c.get("/?token=s3cret", follow_redirects=False)
        assert r.status_code == 302 and "token" not in r.headers["location"]
        assert c.get("/api/state").status_code == 200  # cookie kept by the client
        with c.websocket_connect("/ws", headers={"Origin": "http://testserver"}) as ws:
            assert ws.receive_json()["type"] == "snapshot"


def test_cli_passes_token_to_run_web(cfg_file, monkeypatch):
    seen = {}
    monkeypatch.setattr(web, "create_app", lambda engine, path: "app")
    monkeypatch.setattr(cli, "run_web", lambda app, args, name: seen.update(token=args.token))
    import sme_modbus_sim.onboarding as onb

    monkeypatch.setattr(onb, "check_ports", lambda *a: None)
    monkeypatch.setenv("SME_SIM_TOKEN", "from-env")
    assert cli.main(["-c", str(cfg_file), "--no-browser"]) == 0
    assert seen["token"] == "from-env"
    assert cli.main(["-c", str(cfg_file), "--no-browser", "--token", "arg"]) == 0
    assert seen["token"] == "arg"
