"""Tests for thread-poll-tally plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import thread_poll_tally as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-thread-poll-tally"
    assert manifest["slug"] == "thread-poll-tally"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_poll_messages_and_latest_vote_wins() -> None:
    text = (
        "Poll: Pick release day\n"
        "A) Tuesday\n"
        "B) Wednesday\n"
        "C) Thursday\n"
        "Alice: A > B > C\n"
        "Bob: +1 B, C\n"
        "Alice: vote C > B\n"
    )
    parsed = mod.parse_poll_messages(text)
    assert parsed["question"] == "Pick release day"
    assert parsed["options"] == ["A", "B", "C"]
    assert parsed["ballot_count"] == 2
    alice = next(b for b in parsed["ballots"] if b["voter"] == "Alice")
    assert alice["ranking"] == ["C", "B"]


def test_tally_plurality_and_approval() -> None:
    opts = ["A", "B", "C"]
    ballots = [
        {"voter": "u1", "ranking": ["A", "B"]},
        {"voter": "u2", "ranking": ["A", "B"]},
        {"voter": "u3", "ranking": ["C", "B"]},
        {"voter": "u4", "ranking": ["B", "C"]},
    ]
    pl = mod.tally_plurality_approval(opts, ballots, mode="plurality")
    assert pl["winner"] == "A"
    assert pl["margin"] == 1

    ap = mod.tally_plurality_approval(opts, ballots, mode="approval")
    assert ap["winner"] == "B"
    assert ap["scores"]["B"] == 4


def test_tally_borda_count() -> None:
    opts = ["A", "B", "C"]
    ballots = [
        {"voter": "u1", "ranking": ["A", "B", "C"]},
        {"voter": "u2", "ranking": ["B", "C", "A"]},
        {"voter": "u3", "ranking": ["B", "A", "C"]},
    ]
    res = mod.tally_borda_count(opts, ballots)
    assert res["winner"] == "B"
    assert res["scores"] == {"B": 5, "A": 3, "C": 1}


def test_tally_instant_runoff_elimination_round() -> None:
    opts = ["A", "B", "C"]
    ballots = [
        {"voter": "u1", "ranking": ["A", "B", "C"]},
        {"voter": "u2", "ranking": ["A", "B", "C"]},
        {"voter": "u3", "ranking": ["C", "B", "A"]},
        {"voter": "u4", "ranking": ["C", "B", "A"]},
        {"voter": "u5", "ranking": ["B", "C", "A"]},
    ]
    res = mod.tally_instant_runoff(opts, ballots)
    assert res["winner"] == "C"
    assert res["is_tie"] is False
    assert len(res["rounds"]) == 2
    assert res["rounds"][0]["eliminated"] == ["B"]


def test_tie_detection_plurality_and_irv() -> None:
    opts = ["X", "Y"]
    ballots = [
        {"voter": "u1", "ranking": ["X"]},
        {"voter": "u2", "ranking": ["Y"]},
    ]
    assert mod.tally_plurality_approval(opts, ballots)["is_tie"] is True
    assert mod.tally_instant_runoff(opts, ballots)["is_tie"] is True


def test_compare_voting_methods_markdown_and_json() -> None:
    opts = ["A", "B", "C"]
    ballots = [
        {"voter": "u1", "ranking": ["A", "B"]},
        {"voter": "u2", "ranking": ["A", "B"]},
        {"voter": "u3", "ranking": ["A", "C"]},
    ]
    comp = mod.compare_voting_methods(opts, ballots, fmt="markdown", title="Team Vote")
    assert comp["consensus_winner"] == "A"
    assert comp["unanimous"] is True
    assert "# Team Vote" in comp["rendered"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("tally_plurality_approval", {"options": ["A"], "ballots": []})["ok"] is False
    assert mod.handle_tool("tally_plurality_approval", {"options": ["A", "B"], "ballots": [{"voter": "u", "ranking": ["Z"]}]})["ok"] is False
    assert mod.handle_tool("tally_plurality_approval", {"options": ["A", "B"], "ballots": [{"voter": "u", "ranking": ["A"]}], "mode": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "tally_borda_count",
        "--args", json.dumps({"options": ["A", "B"], "ballots": [{"voter": "u1", "ranking": ["B", "A"]}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["winner"] == "B"
