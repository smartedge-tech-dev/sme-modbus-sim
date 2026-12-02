---
title: Free Modbus TCP / RTU slave simulator with a web UI
description: Free, open-source Modbus slave (server) simulator with a live web UI for Windows, Linux and Docker. Modbus TCP, RTU, ASCII, UDP and TLS; test an EMS, SCADA or gateway without real devices.
---

# SME ModbusSim

A free, open-source Modbus TCP / RTU slave (server) simulator with a live web UI, for Windows, Linux
and Docker. Simulate battery PCS, BMS, power meters, environment
sensors — or any register map you describe in YAML — and watch the values change in the browser while a real
Modbus master (your EMS, a gateway, modpoll, pymodbus…) reads and writes them.

![Live register values, trend and Modbus traffic](../assets/screenshots/en/live.gif)

SME ModbusSim is free and MIT-licensed, developed by [smart-edge (智届科技)](https://smartedge-tech.com) —
custom development is available, see [Commercial support & custom development](commercial-support.md).

## Features

- **Six transports** — Modbus TCP, Modbus UDP, Modbus/TCP Security (TLS with client certificates and roles), RTU over TCP, serial RTU and serial ASCII, side by side ([listeners](configuration.md#listeners)).
- **Many devices, one port** — one listener serves many unit IDs, and one device can sit on several listeners.
- **Own protocol core** — function codes 01–06, 0F, 10, 16, 17 and 2B/0E with standard exceptions, plus serial diagnostics 07 / 08 / 0B / 0C / 11.
- **All the data types** — `bool` / `bit`, 16 / 32 / 64-bit integers, `float32` / `float64`, `string`, `enum`, with byte / word order, scale and offset ([points](configuration.md#points)).
- **Realistic behavior** — the PCS ramps to its set point, the BMS integrates SOC, the meter balances the site; sine, random walk, expressions, counters, pulses, CSV replay ([behaviors](behaviors-templates.md)).
- **Templates** — battery PCS, BMS, meter and sensor, SunSpec PV inverter / meter / DER / battery, your own user-local templates and "save device as template".
- **Fault injection** — delays, no response, exceptions, bad CRC, disconnects and more, from the UI, REST or presets ([faults](faults.md)).
- **Scan & record real devices** — a read-only scan guesses datatypes and saves a template; record polls a device into a replay CSV ([scan](quick-start.md#scan-and-record-a-real-device)).
- **Live web UI** — live values over WebSocket, writes, trends, traffic log and statistics; edit devices in the UI, YAML or [Excel](excel.md); REST / WebSocket [API](http-api.md); English / Japanese / Simplified Chinese.
- **Edit safely** — a File menu with an unsaved-changes marker, undo for device delete and imports, a per-point behavior editor, named scenarios and JSON snapshots of all point values, bulk writes to selected points, Excel and CSV point tables ([HTTP API](http-api.md#bulk-write-and-scenarios)).
- **Automation-ready** — `--seed` for repeatable runs, `/healthz` and `/readyz` probes, an optional access token, `validate` with `file:line` errors, a Docker `HEALTHCHECK` and a pytest fixture ([automation](automation.md)).
- **Runs anywhere** — Windows exe, multi-arch Docker (amd64 / arm64 / arm/v7) with offline archives, or `pip install`.

> Not affiliated with, endorsed by, or certified by SunSpec Alliance. The `sunspec_pv_inverter` (models 1, 103, 120-123, 160) and `sunspec_meter` (models 1, 203), `sunspec_der` (models 1, 701-705) and `sunspec_battery` (models 1, 802, 803) templates are generated from the public SunSpec model definitions (Apache-2.0) and implement SunSpec Modbus models. No vendor register maps are built in; import your own privately via Excel or user-local templates.

## Typical uses

- **Test a Modbus master without hardware.** Point your EMS, SCADA, PLC or gateway at the simulator instead
  of real slaves.
- **Reproduce a site on your desk.** Import an [Excel point list](excel.md), start from the
  [battery PCS, BMS, meter and SunSpec templates](behaviors-templates.md), or scan and record a real device
  ([quick start](quick-start.md)).
- **Test error handling.** Timeouts, exception responses and other faults with
  [fault injection](faults.md).

## More simulators from smart-edge

SME ModbusSim is one of a series of free, MIT-licensed protocol simulators by smart-edge. They share the
same web UI and conventions, so what you learn in one carries over to the others.

| Simulator | What it simulates | Docs |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP device simulator | [Docs](https://smartedge-tech-dev.github.io/sme-bacnet-sim/) |
| **SME ModbusSim** (this project) | Modbus TCP / RTU / UDP / TLS slave (server) simulator | [Docs](https://smartedge-tech-dev.github.io/sme-modbus-sim/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 charging station (charge point) simulator | [Docs](https://smartedge-tech-dev.github.io/sme-ocpp-sim/) |

All open-source tools from smart-edge: <https://smartedge-tech.com/open-source/>
