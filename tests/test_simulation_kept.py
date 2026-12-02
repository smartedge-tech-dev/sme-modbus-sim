"""sme-sim-common#17 (fixed in 1.4.1): with no `simulation:` block in the config, pause / time_scale must
survive device add / delete / duplicate / undo (apply_devices used to reset them to running x1)."""

from fastapi.testclient import TestClient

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
      - {name: sp, table: holding, address: 0, datatype: uint16, value: 5}
  - name: E
    unit_id: 2
    points:
      - {name: q, table: holding, address: 0, datatype: uint16, value: 1}
"""


def test_pause_and_speed_survive_device_edits(tmp_path):
    assert "simulation:" not in CONFIG
    p = tmp_path / "site.yaml"
    p.write_text(CONFIG, encoding="utf-8")
    engine = Engine(parse_text(CONFIG), tmp_path, config_text=CONFIG, config_path=str(p),
                    listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}})

    def kept(step):
        assert engine.running is False, f"paused state lost after {step}"
        assert engine.time_scale == 5, f"time_scale lost after {step}"

    with TestClient(create_app(engine, str(p))) as c:
        r = c.post("/api/simulation", json={"running": False, "time_scale": 5})
        assert r.status_code == 200, r.text
        kept("set simulation")

        r = c.delete("/api/devices/D")
        assert r.status_code == 200, r.text
        kept("delete")

        r = c.post(f"/api/undo/{r.json()['undo']}")
        assert r.status_code == 200, r.text
        kept("undo")

        r = c.post("/api/devices/E/duplicate")
        assert r.status_code == 200, r.text
        kept("duplicate")
