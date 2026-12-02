# 自動化と CI

テストスイート、docker compose、CI ジョブなど、無人でシミュレーターを動かす方法です。

## ヘッドレス

`--no-browser` を付けるとブラウザーを開きません（Docker イメージは指定済み）。リスナーと Web UI の URL を標準出力に表示し、停止されるまで動作します。

## ヘルスチェックと準備完了

| エンドポイント | 意味 | トークン |
|---|---|---|
| `GET /healthz` | 生存確認（liveness）：Web サーバーが応答する（`{"status": "ok", ...}`） | 不要 |
| `GET /readyz` | 準備完了（readiness）：すべての Modbus リスナーが `running` なら 200 `{"ready": true, "listeners": {...}}`、そうでなければ 503 と各リスナーの `status` / `error` | `--token` / `SME_SIM_TOKEN` 設定時は必要 |

エンジンは Web サーバーの起動前に TCP / UDP / TLS リスナーをバインドし、バインドに失敗するとプロセスは終了します。したがって `/healthz` が応答した時点でネットワークリスナーはバインド済みです。`/readyz` はさらに、ポートを開けないシリアルリスナー（シミュレーターはそれなしで動作を続けます）も報告します。Docker イメージの `HEALTHCHECK` はポート 8081 の `/healthz` を使います。

## 再現可能な実行（シード）

設定の `simulation.seed`、またはコマンドラインの `--seed N`（設定より優先）で、ランダムな挙動（`random`、`random_walk`、`sine` / `ramp` の `noise`、`expr` の `random()` / `uniform()` / `noise()` / `gauss()`）と、フォルトルールの確率・ジッターの乱数を固定します。シードを指定しなければ従来どおりです。

```yaml
simulation: {seed: 1}
```

制限:

- シードは起動時に 1 回だけ適用されます。実行中に `simulation.seed` を変更しても（YAML エディター、インポート）次回起動まで反映されません。
- 挙動はプロセス全体で 1 つの乱数生成器を使います（sme-sim-common にエンジンごとの生成器はありません）。系列はプロセス単位で再現されます。Python コードから使う場合は `Engine` を 1 つずつ作成・実行してください。
- シードが固定するのは乱数の系列で、実時間ではありません。ネットワーク越しに読む値は経過した tick 数に依存し、時間に依存する挙動（`sine`、`t` を使う `expr`）は時刻にも依存します。厳密な値が必要なら一時停止で起動し（`simulation.running: false`）、プロセス内で `Engine.step(dt)` で進めてください。ネットワーク越しのテストでは厳密値ではなく範囲で判定してください。

## docker compose

明示的な healthcheck、`~/.sme-modbus-sim` 用ボリューム、任意のトークン付きの例です。`tests` サービスはシミュレーターが healthy になってから起動します（自分のテストランナーに置き換えてください）。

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

## pytest フィクスチャー

空きポートと固定シードでシミュレーターをサブプロセスとして起動し、`/healthz` を待ちます（テスト環境に `sme-modbus-sim` のインストールが必要）。`conftest.py` に置きます:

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

使用例（ここでは Modbus TCP FC03 を直接送信。実際は自分のクライアントを使ってください）:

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

`free_port()` はシミュレーターがバインドする前にソケットを閉じるため、その間に他のプロセスがポートを取る可能性があります。まれですが、その場合はシミュレーターがバインドエラーで終了します。
