import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_ENTRIES = {
    "mem/core/auth": "auth_policy",
    "mem/core/billing": "billing_policy",
    "mem/user/alice/notes": "alice_notes",
    "mem/user/bob/notes": "bob_notes",
    "mem/": "root_mem",
}


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-radix-trie-mem"
    assert data["slug"] == "radix-trie-mem"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_trie_ops_insert_delete_merge():
    resp = handle_tool(
        "trie_ops",
        {
            "entries": SAMPLE_ENTRIES,
            "deletes": ["mem/core/auth", "missing/key"],
            "lookups": ["mem/core/auth", "mem/core/billing", "mem/user/alice/notes"],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["delete_results"] == {"mem/core/auth": True, "missing/key": False}
    assert res["lookup_results"]["mem/core/auth"]["found"] is False
    assert res["lookup_results"]["mem/core/billing"]["value"] == "billing_policy"
    assert res["stats"]["key_count"] == 4


def test_prefix_scan_exact_and_partial_edge():
    r1 = handle_tool("prefix_scan", {"entries": SAMPLE_ENTRIES, "prefix": "mem/user/"})
    assert r1["ok"] is True
    assert [m["key"] for m in r1["result"]["matches"]] == ["mem/user/alice/notes", "mem/user/bob/notes"]

    r2 = handle_tool("prefix_scan", {"entries": SAMPLE_ENTRIES, "prefix": "mem/co"})
    assert r2["ok"] is True
    assert r2["result"]["total_matches"] == 2


def test_longest_prefix_match_and_boundary():
    resp = handle_tool(
        "longest_prefix_match",
        {"entries": SAMPLE_ENTRIES, "queries": ["mem/core/auth/v2", "mem/other", "xyz"]},
    )
    assert resp["ok"] is True
    rows = resp["result"]["results"]
    assert rows[0]["matched_key"] == "mem/core/auth"
    assert rows[1]["matched_key"] == "mem/"
    assert rows[2]["matched"] is False

    rb = handle_tool(
        "longest_prefix_match",
        {"entries": {"mem/core": 1, "mem/": 0}, "queries": ["mem/core2"], "boundary_char": "/"},
    )
    assert rb["result"]["results"][0]["matched_key"] == "mem/"


def test_wildcard_match_single_and_multi():
    r_single = handle_tool("wildcard_match", {"entries": SAMPLE_ENTRIES, "pattern": "mem/user/*/notes"})
    assert r_single["ok"] is True
    assert [m["key"] for m in r_single["result"]["matches"]] == ["mem/user/alice/notes", "mem/user/bob/notes"]

    r_multi = handle_tool("wildcard_match", {"entries": SAMPLE_ENTRIES, "pattern": "mem/**/notes"})
    assert r_multi["ok"] is True
    assert r_multi["result"]["match_count"] == 2


def test_compression_stats_beats_uncompressed():
    entries = {
        "namespace/alpha/subpath/item1": 1,
        "namespace/alpha/subpath/item2": 2,
        "namespace/beta/subpath/item3": 3,
    }
    resp = handle_tool("compression_stats", {"entries": entries})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["node_count"] < res["uncompressed_trie_nodes"]
    assert res["node_reduction_ratio"] > 0.7


def test_overwrite_and_empty_key():
    entries = {"": "empty", "a": 1, "ab": 2}
    resp = handle_tool("trie_ops", {"entries": entries, "lookups": ["", "a", "ab"]})
    assert resp["ok"] is True
    assert resp["result"]["stats"]["key_count"] == 3
    assert resp["result"]["lookup_results"][""]["value"] == "empty"


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("prefix_scan", {"entries": "nope"})["ok"] is False
    assert handle_tool("longest_prefix_match", {"entries": SAMPLE_ENTRIES, "queries": []})["ok"] is False
    assert handle_tool("wildcard_match", {"entries": SAMPLE_ENTRIES, "pattern": ""})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "prefix_scan", "--args", json.dumps({"entries": SAMPLE_ENTRIES, "prefix": "mem/core/"})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["total_matches"] == 2

    rc_bad = main(["--tool", "prefix_scan", "--args", "{bad"])
    assert rc_bad == 2
