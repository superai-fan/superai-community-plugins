"""Tests for pixel-game-forge plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pixel_game_forge as mod  # noqa: E402


def test_sprite_horizontal_symmetry_and_determinism() -> None:
    a = mod.generate_sprite(size=8, seed=123, symmetry="horizontal", palette="cyber")
    b = mod.generate_sprite(size=8, seed=123, symmetry="horizontal", palette="cyber")
    assert a["ascii"] == b["ascii"]
    for row in a["matrix"]:
        assert row == list(reversed(row))
    assert 'shape-rendering="crispEdges"' in a["svg"]
    assert a["filled_pixels"] > 0


def test_sprite_quad_symmetry_and_no_outline() -> None:
    s = mod.generate_sprite(size=10, seed=9, symmetry="quad", outline=False)
    mat = s["matrix"]
    assert mat == list(reversed(mat))
    for row in mat:
        assert row == list(reversed(row))
        assert 4 not in row


def test_tilemap_modes_and_svg() -> None:
    for mode in ("dungeon", "island", "maze"):
        res = mod.generate_tilemap(width=11, height=9, mode=mode, seed=5)
        assert len(res["grid"]) == 9
        assert len(res["grid"][0]) == 11
        assert "<svg" in res["svg"]
        assert "*" in res["ascii"]


def test_game_loop_spec_builder() -> None:
    res = mod.handle_tool(
        "build_game_loop_spec",
        {"title": "Star Hop", "genre": "platformer", "fps": 60, "resolution": [320, 180]},
    )
    assert res["ok"] is True
    spec = res["result"]
    assert spec["fixed_timestep_ms"] == 16.667
    assert "jump" in spec["input_actions"]
    assert spec["resolution"] == {"width": 320, "height": 180}


def test_validation_errors() -> None:
    assert mod.handle_tool("generate_sprite", {"size": 2})["ok"] is False
    assert mod.handle_tool("generate_sprite", {"palette": "unknown"})["ok"] is False
    assert mod.handle_tool("generate_tilemap", {"mode": "lava"})["ok"] is False
    assert mod.handle_tool("build_game_loop_spec", {"fps": 5})["ok"] is False
    assert mod.handle_tool("bad_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == "superai-pixel-game-forge"
    assert len(listing["tools"]) == 3

    assert mod.main(["--tool", "generate_sprite", "--args", '{"size":6,"seed":3}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["size"] == 6


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-pixel-game-forge"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
