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
| GET | `/api/version` | Simulator version |
| WS | `/ws` | Live stream of value changes, trace entries and events |

```bash
curl -X POST http://127.0.0.1:8081/api/devices/PCS-1/points/p_setpoint/write \
     -H "Content-Type: application/json" -d '{"value": 20}'
```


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
| `POST` | `/api/config/import` | Import a workbook (multipart `file`); `400` with an error list |
| `POST` | `/api/templates/reload` | Reload the user template directory; returns `loaded` and per-file `errors` |
| `POST` | `/api/templates/from-device/{device}` | Save a device's expanded points as a user template (`{"name", "overwrite"}`); `409` if it exists |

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
re-written from the model (only the keys that were set are kept, YAML comments are lost) and
`POST /api/config/save` writes it to the file. Errors: `404` unknown device, `409` name already used,
`400` validation error (the message lists each pydantic error as `field: message`). See [Device management](device-management.md).

## Statistics push

While at least one client is connected, `/ws` pushes the per-listener counters every 2 s:

![Per-listener statistics and a register trend](../assets/screenshots/en/stats.png)

```json
{"type": "stats", "t": 1764052800.0, "stats": {"tcp1": {"type": "tcp", "requests": {"3": 120}, "exceptions": {}, "clients": 1}}}
```

`stats` has the same shape as `GET /api/stats`.
