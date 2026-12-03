<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/logo.svg" width="112" alt="SME ModbusSim logo"></p>

<h1 align="center">SME ModbusSim</h1>

<p align="center"><strong>Simulate Modbus devices on your laptop.</strong> PCS, BMS, meters and sensors on TCP, UDP, TLS and serial,<br>with a live web UI.</p>

<p align="center"><a href="https://smartedge-tech.com/open-source/#modbus-sim"><b>Website</b></a> · <a href="https://smartedge-tech-dev.github.io/sme-modbus-sim/"><b>Docs</b></a> · <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><b>Download</b></a></p>

<p align="center"><a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml"><img src="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><img src="https://img.shields.io/github/v/release/smartedge-tech-dev/sme-modbus-sim" alt="release"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-5b5bd6" alt="license MIT"></a> <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20Docker-0a7bbb" alt="platform"> <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="python 3.11+"></p>

<p align="center"><strong>English</strong> | <a href="README.ja.md">日本語</a> | <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/live.gif" alt="Live register values, trend and Modbus traffic" width="100%"></p>

A free, open-source Modbus TCP / RTU slave (server) simulator with a live web UI, for Windows, Linux
and Docker. Simulate battery PCS, BMS, power meters, environment
sensors — or any register map you describe in YAML — and watch the values change in the browser while a real
Modbus master (your EMS, a gateway, modpoll, pymodbus…) reads and writes them.

Built on an asyncio protocol core written for this project, FastAPI and pyserial. No front-end build step.

