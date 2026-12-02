# HTTP API

The web UI uses this API; you can script against it too. All routes are served on the UI port (default 8081).

| Method | Path | Description |
|---|---|---|
| GET | `/api/state` | Snapshot of simulation, listeners, devices and point values |
| GET | `/api/templates` | Available device templates and their parameters |
| GET | `/api/history/{device}/{point}` | Recent samples of a point |
| POST | `/api/devices/{device}/points/{point}/write` | Write a point, body `{"value": 12.5}` |
| POST | `/api/simulation` | Pause / resume and set the time scale: `{"running": true, "time_scale": 10}` |
| GET | `/api/config` | The current configuration as YAML |
| PUT | `/api/config` | Replace the configuration (YAML body); invalid files are rejected with the reason |
| POST | `/api/config/save` | Write the current configuration back to the config file |
| GET | `/api/trace` | Recent Modbus requests / responses; query `limit`, `unit`, `fc`, `listener`, `point` |
| GET | `/api/stats` | Request counters |
| GET | `/readyz` | Readiness: 200 when every listener is running, else 503 (see [Automation and CI](automation.md)) |
| GET | `/healthz` | Liveness: the web server answers; never needs the token |
| GET | `/api/version` | Simulator version |
| WS | `/ws` | Live stream of value changes, trace entries and events |

```bash
curl -X POST http://127.0.0.1:8081/api/devices/PCS-1/points/p_setpoint/write \
     -H "Content-Type: application/json" -d '{"value": 20}'
```

