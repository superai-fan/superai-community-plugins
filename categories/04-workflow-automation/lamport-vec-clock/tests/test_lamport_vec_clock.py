"""Tests for superai-lamport-vec-clock."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import lamport_vec_clock as mod  # noqa: E402


def _events() -> list[dict]:
    return [
        {"id": "e1", "node": "n1", "type": "send", "key": "doc"},
        {"id": "e2", "node": "n2", "type": "local", "key": "doc"},
        {"id": "e3", "node": "n2", "type": "recv", "from_event": "e1", "key": "doc"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-lamport-vec-clock"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_assign_lamport_clocks() -> None:
    res = mod.handle_tool("assign_lamport_clocks", {"events": _events()})
    assert res["ok"] is True
    ts_map = {e["id"]: e["lamport_ts"] for e in res["result"]["events"]}
    assert ts_map["e3"] > ts_map["e1"]
    assert ts_map["e3"] > ts_map["e2"]


def test_assign_vector_clocks() -> None:
    res = mod.handle_tool("assign_vector_clocks", {"events": _events()})
    assert res["ok"] is True
    vc_map = {e["id"]: e["vector_clock"] for e in res["result"]["events"]}
    assert vc_map["e1"] == {"n1": 1, "n2": 0}
    assert vc_map["e2"] == {"n1": 0, "n2": 1}
    assert vc_map["e3"] == {"n1": 1, "n2": 2}


def test_compare_vector_clocks() -> None:
    assert mod.handle_tool("compare_vector_clocks", {"left": {"a": 1, "b": 0}, "right": {"a": 0, "b": 1}})["result"]["relation"] == "concurrent"
    assert mod.handle_tool("compare_vector_clocks", {"left": {"a": 1, "b": 1}, "right": {"a": 2, "b": 1}})["result"]["relation"] == "before"
    assert mod.handle_tool("compare_vector_clocks", {"left": {"a": 3, "b": 1}, "right": {"a": 2, "b": 1}})["result"]["relation"] == "after"


def test_find_concurrent_pairs_detects_conflict() -> None:
    res = mod.handle_tool("find_concurrent_pairs", {"events": _events()})
    assert res["ok"] is True
    assert res["result"]["concurrent_count"] == 1
    assert res["result"]["conflict_count"] == 1
    assert res["result"]["conflicts"][0]["shared_key"] == "doc"


def test_check_causal_gaps() -> None:
    bad = [
        {"id": "r1", "node": "n2", "type": "recv", "from_event": "s1"},
        {"id": "s1", "node": "n1", "type": "send"},
        {"id": "r2", "node": "n2", "type": "recv", "from_event": "missing"},
    ]
    res = mod.handle_tool("check_causal_gaps", {"events": bad})
    assert res["ok"] is True
    assert res["result"]["causal_ok"] is False
    assert res["result"]["out_of_order_count"] == 1
    assert res["result"]["dangling_count"] == 1


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("assign_lamport_clocks", {"events": []})["ok"] is False
    assert mod.handle_tool("assign_vector_clocks", {"events": [{"id": "r", "node": "n1", "type": "recv", "from_event": "gone"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-lamport-vec-clock"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"left": {"n1": 2, "n2": 0}, "right": {"n1": 0, "n2": 2}})
    assert mod.main(["--tool", "compare_vector_clocks", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "compare_vector_clocks", "--args", "{bad"]) == 2