SME ModbusSim is free and MIT-licensed, developed by [smart-edge (智届科技)](https://smartedge-tech.com) —
custom development is available, see [Commercial support & custom development](#commercial-support--custom-development).

## Features

- **Six transports** — Modbus TCP, Modbus UDP, Modbus/TCP Security (TLS with client certificates and roles), RTU over TCP, serial RTU and serial ASCII, side by side ([listeners](https://smartedge-tech-dev.github.io/sme-modbus-sim/configuration/#listeners)).
- **Many devices, one port** — one listener serves many unit IDs, and one device can sit on several listeners.
- **Own protocol core** — function codes 01–06, 0F, 10, 16, 17 and 2B/0E with standard exceptions, plus serial diagnostics 07 / 08 / 0B / 0C / 11.
- **All the data types** — `bool` / `bit`, 16 / 32 / 64-bit integers, `float32` / `float64`, `string`, `enum`, with byte / word order, scale and offset ([points](https://smartedge-tech-dev.github.io/sme-modbus-sim/configuration/#points)).
- **Realistic behavior** — the PCS ramps to its set point, the BMS integrates SOC, the meter balances the site; sine, random walk, expressions, counters, pulses, CSV replay ([behaviors](https://smartedge-tech-dev.github.io/sme-modbus-sim/behaviors-templates/)).
- **Templates** — battery PCS, BMS, meter and sensor, SunSpec PV inverter / meter / DER / battery, your own user-local templates and "save device as template".
- **Fault injection** — delays, no response, exceptions, bad CRC, disconnects and more, from the UI, REST or presets ([faults](https://smartedge-tech-dev.github.io/sme-modbus-sim/faults/)).
- **Scan & record real devices** — a read-only scan guesses datatypes and saves a template; record polls a device into a replay CSV ([scan](https://smartedge-tech-dev.github.io/sme-modbus-sim/quick-start/#scan-and-record-a-real-device)).
- **Live web UI** — live values over WebSocket, writes, trends, traffic log and statistics; edit devices in the UI, YAML or [Excel](https://smartedge-tech-dev.github.io/sme-modbus-sim/excel/); REST / WebSocket [API](https://smartedge-tech-dev.github.io/sme-modbus-sim/http-api/); English / Japanese / Simplified Chinese.
- **Edit safely** — a File menu with an unsaved-changes marker, undo for device delete and imports, a per-point behavior editor, named scenarios and JSON snapshots of all point values, bulk writes to selected points, Excel and CSV point tables ([HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/http-api/#bulk-write-and-scenarios)).
- **Automation-ready** — `--seed` for repeatable runs, `/healthz` and `/readyz` probes, an optional access token, `validate` with `file:line` errors, a Docker `HEALTHCHECK` and a pytest fixture ([automation](https://smartedge-tech-dev.github.io/sme-modbus-sim/automation/)).
- **Runs anywhere** — Windows exe, multi-arch Docker (amd64 / arm64 / arm/v7) with offline archives, or `pip install`.

> Not affiliated with, endorsed by, or certified by SunSpec Alliance. The `sunspec_pv_inverter` (models 1, 103, 120-123, 160) and `sunspec_meter` (models 1, 203), `sunspec_der` (models 1, 701-705) and `sunspec_battery` (models 1, 802, 803) templates are generated from the public SunSpec model definitions (Apache-2.0) and implement SunSpec Modbus models. No vendor register maps are built in; import your own privately via Excel or user-local templates.

## Screenshots

<table>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/overview.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/overview.png" alt="Devices, live register values, SOC trend and Modbus traffic with an injected exception"></a><br><sub>Devices, live register values, SOC trend and Modbus traffic with an injected exception</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/faults.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/faults.png" alt="Fault injection: active rules and the new-rule form"></a><br><sub>Fault injection: active rules and the new-rule form</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/stats.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/stats.png" alt="Per-listener statistics and a register trend"></a><br><sub>Per-listener statistics and a register trend</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/add-device.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/add-device.png" alt="Add device: built-in templates"></a><br><sub>Add device: built-in templates</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/scan.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/scan.png" alt="Scan a real device (read-only)"></a><br><sub>Scan a real device (read-only)</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/overview-dark.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/en/overview-dark.png" alt="Dark theme"></a><br><sub>Dark theme</sub></td>
  </tr>
</table>

## Quick start

### Windows exe

Download `sme-modbus-sim-v<version>-windows.exe` from the [Releases](https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest)
page and run it. The browser opens the UI at http://127.0.0.1:8081/ .
Without `-c` the exe uses `%USERPROFILE%\.sme-modbus-sim\config.yaml`, created from the bundled demo site on the
first run, so **File > Save** keeps your changes across restarts.

### Docker

```bash
docker run --rm -p 8081:8081 -p 5020:5020 -p 5021:5021 ghcr.io/smartedge-tech-dev/sme-modbus-sim
```

Images are published for `linux/amd64`, `linux/arm64` and `linux/arm/v7`. Offline archives
(`docker load -i`) are attached to each release. Set `-e TZ=Asia/Tokyo` for a local clock (default UTC).
To use your own config: `-v ./my.yaml:/app/configs/my.yaml ... -c configs/my.yaml`.
Named scenarios (**File > Scenarios…**) are saved in `scenarios/` next to the config file, so mount a writable
folder to keep them with your config: `-v ./site:/app/site ... -c site/my.yaml` stores them in
`./site/scenarios/`. With the bundled demo config they go to `~/.sme-modbus-sim/scenarios/` inside the
container and are lost with `--rm`.

Without `-c` the simulator (pip, source, Docker and the Windows exe alike) uses `~/.sme-modbus-sim/config.yaml`,
created from the bundled demo on the first run; **File > Save**, user templates and named scenarios stay in that
folder and the installed package is never written. In the image that is `/home/sim/.sme-modbus-sim`: keep it with
`-v sme-modbus-sim:/home/sim/.sme-modbus-sim`. Optional access token for the web UI / HTTP API:
`-e SME_SIM_TOKEN=...` (open `http://HOST:8081/?token=...` once in the browser; scripts send
`Authorization: Bearer ...`; see [HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/http-api/#authentication)).
The image has a `HEALTHCHECK` on `GET /healthz` (port 8081).

### Serial RTU and RTU over TCP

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

One Windows PC: Windows has no built-in virtual COM port pair. Create one with [SerialLoom](https://github.com/RahulP5/SerialLoom) (free, MIT), or wire two USB-RS485 adapters to each other, or test RTU framing over TCP with an `rtu_over_tcp` listener; see [Serial testing on Windows](https://smartedge-tech-dev.github.io/sme-modbus-sim/windows-serial/) for the comparison, steps and pitfalls. On Linux, macOS and WSL2, `port: pty` creates the pair itself.

### From source / pip

Released versions are on [PyPI](https://pypi.org/project/sme-modbus-sim/). Install the command with [pipx](https://pipx.pypa.io/) (its own isolated environment) or with `pip` into a virtual environment:

```bash
pipx install sme-modbus-sim      # or, inside a venv: pip install sme-modbus-sim
sme-modbus-sim                   # = sme-modbus-sim run
```

The first run creates `~/.sme-modbus-sim/config.yaml` from the bundled demo; `pipx upgrade sme-modbus-sim` (or `pip install -U sme-modbus-sim`) updates it.

From a source checkout:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m sme_modbus_sim run -c configs/demo-site.yaml
```

Open http://127.0.0.1:8081/ . Python 3.11 or newer.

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
| `scan ...` | Read-only scan of a real device into a user template (see [Scan and record a real device](https://smartedge-tech-dev.github.io/sme-modbus-sim/quick-start/#scan-and-record-a-real-device)) |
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

The demo config has four devices: a battery PCS (unit 1), a BMS (unit 2), a grid meter (unit 3) on Modbus TCP
port **5020**, and a room sensor (unit 4) reachable only through the RTU-over-TCP listener on port **5021**.

## Testing with a Modbus master

```bash
# modpoll (addresses are 1-based by default; -0 for protocol addresses)
modpoll -m tcp -p 5020 -a 1 -0 -r 0 -c 4 -t 4 127.0.0.1
modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1      # RTU over TCP
```

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()
print(client.read_holding_registers(0, count=2, device_id=1).registers)
client.write_register(0, 200, device_id=1)   # PCS-1 p_setpoint = 20.0 kW (int16 x0.1)
client.close()
```

## More simulators from smart-edge

SME ModbusSim is one of a series of free, MIT-licensed protocol simulators by smart-edge. They share the
same web UI and conventions, so what you learn in one carries over to the others.

| Simulator | What it simulates | Docs |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP device simulator | [Docs](https://smartedge-tech-dev.github.io/sme-bacnet-sim/) |
| **SME ModbusSim** (this project) | Modbus TCP / RTU / UDP / TLS slave (server) simulator | [Docs](https://smartedge-tech-dev.github.io/sme-modbus-sim/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 charging station (charge point) simulator | [Docs](https://smartedge-tech-dev.github.io/sme-ocpp-sim/) |

All open-source tools from smart-edge: <https://smartedge-tech.com/open-source/>

## Commercial support & custom development

SME ModbusSim is developed by **smart-edge** — Nanjing Smart-Edge Technology Co., Ltd. (南京智届科技有限公司, 智届科技).
Since its founding in 2023 the company has developed end-to-end software for distributed energy resources
such as solar, batteries and EVs, from equipment control to the cloud and electricity markets. Its products
include the AERIS RA platform (リソースアグリゲーター向け) and an AC system (アグリゲーションコーディネーター) for
the Japanese electricity markets. The team supports projects in Japanese, from requirements definition
through design, implementation, operation and maintenance.

Services:

- Energy management systems (EMS), cloud and on-site
- RA / AC systems for electricity markets (JEPX, EPRX, OCCTO)
- Edge IoT and equipment-control software
- Equipment integration: Modbus, MQTT, BACnet, ECHONET Lite, OpenADR 2.0b
- Energy forecasting and data analytics
- Cloud infrastructure design, build and operation

Need a feature added to SME ModbusSim, or help integrating your devices or EMS? Get in touch:

- Website: <https://smartedge-tech.com>
- Contact page: <https://smartedge-tech.com/contact/>
- E-mail: [business@smartedge-tech.com](mailto:business@smartedge-tech.com)

## License

[MIT](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE), Copyright (c) 2026 smartedge-tech.com.

Third-party components (the Python dependencies; in the Windows exe and the Docker image also CPython, the PyInstaller bootloader and the Debian base image) are listed in [THIRD-PARTY-NOTICES](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/THIRD-PARTY-NOTICES). The SunSpec model definitions in `sme_modbus_sim/data/sunspec/` are licensed under [Apache-2.0](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/sme_modbus_sim/data/sunspec/LICENSE). The exe, the Docker image and each GitHub Release carry the full license texts (`THIRD-PARTY-LICENSES.txt`).
