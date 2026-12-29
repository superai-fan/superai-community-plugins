"""Tests for si-prefix-physics plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import si_prefix_physics as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-si-prefix-physics"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_unit_and_check_dimensions() -> None:
    p = mod.parse_unit("kg*m/s^2")
    assert p["dimensions"] == {"M": 1, "L": 1, "T": -2}
    assert mod.check_dimensions("kg*m/s^2", "N")["equivalent"] is True
    assert mod.check_dimensions("W*s", "J")["equivalent"] is True
    assert mod.check_dimensions("m/s", "N")["equivalent"] is False


def test_convert_quantity_energy_and_data_rate() -> None:
    kwh = mod.convert_quantity(1.0, "kW*h", "MJ")
    assert abs(kwh["value"] - 3.6) < 1e-6

    rate = mod.convert_quantity(1.0, "GiB/s", "MB/s")
    assert abs(rate["value"] - 1073.741824) < 1e-4


def test_convert_prefix_si_and_iec() -> None:
    res = mod.convert_prefix(1.0, "Gi", "G")
    assert abs(res["value"] - 1.073741824) < 1e-6


def test_propagate_uncertainty_ops() -> None:
    add = mod.propagate_uncertainty("add", 10.0, 0.3, 20.0, 0.4)
    assert add["value"] == 30.0
    assert add["uncertainty_rss"] == 0.5
    assert add["uncertainty_linear_max"] == 0.7

    pw = mod.propagate_uncertainty("power", 3.0, 0.1, exponent=2)
    assert pw["value"] == 9.0
    assert abs(pw["uncertainty_rss"] - 0.6) < 1e-6


def test_convert_quantity_pressure_and_bits() -> None:
    press = mod.convert_quantity(1.0, "bar", "kPa")
    assert abs(press["value"] - 100.0) < 1e-6
    bits = mod.convert_quantity(1.0, "KiB", "bit")
    assert abs(bits["value"] - 8192.0) < 1e-6


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("convert_quantity", {"value": 1, "from_unit": "m", "to_unit": "s"})["ok"] is False
    assert mod.handle_tool("parse_unit", {"unit": "fooBar"})["ok"] is False
    assert mod.handle_tool("propagate_uncertainty", {"operation": "divide", "a": 1, "ua": 0.1, "b": 0, "ub": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("check_dimensions", {"left": "N*m", "right": "J"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_dimensions"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"value": 2, "from_unit": "kN", "to_unit": "N"})
    assert mod.main(["--tool", "convert_quantity", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["value"] == 2000.0
