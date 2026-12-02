"""Issue #48: an explicit ``--templates-dir`` that is not a directory warns on stderr (non-fatal)."""
from pathlib import Path

import pytest

from sme_modbus_sim import templates as tplmod
from sme_modbus_sim.__main__ import main

DEMO = Path(__file__).resolve().parents[1] / "configs" / "demo-site.yaml"


@pytest.fixture(autouse=True)
def _no_env_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(tplmod.ENV_TEMPLATES_DIR, str(tmp_path / "default-missing"))
    yield
    tplmod.load_user_templates(tmp_path / "default-missing")  # leave no user templates behind


def _bad_config(tmp_path: Path) -> Path:
    p = tmp_path / "bad.yaml"
    p.write_text("devices: [{name: d, unit_id: 1, template: no-such-template}]\n", encoding="utf-8")
    return p


def _cases(tmp_path: Path):
    bad = str(_bad_config(tmp_path))
    return [(["templates"], 0), (["validate", str(DEMO)], 0), (["run", "-c", bad], 2)]


@pytest.mark.parametrize("kind", ["missing", "file"])
def test_explicit_templates_dir_not_a_directory_warns(tmp_path, capsys, kind):
    target = tmp_path / "nonexist"
    if kind == "file":
        target.write_text("", encoding="utf-8")
    for argv, code in _cases(tmp_path):
        assert main(argv) == code  # baseline exit code
        assert "warning" not in capsys.readouterr().err
        assert main(argv + ["--templates-dir", str(target)]) == code  # exit code unchanged
        err = capsys.readouterr().err
        assert "warning" in err and str(target) in err, argv


def test_existing_templates_dir_does_not_warn(tmp_path, capsys):
    (tmp_path / "tpl").mkdir()
    assert main(["templates", "--templates-dir", str(tmp_path / "tpl")]) == 0
    assert "warning" not in capsys.readouterr().err