The body must be a JSON object with `value`. A malformed body (invalid JSON, not an object, no `value`) answers
`400` with `{"detail", "error"}`. Values are checked strictly: `bit` / `bool` take `true` / `false`, `0` / `1` or
the strings `1` / `true` / `on` / `yes` and `0` / `false` / `off` / `no`; `string` takes a string or a number (stored
as text), not an object, array or `null`; `enum` takes an integer within the datatype range or one of its labels,
not a fraction. A value outside `min` / `max` or the datatype range is also `400`. `POST /api/write` applies the
same checks per entry (see [Bulk write](#bulk-write-and-scenarios)); a `writes` that is not a list of objects or an
`atomic` that is not a boolean answers `400` as well.


## Trace records

Each `/api/trace` entry (and each entry of a WebSocket `{"type": "trace"}` message) keeps the original fields
(`ts`, `listener_id`, `peer`, `direction`, `raw`, `unit_id`, `function_code`, `summary`, `exception_code`,
`error`, `fault`) and adds:

| Field | Description |
|---|---|
| `table`, `address`, `count` | Data range of the request (`coil` / `discrete` / `input` / `holding`). An rx entry gives the write range when the request writes (FC17: the write part), a tx entry the read range when it reads. `null` for requests without a data range |
| `hits` | Points in that range, decoded at the time of the event; `[]` = the range holds no point, `null` = not decodable (no data range, exception response, unknown unit, broadcast, error) |
| `hits_more` | Only when more than 32 points were hit: the number left out of `hits` |

One `hits` item: `point`, `device`, `table`, `address`, `registers`, `coverage` (`full` / `partial`), plus
`bit` (bit points), `units`, `words` (the register words / bits of the request or response that fall on the
point), `value` (decoded with `scale`, `offset`, `scale_ref`; only for `full` coverage), `label` (enum label) and
`first_word_index` (`partial` only: index inside the point of the first covered register).

- Reads: the rx entry lists the points without values, the tx entry carries the values of the response.
- Writes: the rx entry carries the written values (FC16 mask write: points only).
- A request that covers only part of a multi-register point (e.g. one word of a `float32`) is marked
  `partial` and never decoded into a value. Partial writes are rejected with exception 02 by the device.

`GET /api/trace?point=p_ac` keeps the entries with a hit whose point name contains the text (case-insensitive).
The WebSocket sends trace entries at most once per second and at most 100 per message; the older ones of a
burst are left out of the live stream (`"dropped": n`) but stay in `/api/trace`.

## Excel and user templates

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/config/xlsx` | Running configuration as `.xlsx` |
| `GET` | `/api/config/xlsx-template` | Blank workbook |
| `POST` | `/api/config/import` | Import a workbook (`.xlsx`) or a CSV point table (`.csv`, see Excel point table > CSV point table) (multipart `file`); `400` with an error list |
| `GET` | `/api/config/csv` | Points of the running configuration as CSV (UTF-8 with BOM) |
| `POST` | `/api/templates/reload` | Reload the user template directory; returns `loaded` and per-file `errors` |
| `POST` | `/api/templates/from-device/{device}` | Save a device's expanded points as a user template (`{"name", "overwrite"}`); `409` if it exists |

## Bulk write and scenarios

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/write` | Write many points: `{"writes": [{"device", "point", "value"}, ...], "atomic": false}` |
| `GET` | `/api/snapshot` | Current value of every point (`?download=true`: as a `.json` attachment) |
| `POST` | `/api/snapshot` | Restore a snapshot (the JSON of `GET /api/snapshot`) |
| `GET` | `/api/scenarios` | Named scenarios: `{"dir", "fingerprint", "scenarios": [{"name", "created", "points", "fingerprint", "matches"}]}` |
| `POST` | `/api/scenarios` | Save the current values as `{"name"}` (`"overwrite": true` to replace; `"snapshot": {...}` stores an uploaded snapshot instead); `409` if it exists |
| `GET` | `/api/scenarios/{name}` | The stored snapshot (`?download=true`: as `{name}.json`) |
| `POST` | `/api/scenarios/{name}/restore` | Restore a named scenario |
| `DELETE` | `/api/scenarios/{name}` | Delete a named scenario |

**Bulk write** checks every value like the single-point write (min / max and datatype range; `access` is not
checked) and writes all accepted points in one pass: one event in the log, one update to the UI. A point that
does not exist or rejects its value is not written and is listed in `skipped`
(`{"applied": [{"device", "point", "value"}], "skipped": [{"device", "point", "reason"}]}`). With
`"atomic": true` nothing is written when any entry would be skipped: `400` with `{"detail": {"message", "errors": [...]}}`.
Only the listed points are touched; the web UI sends the points that are selected **and** shown (a selection
hidden by the filter or on another device is not written).

**Snapshots / scenarios** are runtime state, never written to the config file:

```json
{"version": 1, "name": "full-load", "created": "2026-12-02T10:00:00+00:00", "fingerprint": "3f9c0a1b2c3d4e5f",
 "values": {"PCS-1": {"p_setpoint": 12.5, "mode": 2}}, "behaviors": {"PCS-1": {"soc": "random_walk"}}}
```

Values are as `GET /api/state` shows them (`enum`: the number; NaN / not implemented: `null`). A restore writes
point by point (bits of a shared register stay independent; `sunspec_sf` points first) and answers
`{"applied": N, "skipped": [{"device", "point", "reason"}], "warnings": [...]}`:

- points that do not exist in the running configuration, or reject their value, are skipped and listed;
- `fingerprint` is a hash of all `device/point` names: if it differs, a warning says the snapshot comes from
  another configuration (matching points are still restored);
- points driven by a behavior are restored, but a warning says the behavior overwrites them on the next tick
  (they are not frozen; use a `freeze` fault rule to hold them).

Named scenarios are files `<name>.json` (name: 1-64 characters of `A-Z a-z 0-9 . _ -`) in `scenarios/` next to
the config file given with `-c`. With the bundled demo config they go to `~/.sme-modbus-sim/scenarios/` (never
into the install directory); the Windows exe's default `~/.sme-modbus-sim/config.yaml` also uses that folder.
The web UI has **File > Scenarios…**: pick a scenario and restore it with one click, save the current values,
download / upload JSON.

## Fault injection

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/faults` | Rule list `{"rules": [...]}` (with `triggers`, `matches`, `active`) |
| `POST` | `/api/faults` | Create a rule (JSON); returns it with its `id` |
| `PUT` | `/api/faults/{id}` | Update a rule; omitted fields keep their value |
| `DELETE` | `/api/faults/{id}` | Delete a rule |
| `POST` | `/api/faults/clear` | Delete all rules |
| `POST` | `/api/faults/preset` | Load a YAML / JSON preset (body); replaces all rules, `?replace=false` appends |
| `GET` | `/api/faults/export` | Rules as `faults.json` |

Changes are pushed on `/ws` as `{"type": "faults", "rules": [...]}`. See [Fault injection](faults.md).

## Device management

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/devices` | Add a device (JSON: `name`, `unit_id`, optional `listeners`, `template`, `params`, `points`, ...) |
| `POST` | `/api/devices/{name}/duplicate` | Copy a device; optional JSON `{"name", "unit_id"}`, defaults `{name}_copy` and the next free unit id on the same listeners |
| `DELETE` | `/api/devices/{name}` | Delete a device |
| `GET` | `/api/devices/{name}/config` | That device's configuration as YAML |
| `PUT` | `/api/devices/{name}/config` | Replace that device with the YAML body (a rename is allowed) |

Every change is validated and applied with the same reload as `PUT /api/config`; the running configuration is
updated in place (only the keys that were set are written; comments and layout of unchanged parts are kept) and
`POST /api/config/save` writes it to the file. Errors: `404` unknown device, `409` name already used,
`400` validation error with the reason (`PUT /api/devices/{name}/config` locates each error like `PUT /api/config`: `line N: path: message`, plus `errors` and `error_details` with `path` / `line`). See [Device management](device-management.md).

## Statistics push

While at least one client is connected, `/ws` pushes the per-listener counters every 2 s:

![Per-listener statistics and a register trend](../assets/screenshots/en/stats.png)

```json
{"type": "stats", "t": 1764052800.0, "stats": {"tcp1": {"type": "tcp", "requests": {"3": 120}, "exceptions": {}, "clients": 1}}}
```

`stats` has the same shape as `GET /api/stats`.

## Authentication

Without a token nothing changes. With `--token TOKEN` or the environment variable `SME_SIM_TOKEN` (the option wins)
every route and `/ws` needs it, except `GET /healthz`:

- scripts: `Authorization: Bearer TOKEN` (`curl -H "Authorization: Bearer $SME_SIM_TOKEN" http://HOST:8081/api/state`)
- browser: open `http://HOST:8081/?token=TOKEN` once; the server sets an HttpOnly cookie (`sme_sim_token_<port>`)
  and redirects to the URL without the token. Without the cookie a browser gets a small token page.
- wrong / missing token: HTTP 401; WebSocket close 1008 (with a token set, `/ws` also needs a same-origin `Origin`).

The token protects only the web UI / HTTP API port, not the Modbus listeners. Docker: `-e SME_SIM_TOKEN=...`.

## Unsaved changes, undo, import errors

- `GET /api/state` and the first `/ws` frame carry `dirty` (the running config differs from the file) and
  `has_file`; `/ws` sends `{"type": "dirty", "dirty": bool}` when it changes. Config edits (device add / edit /
  delete, Excel / CSV import, YAML apply, scan and replay apply) make it dirty, point values and scenarios do not;
  `POST /api/config/save` clears it.
- `DELETE /api/devices/{name}` and a successful `POST /api/config/import` answer `{"ok": true, ..., "undo": TOKEN}`.
  `POST /api/undo/{TOKEN}` (within 120 s, once) brings the device back at its list position, or the config from
  before the import (with its comments); point values are not restored (`"runtime_restored": false`). 404 = unknown
  or expired token, 409 = the config changed after the import.
- A failed import answers 400 with `errors: [str]` plus `error_details: [{sheet, row?, column?, message, path?}]`
  (CSV errors use sheet `CSV`; `row` is the physical file line where the record starts, so a quoted cell spanning several lines does not shift the rows after it); warnings come with `warning_details`.

## Behavior editor

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/behaviors` | Behavior types and their parameters (`{"types": [...], "editable": true}`) |
| `GET` | `/api/devices/{device}/behavior-targets` | Points of the device that take a behavior, with the behavior types each accepts (shapes below) |
| `PUT` | `/api/devices/{device}/points/{point}/behavior` | Set a point's behavior: `{"behavior": {...}}`, `{"behavior": null}` (remove) or `{"yaml": "type: sine
..."}` |

The spec is checked against the parameter schema, then against the point datatype (numeric: every type; `bool` / `bit`: `pulse`, `expr`, `follow`; `string` / `enum` / `sunspec_sf`: refused). A type the point does not take answers 400 naming the allowed types; a `string` / `enum` / `sunspec_sf` point answers 409 with the reason in `detail`; an unknown device or point 404. `GET /api/devices/{device}/behavior-targets` lists the points that take a behavior (`points`) and, per point, `targets`, one item per point in one of three shapes: a plain point-name string (`"p_setpoint"`) is a numeric point and accepts every behavior type; `{point, behavior_kinds}` is a `bit` / `bool` point and accepts only the listed types; `{point, editable: false, reason}` is a `string` / `enum` / `sunspec_sf` point that takes no behavior (`PUT .../behavior` answers 409 with that reason). The change is applied like a device edit (running configuration + reload, unsaved-changes marker on; **File > Save** writes the file). On a template device it is stored as a point override on that device (`"override": true` in the answer). Each point in the snapshot carries `behavior_spec` (the full spec) and `behavior_edit` (`"all"`, `"bit"` or `null`).
