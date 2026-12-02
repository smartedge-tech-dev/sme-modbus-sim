"""Config validation fixes of issue #45: initial values out of range, one-pass name / unit_id checks on devices
that fail validation, listener clash locations, error order and wording."""

from __future__ import annotations

import pytest

from sme_modbus_sim.__main__ import main
from sme_modbus_sim.config import PointConfig, value_problem
from sme_modbus_sim.config_errors import ConfigError, hints, load_file_checked

RANGE = """\
devices:
  - name: a
    unit_id: 1
    points:
      - {name: p, table: holding, address: 0, datatype: uint16, value: 70000}
      - {name: q, table: holding, address: 1, value: 50, max: 10}
"""

DUPLICATE = """\
devices:
  - name: a
    unit_id: 1
    points:
      - {name: p, table: holding, address: 0}
  - name: a
    unit_id: 1
    points:
      - name: p
        table: holding
        address: 0
        datatype: bogus
"""

LISTENERS = """\
listeners:
  - id: t1
    type: tcp
    port: 5020
  - id: t2
    type: tcp
    port: 5020
devices:
  - name: a
    unit_id: 300
"""


def _errors(tmp_path, text):
    p = tmp_path / "c.yaml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        load_file_checked(p)
    return ei.value.errors


def test_initial_value_out_of_range_is_an_error(tmp_path):
    errs = _errors(tmp_path, RANGE)
    assert [e.line for e in errs] == [5, 6]
    assert "does not fit uint16" in errs[0].message and "70000" in errs[0].message
    assert "above max 10" in errs[1].message


@pytest.mark.parametrize("kw, bad", [
    ({"datatype": "int16", "value": -40000}, True),
    ({"datatype": "int16", "value": -32768}, False),
    ({"datatype": "uint16", "value": 6553.5, "scale": 0.1}, False),
    ({"datatype": "uint16", "value": 6553.6, "scale": 0.1}, True),
    ({"datatype": "uint16", "value": 10, "offset": 20}, True),
    ({"datatype": "uint16", "value": 5, "min": 10}, True),
    ({"datatype": "float32", "value": 1e39}, True),
    ({"datatype": "float32", "value": 1e30}, False),
    ({"datatype": "uint16", "value": "70000"}, True),
    ({"datatype": "enum", "value": "run", "labels": {1: "run"}}, False),
    ({"datatype": "uint16", "value": None}, False),
])
def test_value_problem(kw, bad):
    base = {"name": "p", "table": "holding", "address": 0, "scale": 1.0, "offset": 0.0, "min": None,
            "max": None, "labels": None, "scale_ref": None}
    p = PointConfig.model_construct(**{**base, **kw})
    assert (value_problem(p) is not None) == bad


def test_one_pass_checks_names_and_unit_id_of_invalid_devices(tmp_path):
    errs = _errors(tmp_path, DUPLICATE)
    assert len(errs) == 3
    text = "\n".join(e.text() for e in errs)
    assert [e.line for e in errs] == [6, 6, 12]
    assert errs[2].path.endswith(".datatype")
    assert "duplicate device name: ['a']" in text
    assert "unit_id 1 used by both 'a' and 'a'" in text


def test_listener_clash_is_located_and_errors_are_in_line_order(tmp_path):
    errs = _errors(tmp_path, LISTENERS)
    clash = next(e for e in errs if "host:port" in e.message)
    assert clash.message.startswith("listener 't2' and 't1' share the same host:port")
    assert clash.line == 5
    lines = [e.line for e in errs]
    assert lines == sorted(lines)


def test_unknown_template_message_and_hint(tmp_path):
    errs = _errors(tmp_path, "devices:\n  - name: zz\n    unit_id: 1\n    template: nope\n")
    (e,) = errs
    assert e.path == "devices[zz]" and e.message.startswith("unknown template 'nope'")
    assert "need --templates-dir" not in e.hint
    assert "$SME_MODBUS_SIM_TEMPLATES" in hints({}, (), "unknown template 'x'")


def test_run_and_validate_print_the_same_first_line(tmp_path, capsys):
    p = tmp_path / "c.yaml"
    p.write_text(RANGE, encoding="utf-8")
    assert main(["validate", str(p)]) == 2
    first_validate = capsys.readouterr().err.splitlines()[0]
    assert main(["-c", str(p)]) == 2
    first_run = capsys.readouterr().err.splitlines()[0]
    assert first_validate == first_run == f"{p}: invalid, 2 error(s)"
