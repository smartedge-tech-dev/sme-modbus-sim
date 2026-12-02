"""Automation / CI (issue #24): simulation.seed / --seed, GET /readyz, the documented pytest fixture."""

import random

import pytest
from fastapi.testclient import TestClient

import sme_modbus_sim.__main__ as cli
from sme_modbus_sim.config import SimConfig
from sme_modbus_sim.engine import Engine
from sme_modbus_sim.web import create_app

POINTS = [
    {"name": "r", "table": "holding", "address": 0, "datatype": "float32",
     "behavior": {"type": "random", "min": 0, "max": 100}},
    {"name": "w", "table": "holding", "address": 2, "datatype": "float32",
     "behavior": {"type": "random_walk", "min": 0, "max": 100, "step": 5}},
    {"name": "s", "table": "holding", "address": 4, "datatype": "float32",
     "behavior": {"type": "sine", "min": -10, "max": 10, "period": 60, "noise": 1}},
    {"name": "x", "table": "holding", "address": 6, "datatype": "float32",
     "behavior": {"type": "expr", "expr": "gauss(2) + noise(1) + uniform(0, 1) + random()"}},
]


def _config(seed=None):
    sim = {"running": False} if seed is None else {"running": False, "seed": seed}
    return SimConfig.model_validate({"simulation": sim, "devices": [{"name": "D", "unit_id": 1, "points": POINTS}]})


def _run(engine, steps=50):
    dev = engine.devices["D"]
    out = []
    for _ in range(steps):
        engine.step(1.0)
        out.append(tuple(dev.by_name[n].read() for n in ("r", "w", "s", "x")))
    return out


def test_same_seed_same_sequence():
    a = _run(Engine(_config(seed=42)))
    b = _run(Engine(_config(seed=42)))
    assert a == b
    assert len({v[0] for v in a}) > 10  # really random, not constant


def test_different_seed_differs():
    assert _run(Engine(_config(seed=1))) != _run(Engine(_config(seed=2)))


def test_cli_seed_overrides_config():
    a = _run(Engine(_config(seed=1), seed=7))
    b = _run(Engine(_config(seed=99), seed=7))
    c = _run(Engine(_config(), seed=7))
    assert a == b == c
    assert Engine(_config(seed=1), seed=7).seed == 7


def test_no_seed_keeps_unseeded():
    assert Engine(_config()).seed is None and _config().simulation.seed is None
    random.seed(5)
    first = _run(Engine(_config()), 5)
    random.seed(6)
    assert _run(Engine(_config()), 5) != first  # nothing reseeds behind the caller's back


def test_seed_applies_to_fault_rng():
    seq = [[e.faults.rng.random() for _ in range(5)] for e in (Engine(_config(seed=3)), Engine(_config(seed=3)))]
    assert seq[0] == seq[1]
    assert [Engine(_config(seed=4)).faults.rng.random() for _ in range(5)] != seq[0]


def test_cli_accepts_seed(monkeypatch, tmp_path):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("simulation: {seed: 1}" + chr(10), encoding="utf-8")
    seen = {}
    monkeypatch.setattr(cli, "run_web", lambda app, args, **kw: seen.update(seed=args.seed))
    monkeypatch.setattr("sme_modbus_sim.onboarding.check_ports", lambda *a, **k: None)
    monkeypatch.setattr("sme_modbus_sim.web.create_app", lambda engine, path: seen.update(engine=engine))
    assert cli.main(["run", "-c", str(cfg), "--no-browser", "--seed", "11"]) == 0
    assert seen["seed"] == 11 and seen["engine"].seed == 11
    assert cli.main(["run", "-c", str(cfg), "--no-browser"]) == 0
    assert seen["seed"] is None and seen["engine"].seed == 1


def _app():
    cfg = SimConfig.model_validate({"listeners": [{"id": "tcp1", "type": "tcp", "port": 5020}],
                                    "devices": [{"name": "D", "unit_id": 1, "listeners": ["tcp1"],
                                                 "points": POINTS[:1]}]})
    return create_app(Engine(cfg, listener_overrides={"tcp1": {"host": "127.0.0.1", "port": 0}}))


def test_readyz_not_started_is_503():
    r = TestClient(_app()).get("/readyz")
    assert r.status_code == 503
    assert r.json() == {"ready": False, "listeners": {"tcp1": {"status": "stopped", "error": None}}}


def test_readyz_running_is_200():
    with TestClient(_app()) as c:  # lifespan starts the engine and binds the listener
        r = c.get("/readyz")
        assert r.status_code == 200 and r.json()["ready"] is True
        assert r.headers["cache-control"] == "no-store"
        assert c.get("/healthz").status_code == 200
