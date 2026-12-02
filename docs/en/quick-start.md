# Quick start

## Windows exe

![Devices, live register values, SOC trend and Modbus traffic](../assets/screenshots/en/overview.png)

Download `sme-modbus-sim-v<version>-windows.exe` from the
[Releases](https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest) page and run it. The browser opens
the UI at <http://127.0.0.1:8081/>.
Without `-c` the exe uses `%USERPROFILE%\.sme-modbus-sim\config.yaml`, created from the bundled demo site on the
first run, so **File > Save** keeps your changes across restarts.

## Docker

```bash
docker run --rm -p 8081:8081 -p 5020:5020 -p 5021:5021 ghcr.io/smartedge-tech-dev/sme-modbus-sim
```

Images exist for `linux/amd64`, `linux/arm64` and `linux/arm/v7`. Set `-e TZ=Asia/Tokyo` for a local clock
(default UTC). Mount your own config with `-v ./my.yaml:/app/configs/my.yaml` and append
`python -m sme_modbus_sim run -c configs/my.yaml --host 0.0.0.0 --no-browser`. The container runs as a non-root
user, so listen on ports of 1024 or above (5020, not 502).

## Serial RTU and RTU over TCP

Serial RTU defaults to 19200 baud, 8E1 (`type: rtu`, `port: COM5` or `/dev/ttyUSB0`). RTU over TCP serves RTU frames on a TCP port, for serial gateways and masters in RTU-over-TCP mode. Serial ASCII (`type: ascii`) defaults to 19200 baud, 7E1, and drops an unfinished frame after 1 s without characters (`char_timeout`).

```yaml
listeners:
  - {id: com1, type: rtu, port: COM5, baudrate: 19200, parity: E}   # serial RTU, 8E1
  - {id: gw1, type: rtu_over_tcp, host: 0.0.0.0, port: 5021}        # RTU over TCP
```

Pass the serial adapter into the container with `--device` (Linux hosts; the container runs as a non-root user, so add the device group):

```bash
docker run --rm --device /dev/ttyUSB0 --group-add dialout -p 8081:8081 \
  -v ./serial.yaml:/app/configs/serial.yaml ghcr.io/smartedge-tech-dev/sme-modbus-sim \
  python -m sme_modbus_sim run -c configs/serial.yaml --host 0.0.0.0 --no-browser
```

Masters: `modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM6` (the other end of the serial link) and `modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1` (RTU over TCP).

