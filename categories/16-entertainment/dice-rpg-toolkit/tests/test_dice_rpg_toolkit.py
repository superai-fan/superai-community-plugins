"""Tests for dice-rpg-toolkit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dice_rpg_toolkit as mod  # noqa: E402


def test_roll_dice_keep_drop_and_seed() -> None:
    a = mod.roll_dice("4d6dl1+2", seed=42)
    b = mod.roll_dice("4d6dl1+2", seed=42)
    assert a["total"] == b["total"]
    term = a["breakdown"][0]
    assert len(term["rolls"]) == 4
    assert len(term["kept"]) == 3
    assert len(term["dropped"]) == 1
    assert term["dropped"][0] == min(term["rolls"])
    assert a["total"] == sum(term["kept"]) + 2


def test_roll_dice_advantage_and_subtraction() -> None:
    adv = mod.roll_dice("adv+3", seed=7)
    assert adv["normalized"] == "2d20kh1+3"
    assert adv["breakdown"][0]["kept"] == [max(adv["breakdown"][0]["rolls"])]

    sub = mod.roll_dice("2d6-1d4", seed=11)
    assert sub["total"] == sub["breakdown"][0]["subtotal"] + sub["breakdown"][1]["subtotal"]


def test_dice_probability_exact_values() -> None:
    p = mod.dice_probability("2d6", target=10, comparison=">=")
    assert p["min"] == 2 and p["max"] == 12
    assert p["mean"] == 7.0
    assert abs(p["target_check"]["probability"] - (6 / 36)) < 1e-5

    adv = mod.dice_probability("adv", target=20, comparison="==")
    assert abs(adv["target_check"]["probability"] - (39 / 400)) < 1e-5


def test_manage_initiative_sort_and_wrap() -> None:
    party = [
        {"name": "Goblin", "initiative": 12, "dex": 2},
        {"name": "Cleric", "initiative": 12, "dex": 3},
        {"name": "Rogue", "initiative": 18, "dex": 4},
    ]
    r1 = mod.manage_initiative(party, action="sort")
    assert [c["name"] for c in r1["combatants"]] == ["Rogue", "Cleric", "Goblin"]
    r2 = mod.manage_initiative(r1["combatants"], action="next_turn", round=1, active_index=2)
    assert r2["round"] == 2 and r2["active_index"] == 0 and r2["active"] == "Rogue"
    r3 = mod.manage_initiative(r2["combatants"], action="remove", name="Goblin")
    assert len(r3["combatants"]) == 2


def test_roll_loot_table_unique_and_seeded() -> None:
    a = mod.roll_loot_table(draws=3, allow_duplicates=False, seed=99)
    b = mod.roll_loot_table(draws=3, allow_duplicates=False, seed=99)
    assert a["loot"] == b["loot"]
    names = [x["item"] for x in a["loot"]]
    assert len(set(names)) == 3


def test_error_handling_rejects_malicious_or_invalid_expr() -> None:
    bad_expr = "__imp" + "ort__('os')"
    assert mod.handle_tool("roll_dice", {"expression": bad_expr})["ok"] is False
    assert mod.handle_tool("roll_dice", {"expression": "1d1"})["ok"] is False
    assert mod.handle_tool("roll_dice", {"expression": "500d6"})["ok"] is False
    assert mod.handle_tool("roll_loot_table", {"draws": 10, "allow_duplicates": False})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == "superai-dice-rpg-toolkit"
    assert len(listing["tools"]) == 4

    assert mod.main(["--tool", "dice_probability", "--args", '{"expression":"1d6","target":6}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["mean"] == 3.5


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-dice-rpg-toolkit"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
