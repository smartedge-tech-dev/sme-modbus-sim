"""One-pass config errors (issue #19 item 3): checks pydantic only reaches in a later round are reported too."""
from pathlib import Path

import pytest

from sme_modbus_sim.config_errors import ConfigError, load_file_checked, partial_problems


def _lines(tmp_path: Path, body: str) -> list:
    p = tmp_path / "sim.yaml"
    p.write_text(body, encoding="utf-8")
    with pytest.raises(ConfigError) as ei:
        load_file_checked(p)
    return ei.value.text(str(p)).splitlines()  # str() has no file name (sme-sim-common#23)


def test_field_error_and_unknown_template_in_one_pass(tmp_path):
    body = ("listeners:\n  - {id: tcp1, type: tcp, port: 5020}\ndevices:\n"
            "  - name: PCS-1\n    unit_id: 1\n    template: nosuch\n    points:\n"
            "      - {name: p, table: holding, address: 0, datatype: uint16, bogus: 1}\n")
    lines = _lines(tmp_path, body)
    assert len(lines) == 2, lines
    assert ":4: devices[PCS-1]: unknown template 'nosuch'" in lines[0]  # line order, no repeated name (#45)
    assert "hint: 'templates' lists" in lines[0]
    assert ":8: devices[PCS-1].points[p].bogus: Extra inputs are not permitted" in lines[1]


def test_point_error_does_not_hide_cross_device_checks(tmp_path):
    body = ("listeners:\n  - {id: tcp1, type: tcp, port: 5020}\n  - {id: tcp2, type: tcp, port: 5020}\n"
            "devices:\n"
            "  - name: A\n    unit_id: 1\n    points:\n      - {name: p, table: holding, address: 99999}\n"
            "  - name: B\n    unit_id: 2\n    template: nosuch\n"
            "  - name: C\n    unit_id: 3\n    listeners: [tcp1, nope]\n    points:\n"
            "      - {name: x, table: holding, address: 0, datatype: uint32}\n"
            "      - {name: y, table: holding, address: 1}\n")
    lines = _lines(tmp_path, body)
    text = "\n".join(lines)
    assert "devices[A].points[p].address" in text
    assert ":3: listeners[tcp2]: listener 'tcp2' and 'tcp1' share the same host:port 0.0.0.0:5020" in text
    assert "devices[B]: unknown template 'nosuch'" in text
    assert "devices[C]: device 'C': unknown listener 'nope'" in text
    assert "devices[C].points[y]: C/y: holding 1..1 overlaps 'x'" in text
    assert len(lines) == 5 and len(set(lines)) == 5, lines


def test_all_top_level_problems_in_one_pass(tmp_path):
    body = ("listeners:\n  - {id: a, port: 5020}\n  - {id: b, port: 5020}\ndevices:\n"
            "  - {name: D, unit_id: 1}\n  - {name: D, unit_id: 1}\n")
    lines = _lines(tmp_path, body)
    assert len(lines) == 4, lines  # host:port, duplicate name, unit_id clash on a and on b
    assert sum("share the same host:port" in l for l in lines) == 1
    assert sum("duplicate device name" in l for l in lines) == 1
    assert sum("used by both 'D' and 'D'" in l for l in lines) == 2


def test_invalid_device_skips_default_unit_check(tmp_path):
    body = ("listeners:\n  - {id: tcp1, port: 5020, default_unit: 1}\ndevices:\n"
            "  - {name: A, unit_id: 1, bogus: 1}\n")
    (line,) = _lines(tmp_path, body)
    assert "bogus" in line


def test_invalid_device_duplicate_point_names(tmp_path):
    body = ("devices:\n  - name: A\n    unit_id: 1\n    points:\n"
            "      - {name: p, table: holding, address: 0, bogus: 1}\n      - {name: p, table: holding, address: 5}\n")
    lines = _lines(tmp_path, body)
    assert any("duplicate point names ['p']" in l for l in lines), lines


@pytest.mark.parametrize("data", [None, [], "x", {"listeners": 3}, {"devices": [None, 1, {"name": 5, "template": 7}]},
                                  {"listeners": [{"id": None}], "devices": [{"name": "a", "points": "zz"}]},
                                  {"devices": [{"name": "a", "template": "nosuch", "points": [None, {"name": 1}]}]}])
def test_partial_problems_never_crash(data):
    assert isinstance(partial_problems(data), list)