One Windows PC: Windows has no built-in virtual COM port pair. Create one with [SerialLoom](https://github.com/RahulP5/SerialLoom) (free, MIT), or wire two USB-RS485 adapters to each other, or test RTU framing over TCP with an `rtu_over_tcp` listener; see [Serial testing on Windows](windows-serial.md) for the comparison, steps and pitfalls. On Linux, macOS and WSL2, `port: pty` creates the pair itself.

## pip / pipx

Released versions are on [PyPI](https://pypi.org/project/sme-modbus-sim/). Install the command with [pipx](https://pipx.pypa.io/) (its own isolated environment) or with `pip` into a virtual environment:

```bash
pipx install sme-modbus-sim      # or, inside a venv: pip install sme-modbus-sim
sme-modbus-sim                   # = sme-modbus-sim run
```

The first run creates `~/.sme-modbus-sim/config.yaml` from the bundled demo; `pipx upgrade sme-modbus-sim` (or `pip install -U sme-modbus-sim`) updates it.

## From source

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m sme_modbus_sim run -c configs/demo-site.yaml
```

Python 3.11 or newer. Options:

| Command / option | Meaning |
|---|---|
| `sme-modbus-sim [run]` | Start the simulator (`run` is the default) |
| `-c, --config FILE` | YAML config (default `~/.sme-modbus-sim/config.yaml`, created from the bundled demo `configs/demo-site.yaml` on the first run) |
| `--host 0.0.0.0` | Web UI bind address (default localhost only) |
| `--http-port 8081` | Web UI port |
| `--no-browser` | Do not open the browser |
| `--browser` | Open the browser (default) |
| `--templates-dir DIR` | User template directory (default `$SME_MODBUS_SIM_TEMPLATES` or `~/.sme-modbus-sim/templates`); a path that is not a directory prints a warning and loads no user templates |
| `--token TOKEN` | Require this token for the web UI / HTTP API (default `$SME_SIM_TOKEN`; off when unset) |
| `--seed N` | Seed the random behaviors and fault rules for repeatable runs (overrides `simulation.seed`) |
| `-v, --verbose` / `--version` | Debug logging / print the version |
| `validate [-c] CONFIG` | Check a config file, including behavior expressions, and exit (0 = valid, 2 = error) |
| `templates` | List the device templates |
| `scan ...` | Read-only scan of a real device into a user template (see [Scan and record a real device](#scan-and-record-a-real-device)) |
| `record ...` | Read-only polling of a real device into a replay CSV |
| `init [PATH] [--preset minimal\|serial\|demo] [--force]` | Write a commented starter config (default `./sme-modbus-sim.yaml`; an existing file is only replaced with `--force`) |

`sme-modbus-sim SUBCOMMAND --help` lists the options of each subcommand.

On start the simulator prints its Modbus listeners (address or serial device, unit id = device) and one
copyable `modpoll` command per listener, with `0.0.0.0` shown as `127.0.0.1`. When a listener port or the web UI
port is already in use it stops with one `error:` line naming the port and what to change (`listeners[].port` in
the config, or `--http-port`), exit code 2. `--host` / `--http-port` only concern the web UI; the Modbus ports
are set under `listeners:` in the config.

```bash
sme-modbus-sim init my-site.yaml          # presets: minimal (default), serial, demo
sme-modbus-sim validate my-site.yaml
sme-modbus-sim -c my-site.yaml
```

## Connect a Modbus master

The demo config listens on Modbus TCP port 5020 (units 1-3) and RTU over TCP port 5021 (unit 4).

```bash
modpoll -m tcp -p 5020 -a 1 -0 -r 0 -c 4 -t 4 127.0.0.1
modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1
```

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()
print(client.read_holding_registers(0, count=2, device_id=1).registers)
client.close()
```

Addresses in the configuration are 0-based protocol addresses; modpoll counts from 1 unless `-0` is given.

## Scan and record a real device

Both commands are **read-only** (only FC 01/02/03/04 and 2B/0E are sent), rate-limited (`--rate`, default 10
requests/s) and print a summary with the estimated request count before asking `Proceed? [y/N]`
(`-y` skips the question; without a terminal and without `-y` they abort).

![Scan a real device (read-only)](../assets/screenshots/en/scan.png)

```bash
# discover readable addresses and guess datatypes -> user template (guesses as YAML comments)
sme-modbus-sim scan --host 192.168.1.50 --unit 1 --range holding:0-199 --range input:0-99 --name meter1 -o meter1.yaml
# serial RTU: --serial COM5 --baudrate 9600 --parity N; RTU over TCP: --transport rtu_over_tcp; Modbus UDP: --transport udp; Modbus/TCP Security: --transport tls [--ca ca.crt --cert client.crt --key client.key]

# poll the points of a template (or -c site.yaml --device NAME) into a replay CSV
sme-modbus-sim record --host 192.168.1.50 --unit 1 --template meter1.yaml --period 1 --duration 600 -o meter1.csv
```

Datatypes are guesses: check them before use (copy the template into the user template directory to use it).
Failed reads leave an empty cell; replay holds the previous value for empty cells, but an empty cell in the
first data row is rejected, so fill it in before using the CSV. The web UI offers the same through
`/api/scan/*` and `/api/record/*` (one job at a time).

After a recording finishes, **Attach replay to points…** in the job dialog gives every recorded column's point a
`replay` behavior on the CSV (`{type: replay, file: <csv>, column: <point>, loop: true}`; loop is optional). It
targets the recorded device, or a device you pick when you recorded from a template; the dialog lists the
behaviors it replaces. A CSV whose first row has empty cells is refused. Like other device edits this changes the
running configuration; use Save to write it to the file (`POST /api/scan/apply/replay`).
