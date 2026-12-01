"""Traffic trace: request data range and point decoding ("hits") of trace events (issue #23)."""

import asyncio
import struct
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient

from sme_modbus_sim.config import SimConfig, load_file
from sme_modbus_sim.engine import TRACE_HITS_MAX, TRACE_PUSH_MAX, Engine
from sme_modbus_sim.protocol import datatypes as dt
from sme_modbus_sim.protocol.pdu import handle_pdu, parse_request
from sme_modbus_sim.protocol.server import make_trace_event

DEMO = Path(__file__).resolve().parent.parent / "configs" / "demo-site.yaml"

POINTS = [
    {"name": "p_ac", "table": "holding", "address": 10, "datatype": "float32", "value": 25.0, "units": "kW"},
    {"name": "w", "table": "holding", "address": 20, "datatype": "int16", "scale_ref": "w_sf", "value": 12.3},
    {"name": "w_sf", "table": "holding", "address": 21, "datatype": "sunspec_sf", "value": -1},
    {"name": "alarm", "table": "holding", "address": 30, "datatype": "bit", "bit": 0, "value": 1},
    {"name": "trip", "table": "holding", "address": 30, "datatype": "bit", "bit": 3, "value": 0},
    {"name": "mode", "table": "holding", "address": 40, "datatype": "enum", "labels": {0: "off", 2: "auto"},
     "value": "auto"},
    {"name": "run", "table": "coil", "address": 0, "value": True},
]


def _engine(points=POINTS, **dev) -> Engine:
    d = {"name": "D", "unit_id": 1, "points": points, "undefined_address": "zero", **dev}
    return Engine(SimConfig.model_validate({"devices": [d]}))


def _exchange(eng: Engine, req: bytes, unit: int = 1):
    """Feed an rx/tx pair for ``req`` (answered by the device's own store) into the trace; return both records."""
    lid = eng.config.listeners[0].id
    eng._on_trace(make_trace_event(lid, "p", "rx", b"", unit, req[0], "", req=req))
    store = next((d.store for d in eng.devices.values() if d.cfg.unit_id == unit), None)
    if store is None:
        return eng.trace_buf[-1], None
    resp = handle_pdu(store, req)
    exc = resp[1] if resp[0] & 0x80 else None
    eng._on_trace(make_trace_event(lid, "p", "tx", b"", unit, resp[0] & 0x7F, "", exc, req=req, resp=resp))
    return eng.trace_buf[-2], eng.trace_buf[-1]


def _read(addr, qty, fc=3):
    return struct.pack(">BHH", fc, addr, qty)


def _hits(rec):
    return {h["point"]: h for h in rec["hits"]}


def test_parse_request_ranges():
    assert parse_request(_read(5, 2, 4))[0][:3] == ("input", 5, 2)
    assert parse_request(b"\x05\x00\x03\xff\x00")[1] == ("coil", 3, 1, [1])
    assert parse_request(b"\x10\x00\x0a\x00\x02\x04\x41\xc8\x00\x00")[1] == ("holding", 10, 2, [0x41C8, 0])
    assert parse_request(b"\x0f\x00\x00\x00\x03\x01\x05")[1] == ("coil", 0, 3, [1, 0, 1])
    rd, wr = parse_request(b"\x17\x00\x01\x00\x02\x00\x0a\x00\x01\x02\x00\x07")
    assert rd[:3] == ("holding", 1, 2) and wr == ("holding", 10, 1, [7])
    assert parse_request(b"\x16\x00\x1e\xff\xf0\x00\x01")[1][:3] == ("holding", 30, 1)
    for junk in (None, b"", b"\x03\x00", b"\x10\x00\x00\x00\x05\x02\x00", b"\x2b\x0e\x01\x00", b"\x99" * 9):
        rd, wr = parse_request(junk)
        assert (rd is None or rd.values is None) and (wr is None or wr.values is None)


def test_full_float32_read_decodes_like_state():
    eng = _engine()
    rx, tx = _exchange(eng, _read(10, 2))
    assert (rx["table"], rx["address"], rx["count"]) == ("holding", 10, 2)
    assert (tx["table"], tx["address"], tx["count"]) == ("holding", 10, 2)
    assert "request_pdu" not in tx and "response_pdu" not in tx
    # rx of a read only names the points; the value comes with the response
    assert rx["hits"] == [{"point": "p_ac", "device": "D", "table": "holding", "address": 10, "registers": 2,
                           "coverage": "full", "units": "kW"}]
    h = tx["hits"][0]
    assert h["value"] == 25.0 == eng.devices["D"].by_name["p_ac"].json_value()
    assert h["words"] == dt.encode(25.0, "float32") and h["coverage"] == "full"


def test_sunspec_scale_ref_bits_enum_and_coil():
    eng = _engine()
    _rx, tx = _exchange(eng, _read(20, 2))
    hits = _hits(tx)
    assert hits["w"]["value"] == pytest.approx(12.3) == eng.devices["D"].by_name["w"].json_value()
    assert hits["w_sf"]["value"] == -1
    _rx, tx = _exchange(eng, _read(30, 1))
    assert [(h["point"], h["bit"], h["value"]) for h in tx["hits"]] == [("alarm", 0, 1), ("trip", 3, 0)]
    _rx, tx = _exchange(eng, _read(40, 1))
    assert tx["hits"][0]["value"] == 2 and tx["hits"][0]["label"] == "auto"
    _rx, tx = _exchange(eng, _read(0, 1, fc=1))
    assert tx["hits"][0]["point"] == "run" and tx["hits"][0]["value"]


