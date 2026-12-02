"""FastAPI app: REST ``/api/*`` + WebSocket ``/ws`` + static UI.

The generic routes (``/``, ``/api/version``, ``/api/state``, ``/api/config*``, Excel import / export, device
templates, device CRUD, ``/api/simulation``, ``/ws``, the ``/sme-sim-common`` and ``/static`` mounts) come from
``sme_sim_common.web.make_base_app``. This module adds the Modbus routes: point write-back and history, the
protocol trace, per-listener statistics and fault injection ``/api/faults*`` (design 5.4; runtime state, never
written to the YAML config). Errors are ``{"detail": ..., "error": ...}``.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from sme_sim_common.behaviors import ReplayTable
from sme_sim_common.templates import NAME_RE
from sme_sim_common.web import bad, make_base_app

from . import __version__
from . import csvtable
from . import scan as sc
from . import scenarios as scn
from . import templates as tpl
from . import xlsx
from .config import DeviceConfig, SimConfig, atomic_write_text
from .config_errors import CONFIG_ERRORS
from .engine import Engine, behavior_kinds

STATIC = Path(__file__).resolve().parent / "static"


async def write_body(request: Request) -> Dict[str, Any]:
    """The request body as a JSON object; anything else is a 400 in the ``bad()`` shape (not FastAPI's 422)."""
    try:
        body = await request.json()
    except ValueError:
        raise bad(400, "request body is not valid JSON") from None
    if not isinstance(body, dict):
        raise bad(400, "request body must be a JSON object")
    return body


def next_free_unit(cfg: SimConfig, listeners: List[str]) -> Optional[int]:
    """Lowest unit id 1..247 not used by any device sharing one of ``listeners``."""
    used = {d.unit_id for d in cfg.devices if set(cfg.device_listeners(d)) & set(listeners)}
    return next((u for u in range(1, 248) if u not in used), None)


def duplicate_unit(engine: Engine, dev: Dict[str, Any], name: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """``duplicate_hook`` of the device CRUD routes: the copy gets ``body["unit_id"]`` or the lowest unit id that
    is free on the source device's listeners."""
    unit = body.get("unit_id")
    if unit is None:
        listeners = list(dev["listeners"]) if dev.get("listeners") is not None else \
            [lc.id for lc in engine.config.listeners]
        unit = next_free_unit(engine.config, listeners)
        if unit is None:
            raise bad(400, f"no free unit id (1..247) on listeners {listeners}")
    return {**dev, "unit_id": unit}


def modbus_router(engine: Engine, config_path: Optional[str | Path] = None) -> APIRouter:
    """Modbus-specific routes (matched before the static mounts)."""
    r = APIRouter()
    if config_path is None:
        config_path = getattr(engine, "config_path", None)

    def point_or_404(device: str, point: str):
        try:
            return engine._point(device, point)
        except KeyError as e:
            raise bad(404, str(e).strip("'\"")) from None

    @r.get("/api/history/{device}/{point}")
    async def history(device: str, point: str):
        point_or_404(device, point)
        return {"device": device, "point": point, "history": engine.history(device, point)}

    @r.post("/api/devices/{device}/points/{point}/write")
    async def write_point(device: str, point: str, request: Request):
        point_or_404(device, point)
        body = await write_body(request)
        if "value" not in body:
            raise bad(400, "missing field 'value'")
        try:
            value = engine.set_point(device, point, body["value"])
        except (ValueError, TypeError) as e:
            raise bad(400, e) from None
        return {"device": device, "point": point, "value": value}

    @r.post("/api/write")
    async def bulk_write(request: Request):
        """Many points in one request (one event, one broadcast). Points that do not exist or reject their value
        are skipped and listed; with ``atomic`` nothing is written then (400). A malformed body (``writes`` not
        a list of objects, ``atomic`` not a boolean) is a 400 before anything is written."""
        body = await write_body(request)
        writes, atomic = body.get("writes"), body.get("atomic", False)
        if not isinstance(writes, list):
            raise bad(400, "'writes' must be a list of {device, point, value} objects")
        bad_items = [i for i, w in enumerate(writes) if not isinstance(w, dict)]
        if bad_items:
            raise bad(400, f"'writes' item(s) {bad_items} must be {{device, point, value}} objects")
        if not isinstance(atomic, bool):
            raise bad(400, "'atomic' must be true or false")
        res = engine.set_points(writes, atomic=atomic)
        if atomic and res["skipped"]:
            raise bad(400, f"{len(res['skipped'])} write(s) rejected, nothing written",
                      errors=[f"{s['device']}/{s['point']}: {s['reason']}" for s in res["skipped"]])
        return res

    add_scenario_routes(r, engine, config_path)

    @r.get("/api/trace")
    async def trace(limit: int = 200, unit: Optional[int] = None, fc: Optional[int] = None,
                    listener: Optional[str] = None, point: Optional[str] = None):
        return engine.trace(min(max(limit, 0), 2000), unit, fc, listener, point)

    @r.get("/api/stats")
    async def stats():
        return engine.stats_snapshot()

    @r.get("/readyz")
    async def readyz():
        """Readiness (issue #24): 200 when every listener is running, else 503 with the listener states.
        ``GET /healthz`` (common) is liveness only; it needs no token, this route does when one is set."""
        listeners = {lid: {"status": s["status"], "error": s["error"]} for lid, s in engine.stats_snapshot().items()}
        ready = all(s["status"] == "running" and not s["error"] for s in listeners.values())
        return JSONResponse({"ready": ready, "listeners": listeners}, status_code=200 if ready else 503,
                            headers={"Cache-Control": "no-store"})

    # ---- fault injection (design 5.4)

    async def json_object(request: Request) -> Dict[str, Any]:
        try:
            data = json.loads(await request.body() or b"{}")
        except ValueError as e:
            raise bad(400, f"invalid JSON: {e}") from None
        if not isinstance(data, dict):
            raise bad(400, "a fault rule is a JSON object")
        return data

    @r.get("/api/faults")
    async def faults_list():
        return {"rules": engine.faults.list()}

    @r.post("/api/faults")
    async def faults_create(request: Request):
        try:
            rule = engine.faults.add(await json_object(request))
        except ValueError as e:
            raise bad(400, e) from None
        engine.log_event("fault", f"fault rule {rule['id']} added ({rule['action']})")
        return rule

    @r.put("/api/faults/{rule_id}")
    async def faults_update(rule_id: str, request: Request):
        data = await json_object(request)
        try:
            return engine.faults.update(rule_id, data)
        except KeyError as e:
            raise bad(404, str(e).strip("'\"")) from None
        except ValueError as e:
            raise bad(400, e) from None

    @r.delete("/api/faults/{rule_id}")
    async def faults_delete(rule_id: str):
        try:
            engine.faults.delete(rule_id)
        except KeyError as e:
            raise bad(404, str(e).strip("'\"")) from None
        engine.log_event("fault", f"fault rule {rule_id} deleted")
        return {"ok": True}

    @r.post("/api/faults/clear")
    async def faults_clear():
        engine.faults.clear()
        engine.log_event("fault", "all fault rules deleted")
        return {"ok": True}

    @r.post("/api/faults/preset")
    async def faults_preset(request: Request, replace: bool = True):
        text = (await request.body()).decode("utf-8")
        try:
            rules = engine.faults.load(yaml.safe_load(text) if text.strip() else [], replace=replace)
        except yaml.YAMLError as e:
            raise bad(400, f"invalid YAML / JSON: {e}") from None
        except ValueError as e:
            raise bad(400, e) from None
        engine.log_event("fault", f"fault preset loaded ({len(rules)} rules)")
        return {"rules": rules}

    @r.get("/api/faults/export")
    async def faults_export():
        return Response(json.dumps(engine.faults.export(), indent=2, ensure_ascii=False) + "\n",
                        media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="faults.json"'})

    add_scan_routes(r, engine)
    return r


# ---- scan / record of a real device (design 20261125-0003; always available, decision S5)

def _num(body: Dict[str, Any], key: str, default: float, lo: float, hi: float) -> float:
    v = body.get(key, default)
    if v is None:
        v = default
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise bad(400, f"{key}: not a number") from None
    if not lo <= v <= hi:
        raise bad(400, f"{key}: must be in {lo:g}..{hi:g}")
    return v


def _scan_request(body: Dict[str, Any]):
    """(client, unit, ranges, scan kwargs, plan) from a scan request body; nothing is connected."""
    rate = _num(body, "rate", 10, 0.1, 100)
    timeout = _num(body, "timeout", 1, 0.05, 30)
    samples = int(_num(body, "samples", 3, 1, 10))
    interval = _num(body, "sample_interval", 1, 0, 60)
    block = body.get("block_size")
    block = int(_num(body, "block_size", 0, 1, 125)) if block is not None else None
    max_timeouts = int(_num(body, "max_timeouts", 3, 1, 100))
    try:
        unit = sc.check_unit(body.get("unit", 1))
        ranges = sc.parse_ranges(body.get("ranges") or [])
        client = sc.make_client(body.get("target") or {}, timeout=timeout, rate=rate)
    except ValueError as e:
        raise bad(400, e) from None
    plan = sc.scan_plan(client.endpoint, unit, ranges, rate, samples, interval, block, timeout)
    kw = {"samples": samples, "sample_interval": interval, "block_size": block, "max_timeouts": max_timeouts}
    return client, unit, ranges, kw, plan


def _record_request(engine: Engine, body: Dict[str, Any]):
    """(client, unit, points, (byte_order, word_order), period, duration, csv path, plan)."""
    rate = _num(body, "rate", 10, 0.1, 100)
    timeout = _num(body, "timeout", 1, 0.05, 30)
    period = _num(body, "period", 1, 0.1, 3600)
    duration = _num(body, "duration", 60, 0, 7 * 86400)
    sources = [k for k in ("device", "template", "points") if body.get(k)]
    if len(sources) != 1:
        raise bad(400, "give exactly one of device (a configured device name), template (a template name) "
                       "or points (a point list)")
    if sources == ["device"]:
        dev = next((d for d in engine.config.devices if d.name == body["device"]), None)
        if dev is None:
            raise bad(404, f"device {body['device']!r} not found")
    try:
        unit = sc.check_unit(body.get("unit", 1))
        client = sc.make_client(body.get("target") or {}, timeout=timeout, rate=rate)
        if sources == ["template"]:
            dev = DeviceConfig(name="record", unit_id=1, template=str(body["template"]))
        elif sources == ["points"]:
            dev = DeviceConfig(name="record", unit_id=1, points=body["points"])
        points = sc.record_points(tpl.expand_device(dev))
        plan = sc.record_plan(client.endpoint, unit, points, period, duration, rate)
    except ValueError as e:
        raise bad(400, e) from None
    name = str(body.get("file") or f"record-{time.strftime('%Y%m%d-%H%M%S')}.csv")
    if Path(name).name != name or not name.lower().endswith(".csv"):
        raise bad(400, "file: a plain file name ending in .csv (saved next to the config file)")
    path = Path(engine.base_dir or Path.cwd()) / name
    plan["file"] = str(path)
    src = sources[0]
    plan["source"] = {src: body[src] if src != "points" else len(body["points"])}
    return client, unit, points, (dev.byte_order, dev.word_order), period, duration, path, plan


def add_scan_routes(r: APIRouter, engine: Engine) -> None:
    jobs = sc.ScanJobs(engine.publish, engine.log_event)
    engine.scan_jobs = jobs

    async def body_of(request: Request) -> Dict[str, Any]:
        try:
            data = json.loads(await request.body() or b"{}")
        except ValueError as e:
            raise bad(400, f"invalid JSON: {e}") from None
        if not isinstance(data, dict):
            raise bad(400, "expected a JSON object")
        return data

    def start(kind, plan, client, run):
        try:
            return jobs.start(kind, plan, client, run)
        except sc.JobBusy as e:
            raise bad(409, e) from None

    @r.post("/api/scan/plan")
    async def scan_plan(request: Request):
        return _scan_request(await body_of(request))[4]

    @r.post("/api/scan/start")
    async def scan_start(request: Request):
        client, unit, ranges, kw, plan = _scan_request(await body_of(request))
        return start("scan", plan, client, lambda progress, cancel: sc.scan(
            client, unit, ranges, progress=progress, cancel=cancel, **kw))

    @r.post("/api/record/plan")
    async def record_plan(request: Request):
        return _record_request(engine, await body_of(request))[7]

    @r.post("/api/record/start")
    async def record_start(request: Request):
        client, unit, points, orders, period, duration, path, plan = _record_request(engine, await body_of(request))
        return start("record", plan, client, lambda progress, cancel: sc.record(
            client, unit, points, period, duration, path, byte_order=orders[0], word_order=orders[1],
            progress=progress, cancel=cancel))

    @r.get("/api/scan/job")
    async def job_get():
        job = jobs.summary(with_result=True)
        if job is None:
            raise bad(404, "no scan / record job yet")
        return job

    @r.post("/api/scan/job/cancel")
    async def job_cancel():
        if not jobs.cancel():
            raise bad(409, "no running job")
        return {"ok": True}

    @r.get("/api/scan/job/csv")
    async def job_csv():
        job = jobs.job
        if not job or job["kind"] != "record" or not job.get("result"):
            raise bad(404, "no finished record job")
        path = Path(job["result"]["path"])
        if not path.is_file():
            raise bad(404, f"{path} no longer exists")
        return FileResponse(path, media_type="text/csv", filename=path.name)

    def scan_result() -> Dict[str, Any]:
        job = jobs.job
        if not job or job["kind"] != "scan" or job["state"] != "done" or not job.get("result"):
            raise bad(409, "no finished scan to apply")
        return job["result"]

    @r.post("/api/scan/apply/template")
    async def apply_template(request: Request):
        body = await body_of(request)
        result = scan_result()
        name = body.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise bad(400, "name: required (letters, digits, _ . -)")
        try:
            doc = sc.to_template(result, body.get("edits"), name=name, title=body.get("title"),
                                 description=body.get("description"))
        except ValueError as e:
            raise bad(400, e) from None
        tdir = tpl.templates_dir()
        path = tdir / f"{name}.yaml"
        if path.exists() and not body.get("overwrite"):
            raise bad(409, f"{path} already exists (set overwrite to replace it)")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(path, sc.template_yaml(doc, result))
        except OSError as e:
            raise bad(400, f"cannot write {path}: {e.strerror or e}") from None
        mine = [e for e in tpl.load_user_templates(tdir) if Path(e["path"]) == path]
        if mine:
            raise bad(400, f"saved {path} but it does not load: {mine[0]['error']}")
        engine.log_event("config", f"scan result saved as user template {name!r} ({path})")
        return {"ok": True, "name": name, "path": str(path), "points": len(doc["points"])}

    @r.post("/api/scan/apply/device")
    async def apply_device(request: Request):
        body = await body_of(request)
        # config read-modify-reload under the common edit lock (sme-sim-common#42)
        async with engine.config_lock:
            result = scan_result()
            name = body.get("name")
            if not isinstance(name, str) or not name:
                raise bad(400, "name: required")
            if any(d.name == name for d in engine.config.devices):
                raise bad(409, f"device {name!r} already exists")
            listeners = body.get("listeners")
            unit = body.get("unit_id")
            if unit is None:
                unit = next_free_unit(engine.config, listeners if listeners is not None else
                                      [lc.id for lc in engine.config.listeners])
                if unit is None:
                    raise bad(400, "no free unit id (1..247)")
            try:
                dev = sc.to_device(result, body.get("edits"), name=name, unit_id=int(unit), listeners=listeners)
                data = engine.config.model_dump(mode="json", exclude_unset=True, exclude_none=True)
                data["devices"] = [*data.get("devices", []), dev]
                cfg = SimConfig.model_validate(data)
            except (TypeError, ValueError) as e:
                raise bad(400, e) from None
            try:
                await engine.reload(cfg)
            except Exception as e:  # noqa: BLE001 - the old config keeps running
                raise bad(400, e) from None
            engine.log_event("config", f"device {name} added from scan of {result.get('target')}")
            return {"ok": True, "name": name, "device": dev}

    @r.post("/api/scan/apply/replay")
    async def apply_replay(request: Request):
        """Give every recorded column's point a ``replay`` behavior on the recorded CSV (design §6). Body
        ``{device?, loop? = true, dry_run? = false}``; ``device`` defaults to the recorded device and is required
        when the recording came from a template or a point list. Same path as device edits: in-memory config +
        reload (the config file is written only by File > Save)."""
        body = await body_of(request)
        # config read-modify-reload under the common edit lock (sme-sim-common#42)
        async with engine.config_lock:
            job = jobs.job
            if not job or job["kind"] != "record" or job["state"] == "running" or not job.get("result"):
                raise bad(409, "no finished record job to apply")
            res, src = job["result"], job["plan"].get("source") or {}
            name = body.get("device") or src.get("device")
            if not name:
                what = f"template {src['template']!r}" if src.get("template") else "a point list"
                raise bad(400, f"device: required (the recording was made from {what}, not from a configured device)")
            loop = body.get("loop", True)
            if not isinstance(loop, bool):
                raise bad(400, "loop: true or false")
            idx = next((i for i, d in enumerate(engine.config.devices) if d.name == name), None)
            if idx is None:
                raise bad(400, f"device {name!r} not found")
            cols = list(res.get("columns") or [])
            if res.get("missing_first"):
                raise bad(400, f"the first row of {Path(res['path']).name} has empty cells for {res['missing_first']}: "
                               "replay cannot start a column without a value (and rejects the whole file), so no "
                               "replay was attached - fill those cells or delete that row first")
            path = Path(res["path"])
            try:
                ReplayTable(path)
            except ValueError as e:
                raise bad(400, f"the recorded CSV cannot be replayed: {e}") from None
            expanded = {p.name: p for p in tpl.expand_device(engine.config.devices[idx])}
            missing = [c for c in cols if c not in expanded]
            if missing:
                raise bad(400, f"device {name!r} has no points {missing} (recorded columns)")
            base = Path(engine.base_dir or Path.cwd())
            try:
                file = path.resolve().relative_to(base.resolve()).as_posix()
            except ValueError:
                file = str(path)
            data = engine.config.model_dump(mode="json", exclude_unset=True, exclude_none=True)
            own = data["devices"][idx].setdefault("points", [])
            replaced = []
            for c in cols:
                spec = {"type": "replay", "file": file, "column": c, "loop": loop}
                if expanded[c].behavior:
                    replaced.append({"point": c, "previous_behavior": expanded[c].behavior})
                pt = next((p for p in own if p.get("name") == c), None)
                if pt is None:
                    own.append({"name": c, "behavior": spec})  # override of a template point
                else:
                    pt["behavior"] = spec
            out = {"ok": True, "device": name, "file": file, "loop": loop, "points": cols, "replaced": replaced}
            if body.get("dry_run"):
                return {**out, "dry_run": True}
            try:
                cfg = SimConfig.model_validate(data)
            except (TypeError, ValueError) as e:
                raise bad(400, e) from None
            try:
                await engine.reload(cfg)
            except Exception as e:  # noqa: BLE001 - the old config keeps running
                raise bad(400, e) from None
            engine.log_event("config", f"device {name}: replay of {file} attached to {len(cols)} points")
            return out


# ---- scenario snapshots, CSV point table (issue #21)

def _json_download(data: Any, filename: str) -> Response:
    return Response(json.dumps(data, indent=2, ensure_ascii=False) + "\n", media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def add_scenario_routes(r: APIRouter, engine: Engine, config_path: Optional[str | Path]) -> None:
    store = scn.ScenarioStore(scn.scenarios_dir(config_path))

    async def body_of(request: Request) -> Any:
        try:
            return json.loads(await request.body() or b"{}")
        except ValueError as e:
            raise bad(400, f"invalid JSON: {e}") from None

    def name_or_400(name: Any) -> str:
        try:
            return scn.check_name(name)
        except ValueError as e:
            raise bad(400, e) from None

    def restore(snap: Any) -> Dict[str, Any]:
        try:
            return scn.restore(engine, snap)
        except ValueError as e:
            raise bad(400, e) from None

    @r.get("/api/snapshot")
    async def snapshot_get(download: bool = False):
        snap = scn.take(engine)
        return _json_download(snap, f"snapshot-{time.strftime('%Y%m%d-%H%M%S')}.json") if download else snap

    @r.post("/api/snapshot")
    async def snapshot_restore(request: Request):
        return restore(await body_of(request))

    @r.get("/api/scenarios")
    async def scenarios_list():
        return {"dir": str(store.dir), "fingerprint": scn.fingerprint(engine),
                "scenarios": store.list(scn.fingerprint(engine))}

    @r.post("/api/scenarios")
    async def scenarios_save(request: Request):
        """``{name, overwrite?, snapshot?}``: save the current values (or the given snapshot) as ``name``."""
        body = await body_of(request)
        if not isinstance(body, dict):
            raise bad(400, "expected a JSON object")
        name = name_or_400(body.get("name"))
        snap = body.get("snapshot")
        try:
            snap = scn.validate(snap) if snap is not None else scn.take(engine, name)
            path = store.save(name, snap, overwrite=bool(body.get("overwrite")))
        except FileExistsError as e:
            raise bad(409, e) from None
        except ValueError as e:
            raise bad(400, e) from None
        except OSError as e:
            raise bad(400, f"cannot write {store.path(name)}: {e.strerror or e}") from None
        engine.log_event("config", f"scenario {name!r} saved ({path})")
        return {"ok": True, "name": name, "path": str(path),
                "points": sum(len(v) for v in snap["values"].values())}

    def load(name: str) -> Dict[str, Any]:
        name_or_400(name)
        try:
            return store.load(name)
        except KeyError as e:
            raise bad(404, str(e).strip("'\"")) from None
        except (OSError, ValueError) as e:
            raise bad(400, e) from None

    @r.get("/api/scenarios/{name}")
    async def scenarios_get(name: str, download: bool = False):
        snap = load(name)
        return _json_download(snap, f"{name}.json") if download else snap

    @r.post("/api/scenarios/{name}/restore")
    async def scenarios_restore(name: str):
        return {"name": name, **restore(load(name))}

    @r.delete("/api/scenarios/{name}")
    async def scenarios_delete(name: str):
        name_or_400(name)
        try:
            store.delete(name)
        except KeyError as e:
            raise bad(404, str(e).strip("'\"")) from None
        engine.log_event("config", f"scenario {name!r} deleted")
        return {"ok": True}

    @r.get("/api/config/csv")
    async def config_csv():
        return Response(csvtable.export_csv(engine.config), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{csvtable.EXPORT_FILE}"'})


# ---- behavior editor (sme-sim-common 1.4 feature F): which points take which behaviors, and where edits land

def behavior_validate(engine: Engine, key: Any, point: str, spec: Optional[Dict[str, Any]]) -> None:
    """``behavior_validate_hook``: the datatype filter, enforced for the UI and for direct REST calls alike."""
    dev = engine.devices.get(key)
    p = dev.by_name.get(point) if dev is not None else None
    if p is None:
        raise KeyError(f"device {key!r} has no point {point!r}")
    kinds = behavior_kinds(p.datatype)
    if kinds == ():
        raise ValueError(f"{key}/{point}: behaviors cannot be edited on {p.datatype} points "
                         "(only numeric and bit / bool points take a behavior)")
    if spec is not None and kinds is not None and spec.get("type") not in kinds:
        raise ValueError(f"{key}/{point}: behavior {spec.get('type')!r} is not allowed on {p.datatype} points "
                         f"(allowed: {', '.join(kinds)})")


async def behavior_apply(engine: Engine, key: Any, point: str, spec: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """``behavior_apply_hook``: write the behavior into the in-memory config and reload (the file is written only
    by File > Save). On a template device the edit becomes a point override on that device (``points: [{name,
    behavior}]``, as the replay attach does); the template itself is never touched. Removing a behavior the
    template gives stores ``behavior: {type: none}``."""
    idx = next((i for i, d in enumerate(engine.config.devices) if d.name == key), None)
    if idx is None:
        raise KeyError(f"device {key!r} not found")
    data = engine.config.model_dump(mode="json", exclude_unset=True, exclude_none=True)
    dev = data["devices"][idx]
    own = dev.setdefault("points", [])
    pt = next((q for q in own if q.get("name") == point), None)
    override = bool(dev.get("template")) and (pt is None or not pt.get("table"))
    if pt is None:
        pt = {"name": point}
        own.append(pt)
    if spec is not None:
        pt["behavior"] = spec
    else:
        pt.pop("behavior", None)
        if override:
            merged = {q.name: q for q in tpl.expand_device(DeviceConfig.model_validate(dev))}
            if merged[point].behavior and merged[point].behavior.get("type") not in ("none", "static"):
                pt["behavior"] = {"type": "none"}  # the template's behavior stays off on this device
            elif list(pt) == ["name"]:
                own.remove(pt)
    if not own:
        dev.pop("points")
    cfg = SimConfig.model_validate(data)
    await engine.reload(cfg)
    what = (spec or {}).get("type", "none")
    engine.log_event("config", f"device {key}: point {point} behavior set to {what}"
                     + (" (template override)" if override else ""))
    return {"device": key, "point": point, "override": override}


def behavior_targets(engine: Engine, key: Any) -> List[Any]:
    """``behavior_targets_hook`` (sme-sim-common#20): every point of the device with the behavior types it takes.
    Numeric points take any type (plain name), bit / bool points only the bit behaviors; string / enum /
    sunspec_sf points are listed as not editable, so ``PUT .../behavior`` answers 409 with the reason (points the
    device does not have stay 404)."""
    dev = engine.devices.get(key)
    if dev is None:
        raise KeyError(f"device {key!r} not found")  # common answers 404 (sme-sim-common#45)
    out: List[Any] = []
    for name, p in dev.by_name.items():
        kinds = behavior_kinds(p.datatype)
        if kinds is None:
            out.append(name)
        elif kinds:
            out.append({"point": name, "behavior_kinds": list(kinds)})
        else:
            out.append({"point": name, "editable": False,
                        "reason": f"{key}/{name}: behaviors cannot be edited on {p.datatype} points "
                                  "(only numeric and bit / bool points take a behavior)"})
    return out


def create_app(engine: Engine, config_path: Optional[str | Path] = None) -> FastAPI:
    # Located config errors (issue #19): the generic part and the PUT /api/config answer (errors + error_details)
    # come from sme-sim-common (#23); CONFIG_ERRORS adds the Modbus locator, protocol hints and one-pass checks.
    return make_base_app(engine, config_path=config_path, static_dir=STATIC, title="SME ModbusSim",
                         version=__version__, config_model=SimConfig, device_model=DeviceConfig,
                         xlsx=xlsx.SCHEMA, templates=tpl.registry, duplicate_hook=duplicate_unit,
                         import_hooks={".csv": csvtable.csv_import_hook},
                         behavior_validate_hook=behavior_validate, behavior_apply_hook=behavior_apply,
                         behavior_targets_hook=behavior_targets, config_errors=CONFIG_ERRORS,
                         product_routers=[modbus_router(engine, config_path)])
