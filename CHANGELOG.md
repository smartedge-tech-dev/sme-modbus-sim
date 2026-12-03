# Changelog

All notable changes to SME ModbusSim are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.1] - 2026-12-03

### Fixed

- License compliance (#67): new `THIRD-PARTY-NOTICES` listing the third-party components of each distribution (runtime dependencies, SunSpec model definitions, CPython and the PyInstaller bootloader in the Windows exe, uvloop and the `python:3.12-slim` Debian base image in the Docker image). `scripts/third_party_licenses.py` generates the full license texts (`THIRD-PARTY-LICENSES.txt`, including httptools' vendored licenses, the pydantic-core / watchfiles SBOMs and CPython's LICENSE) for the platform being built.
- The Windows exe bundles `LICENSE`, `THIRD-PARTY-NOTICES` and `THIRD-PARTY-LICENSES.txt`; the GitHub Release attaches them next to the exe. The Docker image ships them in `/app`.

### Changed

- Copyright holder is `smartedge-tech.com` in `LICENSE` and in the web UI footer (`© 2026 smartedge-tech.com · MIT License · v<version>`) (#67).
- Package metadata uses `license = "MIT"` and `license-files` (`LICENSE`, `THIRD-PARTY-NOTICES`, the SunSpec `LICENSE`), requires `setuptools>=77`, and drops the deprecated `License ::` classifier, so `python -m build` no longer warns (#67). CI checks that the wheel and sdist carry the license files.
- README and docs License section: third-party components and the SunSpec Apache-2.0 license (#67).

## [0.6.0] - 2026-12-02

### Changed

- sme-sim-common 2.0.0: the dependency is now pinned, `sme-sim-common[xlsx]==2.0.0` (was `>=1.5.1,<2`), so a new common release never changes an installed simulator. Through common 2.0.0: `POST /api/simulation` checks its field types; a YAML key written twice is a 400 with its line; an empty `PUT /api/config` is a 400 and keeps the config; behavior edits reject unknown parameters (with a did-you-mean), non-finite values, `period <= 0` and `min > max`; config errors are sorted by line.
- Point write API (#44): `POST /api/devices/{device}/points/{point}/write` and `POST /api/write` answer 400 `{"detail", "error"}` for malformed bodies (invalid JSON, not an object, missing `value`, bad `writes` / `atomic`). `bit` / `bool` points accept only `true` / `false`, `0` / `1` and `on` / `off` / `yes` / `no`-style strings; `string` points reject objects, arrays and `null`; `enum` points reject non-integers. Writes from behaviors are unchanged.
- Config validation (#45): an initial `value` outside `min` / `max` or outside the datatype range (after `scale` / `offset`) is an error, blamed on the `value` column on CSV / Excel import. Devices that fail validation still take part in the duplicate-name and `unit_id` checks. Listener host:port / serial port clashes are reported once per clash with the listener's line. The unknown-template hint lists `--templates-dir`, `$SME_MODBUS_SIM_TEMPLATES` and `~/.sme-modbus-sim/templates`. `run` prints `PATH: invalid, N error(s)` like `validate`.
- CSV / Excel import (#46): missing CSV columns are listed in a warning instead of being ignored silently; behavior errors are reported on their row and the `behavior` column; overlap and duplicate-bit errors point at the later row and name the other one (`also row N`); CSV row numbers are physical lines (multi-line cells); an empty or header-only CSV is a 400; the Excel help row is skipped even when its first cell was cleared or rewritten.
- Web UI (#47): read-only behavior cells (`string` / `enum` / `sunspec_sf`) explain why on hover; YAML editor errors with a line are links that select and scroll to that line; error details that are objects or lists are shown as text instead of raw JSON.
- `--templates-dir` pointing at a missing directory or a file prints a warning (#48).
- Undo of a device delete after another edit restores the device as written (comments, quoting, spelled-out defaults) (sme-sim-common#52).
- Docs and packaging (#49): pip / pipx install instructions, `requirements-dev.txt` in the development guide, `pip install -e .[dev]` includes `pysunspec2`, absolute LICENSE link for PyPI, the `behavior-targets` response shapes, CSV row numbering.
- README and docs brought up to date with the 0.4-0.6 UI and API (feature list, CLI options, undo / unsaved marker / YAML error links, strict write validation, building the docs), and all screenshots regenerated from the current UI.
- Release process (#50): the light CI matrix applies only to PRs into `release/*`; a release tag must equal `__version__` and be on `main`; the PyPI upload runs automatically after the Windows exe and Docker images of the tag are built.

## [0.5.0] - 2026-12-02

### Changed

- sme-sim-common 1.5.1: the dependency floor is now `sme-sim-common[xlsx]>=1.5.1,<2`.
- Saving keeps your YAML (#35, sme-sim-common 1.5.0): File > Save, device edits, behavior edits, scan / replay apply and imports update the config text in place instead of re-dumping it. Comments, key order, quoting and flow / block style of unchanged parts are kept, and omitted keys are no longer written out with their defaults (`datatype` / `access` derived from the table included). Devices and points are matched by `name`, listeners by `id`. A file with CRLF line endings or a UTF-8 BOM keeps them (sme-sim-common 1.5.1), and an Excel import no longer adds `points: []` to devices whose points all come from their template.
- Config errors (#19): the generic part (path / line lookup, formatting, "did you mean", the ON / OFF hint) now comes from sme-sim-common 1.5.0; the Modbus message locator, protocol hints and one-pass checks are passed to it. `validate` prints `<file>: invalid, N error(s)` before the located lines; `error_details[].path` of `PUT /api/config` is the readable path (`devices[PCS-1].points[a].type`). `PUT /api/devices/{device}/config` reports located errors too.
- Behavior editor (sme-sim-common 1.5.0): `string` / `enum` / `sunspec_sf` points now answer 409 (not 400) with the reason, and the editor shows the reason instead of opening; `bool` / `bit` points offer only `pulse`, `expr`, `follow`. `GET /api/devices/{device}/behavior-targets` lists the allowed types per point.
- Config errors are reported in one pass (#19): `validate`, `run` and `PUT /api/config` no longer stop at the first validation level. A field error no longer hides an unknown `template:`, address overlaps, duplicate point / device names, `unit_id` / host:port clashes or unknown listener references elsewhere in the file, and all top-level problems are listed at once instead of one per run. Unknown templates get a hint and the device's YAML line.

## [0.4.0] - 2026-12-02

### Added

- Repeatable runs (#24): `simulation.seed` / `--seed N` (the flag wins) seeds the random behaviors (`random`, `random_walk`, `noise`, `expr` random functions) and the probability / jitter of fault rules once at start. sme-sim-common 1.4 has no seed hook, so its process-wide `random` generator is seeded; see Automation and CI for the limits.
- `GET /readyz` (#24): 200 when every Modbus listener is running, otherwise 503 with each listener's `status` / `error`; `/healthz` stays the token-free liveness probe.
- Docs: new **Automation and CI** page (en / ja / zh) with a docker compose example (healthcheck, volume, optional `SME_SIM_TOKEN`) and a pytest fixture that starts the simulator headless on free ports with a fixed seed.
- Behavior editor (sme-sim-common 1.4 F): click a point's Behavior cell to add, change or remove its behavior (form per parameter, or YAML); `PUT /api/devices/{device}/points/{point}/behavior`. Numeric points take every behavior, `bool` / `bit` points only `pulse`, `expr`, `follow`, `string` / `enum` / `sunspec_sf` points none (also enforced for direct REST calls: 400 with the reason). On a template device the edit is stored as a point override on that device; the template is not changed. Applying sets the unsaved-changes marker.
- sme-sim-common 1.4: the dependency floor is now `sme-sim-common[xlsx]>=1.4,<2`.
- Optional access token for the web UI / HTTP API / `/ws`: `--token TOKEN` or `SME_SIM_TOKEN` (Bearer header, or `/?token=` once in the browser for a cookie); `GET /healthz` stays open. Without a token nothing changes (#22).
- Unsaved-changes marker in the header (shared shell): config edits, imports and scan / replay apply make the config dirty, point values and scenarios do not; Save clears it, and leaving the page while dirty asks first.
- Undo for device delete and Excel / CSV import (undo bar for 10-15 s; config only, point values are not restored).
- The event log has a kind filter and Export CSV (`modbus-events-*.csv`).
- Import errors and warnings (Excel and CSV) are shown in the shared import result dialog (sheet / row / column table, copy all); the API adds `error_details` / `warning_details` next to the unchanged `errors` / `warnings` strings.
- Docker image: `HEALTHCHECK` on `GET /healthz`.
- Scenarios: save the current value of every point as a named scenario and restore it with one click (**File > Scenarios…**; `GET /api/scenarios`, `POST /api/scenarios`, `POST /api/scenarios/{name}/restore`, `DELETE /api/scenarios/{name}`), or download / upload the values as JSON (`GET` / `POST /api/snapshot`). Scenarios are stored in `scenarios/` next to the `-c` config file (`~/.sme-modbus-sim/scenarios/` with the bundled demo config). A restore skips and lists points that do not exist, warns when the snapshot comes from another configuration (point-name fingerprint) and warns about points whose behavior will overwrite the restored value.
- Bulk write: `POST /api/write` writes many points in one request with one event and one UI update; points that do not exist or reject their value are skipped and listed (`"atomic": true` writes nothing then). The points table has selection checkboxes and an "Apply to selected" bar that writes only the points that are selected and currently shown.
- CSV point table: **File > Export CSV point table** (`GET /api/config/csv`, UTF-8 with BOM) and **Import CSV point table…** (`.csv` to `POST /api/config/import`, with or without BOM). Same columns and row-level errors as the Excel Points sheet; listeners, devices and simulation settings are kept from the running configuration; devices with rows get exactly those points, devices without rows keep theirs (listed in a warning).
- Traffic panel decodes requests into points: each trace entry now carries the request range (`table`, `address`, `count`) and `hits` — the points in that range with their value decoded from the request (writes) or the response (reads), including `scale`, `offset` and SunSpec `scale_ref`. A request that covers only part of a multi-register point is shown as "partial" without a value. The panel shows the points as chips, can filter by point name, and JSONL export includes `hits`; `GET /api/trace` gains `?point=`. Existing trace fields are unchanged (see HTTP API > Trace records).
- `sme-modbus-sim init [PATH] [--preset minimal|serial|demo] [--force]` writes a commented starter configuration (default `./sme-modbus-sim.yaml`; an existing file is only replaced with `--force`).
- On start the simulator prints its Modbus listeners with the unit ids (devices) on each and one copyable `modpoll` command per listener (`0.0.0.0` shown as `127.0.0.1`).

### Changed

- Config errors are locatable (#19): `validate` and `run` print one line per error as `file:line: path: message` (no pydantic `input_value` / documentation link noise), with list items named by `name` / `id` (`devices[PCS-1].points[p_setpoint].datatype`), the YAML line found on a best-effort basis (also for model-level errors such as address overlap or duplicate `unit_id`, located by the device / point / listener name), YAML syntax errors with the real file name, and a short `(hint: ...)` for common mistakes (unquoted `ON` / `OFF`, `type:` instead of `datatype:`, misspelled keys, address overlap / out of range, duplicate unit_id / name / host:port). `PUT /api/config` returns the same lines (`line N: ...`); `detail` / `error` stay a string, `errors` and `error_details` (`path`, `line`) are added.
- Without `-c`, every run mode (pip, source tree, Docker, Windows exe) uses `~/.sme-modbus-sim/config.yaml`, created from the bundled demo on the first run; Save no longer writes into the package / source tree. The Docker image no longer passes `-c configs/demo-site.yaml`; keep the config with `-v sme-modbus-sim:/home/sim/.sme-modbus-sim`. A previously edited bundled demo file is not migrated.
- Live trace over the WebSocket is sent at most once per second with at most 100 entries per message; the older entries of a burst are counted in `dropped` and stay available in `GET /api/trace`.
- A listener port or web UI port that is already in use now stops the start with one `error:` line naming the port and what to change (`listeners[].port` or `--http-port`), exit code 2, instead of a traceback (exit code 3) after the web UI URL was already printed.
- Serial testing on one Windows PC moved from a long paragraph in the README and quick start to its own page (Getting started > Serial testing on Windows, English / Japanese / Chinese): option comparison, `serialloom-cli` steps and troubleshooting. The `port: pty` error on Windows now names SerialLoom and links to that page.
- `--help` lists all transports (TCP, UDP, TLS, RTU over TCP, serial RTU / ASCII) and every subcommand, and explains that `--host` / `--http-port` are for the web UI while the Modbus ports are set under `listeners:`.

### Fixed

- Pausing / changing the simulation speed was reset to running x1 by the next device add / delete / duplicate / undo when the config has no `simulation:` block; fixed by requiring sme-sim-common >= 1.4.1 (common#17).
- No pydantic `model_` protected-namespace warning for `identification.model_name` on older pydantic 2.x.
- Template point overrides (own points without `table`) are written back with only the keys they set: the model defaults (`scale: 1.0`, `offset: 0.0`) were written too and, read back, replaced the template's scale/offset (e.g. after attaching a recorded replay).

## [0.3.5] - 2026-12-01

### Changed

- README and documentation home page: a short Features list (transports, function codes, data types, behaviors, templates, fault injection, scan / record, web UI and API, packaging) replaces the long feature paragraphs and the roadmap, which only listed released items.

### Fixed

- Documentation checked against the code, in English, Japanese and Chinese: the Windows download is `sme-modbus-sim-v<version>-windows.exe`; the `sunspec_sf` datatype and the `scale_ref` / `nullable` point keys are listed in the configuration reference; TLS listeners are named where unit 0 / 255 aliasing, `disconnect`, `corrupt_crc` and `wrong_transaction_id` apply, and serial ASCII for `disconnect`; `expr` behaviors mention `pv(device, point)`, `t`, `dt` and `hour`; the TLS host-name note says the same in every language.

## [0.3.4] - 2026-11-28

### Fixed

- Windows exe: started without `-c`, it loaded and saved the demo config inside the temporary PyInstaller extraction directory, so every change saved from the web UI was lost when the exe exited. It now uses `~/.sme-modbus-sim/config.yaml` (created from the bundled demo site on the first run), next to the user templates; recordings saved next to the config land there too. `-c FILE`, pip / pipx, the source tree and Docker are unchanged.

## [0.3.3] - 2026-11-27

### Changed

- Own icon: the browser-tab favicon and the README / docs logo now show a Modbus master polling slaves on a shared bus, instead of the building mark inherited from SME BACnetSim.

## [0.3.2] - 2026-11-26

### Fixed

- `pip install` / `pipx install`: the demo configurations are now part of the package, so `sme-modbus-sim` without `-c` starts with the demo site instead of an empty configuration. The PyPI summary mentions UDP and TLS.

## [0.3.1] - 2026-11-26

### Fixed

- Modbus UDP listener on Windows: after answering a client that had already closed its port, the listener could stop receiving datagrams. ICMP port unreachable is no longer reported to the socket (`SIO_UDP_CONNRESET` off).

## [0.3.0] - 2026-11-26

### Added

- Modbus UDP listener (`type: udp`): one MBAP ADU per datagram, answered to the sender; unit routing and fault injection as on TCP. The read-only scan / record client also speaks UDP (`--transport udp`, Web UI).
- Modbus/TCP Security listener (`type: tls`, MB-TCP-Security v36): MBAP over TLS 1.2 / 1.3 with mutual authentication (`certificate`, `private_key`, `ca`, `client_auth`, `crl`) and role-based authorization from the client certificate role extension (`roles`; refused requests answer exception 01). The read-only scan / record client also speaks TLS (`--transport tls`, `--ca` / `--cert` / `--key`, Web UI).

## [0.2.0] - 2026-11-26

### Added

- Serial diagnostic function codes on `rtu` and `ascii` listeners: 07 Read Exception Status, 08 Diagnostics (sub-functions 00-04, 0A-12, 14, including Listen Only Mode and the ASCII input delimiter), 0B Get Comm Event Counter, 0C Get Comm Event Log and 11 Report Server ID. Bus counters are kept per listener, server counters, event counter and event log per device; fault injection exceptions are counted. TCP and RTU over TCP answer these function codes with exception 01. The interpretations of points the specifications leave open are listed in the configuration documentation.
- Serial Modbus ASCII listener (`type: ascii`): `:` ... CR LF frames with LRC, default 19200 baud 7E1, unfinished frames dropped after `char_timeout` (default 1 s) or on a new `:`. Lower-case hex accepted. Works with `port: pty`; fault injection `corrupt_crc` inverts the LRC.
- Serial listener `port: pty` (Linux, macOS, WSL2): ModbusSim creates a pseudo-terminal pair and the device under test opens the other end, optionally through a `link` symlink that is created at startup and removed on exit. No driver or root needed. The UI, the log and `/api/state` (`device`) show the path to open. Rejected at validation on Windows, with the alternatives in the message.

### Fixed

- Web UI: serial listeners were always shown as "not bound"; they now show their status and device instead of `host:port`.

## [0.1.0] - 2026-11-25

### Added

First release: a Modbus device simulator with a live web UI.

**Protocol**
- Own asyncio protocol core with MBAP and RTU framers; function codes 01 / 02 / 03 / 04 / 05 / 06 / 0F / 10 / 16 (mask write register) / 17 (read/write multiple registers) / 2B-0E (Read Device Identification, served from `identification`), with standard exception responses.
- Listeners: Modbus TCP, Modbus RTU over TCP and serial RTU (`type: rtu`, pyserial: COM port, tty or pyserial URL; default 19200 8E1) with t3.5 / t1.5 frame timing (`strict_timing`), broadcast and 248-255 address handling; a port that cannot be opened marks only that listener as `error`.
- One listener serves many unit IDs and one device can be attached to several listeners; `unit_id_mode` `strict` / `any`, `unknown_unit` `ignore` / `exception`.
- Data types `bool`, `bit`, `uint16`, `int16`, `uint32`, `int32`, `float32`, `uint64`, `int64`, `float64`, `string`, `enum`, `sunspec_sf`, with byte order / word order (ABCD, CDAB, BADC, DCBA), scale, offset, `scale_ref` and `nullable` points.

**Scan and record**
- Read-only `scan` / `record` of a real device (Modbus TCP, RTU over TCP, serial RTU; only FC 01/02/03/04 and 2B/0E are ever sent, rate-limited, per-request timeout): `scan` finds readable addresses in the given ranges, samples them and suggests datatypes with a confidence and reason (float32 ABCD / CDAB; uint32 / int32 from a changing low word, a small constant high word or consecutive zero-high-word pairs; int16; string, but not runs of close or consecutive integers; bool), then saves a user template or adds a device; `record` polls points into a replay CSV. CLI subcommands with a confirmation prompt (`-y` to skip), and `/api/scan/*` / `/api/record/*` background jobs (one at a time, cancellable, progress as WebSocket event `scan`). In the web UI, Scan and Record dialogs show the plan and ask for confirmation before anything is sent, and the scan preview lets you change each guessed point before saving.
- After a recording, "Attach replay to points" (`POST /api/scan/apply/replay`, `{device?, loop?, dry_run?}`) gives each recorded column's point a `replay` behavior on the CSV, listing the behaviors it replaces; a CSV with empty first-row cells is refused. Guess reasons carry a `reason_code` / `reason_params` so the web UI shows them in English, Japanese and Chinese (`reason` stays English for the CLI and API).

**Simulation**
- Behaviors `sine`, `random`, `random_walk`, `expr`, `follow`, `ramp`, `counter`, `pulse`, `replay` (CSV); min / max clamping, integer counter wrap-around, read-only point protection; cross-device coupling (the demo site couples PCS, BMS and meter; `configs/demo-coupled-site.yaml` adds a PV / load / battery / grid-meter site whose meter balances load − PV − battery).
- Fault injection: runtime rules (exception, delay, no response, disconnect, bad CRC, truncation, wrong ids, busy, freeze, refuse connections) via the Faults tab, `/api/faults` and YAML / JSON presets.

**Configuration and templates**
- YAML configuration (validated with pydantic) with automatic address allocation for template points, per-device undefined-address policy and device identification fields.
- Generic templates `battery_pcs`, `bms`, `power_meter`, `env_sensor`, `custom`.
- SunSpec templates `sunspec_pv_inverter` / `sunspec_meter` / `sunspec_der` (models 701–705) / `sunspec_battery` (models 802 / 803), generated from the public SunSpec model definitions (Apache-2.0; vendored from sunspec/models @ 90b4a33). Not affiliated with, endorsed by, or certified by SunSpec Alliance.
- User-local templates in `~/.sme-modbus-sim/templates/` (`--templates-dir`, `SME_MODBUS_SIM_TEMPLATES`), reload from the UI, and save a device as a template.
- Excel point table: export / blank template / import (sheets `Listeners`, `Devices`, `Points`; `extra` YAML column; Modicon `40001` addresses; errors reported by sheet, row and column).

**Web UI, API and CLI**
- Web UI (English / Japanese / Simplified Chinese): point table with live values over WebSocket, write from the UI, per-point history and trend, Modbus traffic log (trace), statistics with push, fault injection, device management (add / edit / delete, enum editing) and a template browser; light and dark themes; usable on narrow windows.
- REST API and WebSocket: `/api/state`, `/api/templates`, `/api/history`, point write, simulation control, config get / put / save, `/api/trace`, `/api/stats`, `/api/faults`, `/api/version`, `/ws`. Error responses carry a readable `error` message next to FastAPI's `detail`; adding or duplicating a device returns `{ok, name, device}`.
- CLI: `sme-modbus-sim [run]` (web UI on port 8081 by default), `validate [-c] CONFIG` (exit 0 = valid, 2 = config error, message on stderr; a function used as a value in an expression, e.g. `pv > 3`, is caught here instead of failing on every tick), `templates`, `scan`, `record`, `--version` (`sme-modbus-sim 0.1.0`).

**Packaging**
- Built on [sme-sim-common](https://pypi.org/project/sme-sim-common/) 1.1+, the engine, web shell, behaviors, templates and Excel core shared with SME BACnetSim.
- Windows one-file exe, multi-arch Docker image (amd64 / arm64 / arm/v7) with offline image archives, CI on Linux / Windows / macOS (Python 3.11 - 3.13), documentation site.
