# Automation and CI

Run the simulator unattended: in a test suite, in docker compose or in a CI job.

## Headless

`--no-browser` keeps the web UI from opening a browser (the Docker image already passes it). The process prints its listeners and the web UI URL to stdout and runs until it is stopped.

## Health and readiness

| Endpoint | Meaning | Token |
|---|---|---|
| `GET /healthz` | Liveness: the web server answers (`{"status": "ok", ...}`) | never needed |
| `GET /readyz` | Readiness: 200 `{"ready": true, "listeners": {...}}` when every Modbus listener is `running`, otherwise 503 with each listener's `status` / `error` | needed when `--token` / `SME_SIM_TOKEN` is set |

The engine binds its TCP / UDP / TLS listeners before the web server starts, and a bind error stops the process. So once `/healthz` answers, the network listeners are bound. `/readyz` additionally reports a serial listener whose port cannot be opened (the simulator keeps running without it). The Docker image's `HEALTHCHECK` uses `/healthz` on port 8081.

## Repeatable runs (seed)

`simulation.seed` in the config, or `--seed N` on the command line (wins over the config), seeds the random behaviors (`random`, `random_walk`, `noise` of `sine` / `ramp`, and `random()` / `uniform()` / `noise()` / `gauss()` in `expr`) and the probability and jitter of fault rules. Without a seed nothing changes.

```yaml
simulation: {seed: 1}
```

Limits:

- The seed is applied once, when the simulator starts. Changing `simulation.seed` in a running simulator (YAML editor, import) takes effect on the next start.
- The behaviors draw from one process-wide random generator (sme-sim-common has no per-engine generator), so the sequence repeats per process. In your own Python code, create and step one `Engine` at a time.
- The seed fixes the sequence of random numbers, not the wall clock. Over the network, the value you read depends on how many ticks have run, and time-based behaviors (`sine`, `expr` with `t`) depend on the time too. For exact values, start paused (`simulation.running: false`) and drive the engine with `Engine.step(dt)` in-process; over the network, assert ranges rather than exact numbers.

## docker compose

The simulator with an explicit healthcheck, a volume for `~/.sme-modbus-sim` and an optional token; the `tests` service starts only when the simulator is healthy (replace it with your own test runner).

```yaml
services:
  modbus-sim:
    image: ghcr.io/smartedge-tech-dev/sme-modbus-sim
    command: ["python", "-m", "sme_modbus_sim", "run", "--host", "0.0.0.0", "--http-port", "8081",
              "--no-browser", "--seed", "1"]
    environment:
      SME_SIM_TOKEN: ${SME_SIM_TOKEN:-}   # optional; GET /healthz stays open
    ports: ["8081:8081", "5020:5020", "5021:5021"]
    volumes:
      - sme-modbus-sim:/home/sim/.sme-modbus-sim   # config.yaml, templates, scenarios
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/healthz', timeout=4)"]
      interval: 5s
      timeout: 5s
      start_period: 10s
      retries: 3

  tests:
    image: python:3.12-slim
    depends_on:
      modbus-sim:
        condition: service_healthy
    environment:
      MODBUS_HOST: modbus-sim
      MODBUS_PORT: "5020"
    command: ["python", "-c", "import os, socket; socket.create_connection((os.environ['MODBUS_HOST'], int(os.environ['MODBUS_PORT'])), 5); print('modbus-sim reachable')"]

volumes:
  sme-modbus-sim:
```

## pytest fixture

Starts the simulator in a subprocess on free ports with a fixed seed and waits for `/healthz` (needs `sme-modbus-sim` installed in the test environment). Put it in `conftest.py`:

```python
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

CONFIG = """\
listeners:
  - {{id: tcp1, type: tcp, host: 127.0.0.1, port: {modbus_port}}}
devices:
  - name: PCS-1
    unit_id: 1
    points:
      - {{name: p_active, table: holding, address: 0, datatype: uint16, value: 500,
          behavior: {{type: random_walk, min: 0, max: 1000, step: 10}}}}
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def modbus_sim(tmp_path_factory):
    """Start SME ModbusSim headless on free ports with a fixed seed; yield its addresses."""
    http_port, modbus_port = free_port(), free_port()
    cfg = tmp_path_factory.mktemp("modbus-sim") / "sim.yaml"
    cfg.write_text(CONFIG.format(modbus_port=modbus_port), encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "sme_modbus_sim", "run", "-c", str(cfg),
                             "--http-port", str(http_port), "--no-browser", "--seed", "1"])
    base = f"http://127.0.0.1:{http_port}"
    deadline = time.monotonic() + 30
    while True:
        if proc.poll() is not None:
            raise RuntimeError(f"simulator exited with code {proc.returncode}")
        try:
            with urllib.request.urlopen(f"{base}/healthz", timeout=1) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() > deadline:
            proc.kill()
            raise TimeoutError("simulator did not become healthy in 30 s")
        time.sleep(0.2)
    yield {"http": base, "host": "127.0.0.1", "port": modbus_port}
    proc.terminate()
    proc.wait(timeout=10)
```

A test using it (raw Modbus TCP FC03 here; use your own client):

```python
import json
import socket
import struct
import urllib.request


def test_reads_holding_register(modbus_sim):
    with socket.create_connection((modbus_sim["host"], modbus_sim["port"]), timeout=2) as s:
        s.sendall(struct.pack(">HHHBBHH", 1, 0, 6, 1, 3, 0, 1))  # FC03, address 0, 1 register
        resp = s.recv(256)
    assert resp[7] == 3 and 0 <= struct.unpack(">H", resp[9:11])[0] <= 1000
    with urllib.request.urlopen(modbus_sim["http"] + "/readyz", timeout=2) as r:
        assert json.load(r)["ready"] is True
```

`free_port()` closes the socket before the simulator binds it, so another process can take the port in between; this is rare and shows up as the simulator exiting with a bind error.
