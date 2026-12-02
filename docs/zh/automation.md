# 自动化与 CI

在测试套件、docker compose 或 CI 任务中无人值守地运行模拟器。

## 无界面运行

`--no-browser` 不打开浏览器（Docker 镜像已默认带上）。进程把监听器和 Web UI 地址打印到标准输出，一直运行到被停止。

## 健康检查与就绪

| 端点 | 含义 | 令牌 |
|---|---|---|
| `GET /healthz` | 存活（liveness）：Web 服务能应答（`{"status": "ok", ...}`） | 永不需要 |
| `GET /readyz` | 就绪（readiness）：所有 Modbus 监听器都是 `running` 时返回 200 `{"ready": true, "listeners": {...}}`，否则 503 并给出每个监听器的 `status` / `error` | 设置了 `--token` / `SME_SIM_TOKEN` 时需要 |

引擎在 Web 服务启动之前绑定 TCP / UDP / TLS 监听器，绑定失败时进程退出。因此 `/healthz` 能应答时，网络监听器已经绑定好。`/readyz` 还会报告无法打开串口的串口监听器（模拟器会在没有它的情况下继续运行）。Docker 镜像的 `HEALTHCHECK` 使用 8081 端口的 `/healthz`。

## 可复现运行（随机种子）

配置中的 `simulation.seed`，或命令行 `--seed N`（优先于配置），为随机行为（`random`、`random_walk`、`sine` / `ramp` 的 `noise`、`expr` 中的 `random()` / `uniform()` / `noise()` / `gauss()`）以及故障规则的概率与抖动设定种子。不设置种子时行为不变。

```yaml
simulation: {seed: 1}
```

限制：

- 种子只在启动时应用一次。运行中修改 `simulation.seed`（YAML 编辑器、导入）要到下次启动才生效。
- 行为使用整个进程共用的一个随机数生成器（sme-sim-common 没有按引擎的生成器），序列按进程复现。在自己的 Python 代码中使用时，请一次只创建并推进一个 `Engine`。
- 种子固定的是随机数序列，不是真实时间。通过网络读取到的值取决于已经运行了多少个 tick，与时间相关的行为（`sine`、使用 `t` 的 `expr`）还取决于时刻。需要精确值时，以暂停状态启动（`simulation.running: false`），在进程内用 `Engine.step(dt)` 推进；通过网络测试时请断言范围而不是精确值。

## docker compose

带显式 healthcheck、`~/.sme-modbus-sim` 卷和可选令牌的示例；`tests` 服务在模拟器 healthy 之后才启动（换成你自己的测试执行器）。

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

在空闲端口上以固定种子用子进程启动模拟器，并等待 `/healthz`（测试环境需安装 `sme-modbus-sim`）。放到 `conftest.py` 中：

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

使用它的测试（这里直接发送 Modbus TCP FC03，实际请用你自己的客户端）：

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

`free_port()` 在模拟器绑定之前就关闭了套接字，期间端口可能被其它进程占用；这种情况很少见，表现为模拟器因绑定错误而退出。