def test_partial_read_is_marked_and_not_decoded():
    eng = _engine()
    _rx, tx = _exchange(eng, _read(11, 1))
    h = tx["hits"][0]
    assert h["point"] == "p_ac" and h["coverage"] == "partial" and h["first_word_index"] == 1
    assert "value" not in h and h["words"] == [dt.encode(25.0, "float32")[1]]


def test_writes_decode_request_values_and_rejected_partial_write():
    eng = _engine()
    words = dt.encode(30.0, "float32")
    rx, tx = _exchange(eng, struct.pack(">BHHB2H", 0x10, 10, 2, 4, *words))
    assert rx["hits"][0]["value"] == 30.0 and tx["hits"] is None  # write response carries no data
    rx, tx = _exchange(eng, struct.pack(">BHH", 6, 10, 0x4100))  # half of the float32: rejected with 02
    assert rx["hits"][0]["coverage"] == "partial" and "value" not in rx["hits"][0]
    assert tx["exception_code"] == 2 and tx["hits"] is None


def test_no_point_unknown_unit_and_non_data_events():
    eng = _engine()
    _rx, tx = _exchange(eng, _read(100, 1))  # undefined_address: zero -> reads 0, no point there
    assert tx["exception_code"] is None and tx["hits"] == []
    rx, _ = _exchange(eng, _read(10, 2), unit=9)
    assert rx["hits"] is None
    lid = eng.config.listeners[0].id
    eng._on_trace(make_trace_event(lid, "p", "rx", b"\x01", None, None, "dropped", error="crc"))
    eng._on_trace(make_trace_event(lid, "p", "rx", b"", 1, 0x2B, "", req=b"\x2b\x0e\x01\x00"))
    assert [e["hits"] for e in list(eng.trace_buf)[-2:]] == [None, None]
    assert all(e["table"] is None for e in list(eng.trace_buf)[-2:])


def test_hits_are_capped_and_point_filter():
    pts = [{"name": f"r{i}", "table": "input", "address": i} for i in range(TRACE_HITS_MAX + 8)]
    eng = _engine(pts)
    _rx, tx = _exchange(eng, _read(0, TRACE_HITS_MAX + 8, fc=4))
    assert len(tx["hits"]) == TRACE_HITS_MAX and tx["hits_more"] == 8
    assert len(eng.trace(point="R3")) == 2  # r3 / r30..r31 hit in the rx and the tx record
    assert eng.trace(point="nope") == []


def test_trace_push_is_bounded():
    eng = _engine()
    for _ in range(TRACE_PUSH_MAX + 30):
        _exchange(eng, _read(10, 2))
    assert len(eng._trace_pending) == TRACE_PUSH_MAX and eng._trace_dropped == TRACE_PUSH_MAX + 60
    assert len(eng.trace_buf) == 2 * (TRACE_PUSH_MAX + 30)  # /api/trace keeps everything


def test_broken_decoder_never_breaks_requests():
    async def main():
        cfg = load_file(DEMO)
        local = {"host": "127.0.0.1", "port": 0}
        eng = Engine(cfg, DEMO.parent, listener_overrides={"tcp1": local, "gw1": dict(local)})

        def boom(*_a, **_k):
            raise RuntimeError("decoder bug")

        eng._decode_trace = boom
        await eng.start()
        client = AsyncModbusTcpClient("127.0.0.1", port=eng.servers["tcp1"].bound_port, timeout=2, retries=0)
        try:
            assert await client.connect()
            rr = await client.read_input_registers(0, count=2, device_id=3)
            assert not rr.isError() and len(rr.registers) == 2
            assert not (await client.write_register(0, 200, device_id=1)).isError()
            recs = eng.trace(50, unit=3, fc=4)
            assert recs and all(e["hits"] is None for e in recs)  # events still recorded, just undecoded
        finally:
            client.close()
            await eng.stop()

    asyncio.run(main())


def test_live_tcp_trace_carries_hits():
    async def main():
        cfg = load_file(DEMO)
        local = {"host": "127.0.0.1", "port": 0}
        eng = Engine(cfg, DEMO.parent, listener_overrides={"tcp1": local, "gw1": dict(local)})
        await eng.start()
        client = AsyncModbusTcpClient("127.0.0.1", port=eng.servers["tcp1"].bound_port, timeout=2, retries=0)
        try:
            assert await client.connect()
            rr = await client.read_input_registers(0, count=2, device_id=3)
            assert not rr.isError()
            tx = [e for e in eng.trace(50, unit=3, fc=4) if e["direction"] == "tx"][-1]
            assert tx["hits"] and tx["hits"][0]["coverage"] == "full" and "value" in tx["hits"][0]
        finally:
            client.close()
            await eng.stop()

    asyncio.run(main())
