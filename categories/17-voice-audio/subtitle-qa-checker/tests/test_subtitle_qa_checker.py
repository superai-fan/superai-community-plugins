"""Tests for subtitle-qa-checker plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import subtitle_qa_checker as mod

CLEAN_SRT = """1
00:00:00,000 --> 00:00:03,000
Welcome to the studio.

2
00:00:03,200 --> 00:00:06,200
Let's check your audio quality.
"""

MESSY_SRT = """1
-00:00:01,000 --> 00:00:03,000
Hello  world , wait....
here

2
00:00:02,500 --> 00:00:03,000
This subtitle moves way too fast for anyone to read comfortably!

3
00:00:04,000 --> 00:00:05,500
   
"""


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == "superai-subtitle-qa-checker"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "cloud_mcp"


def test_clean_srt_scores_high() -> None:
    res = mod.handle_tool("audit_subtitles", {"source": CLEAN_SRT})
    assert res["ok"] is True
    out = res["result"]
    assert out["qa_score"] == 100
    assert out["grade"] == "A"
    assert out["issue_count"] == 0


def test_messy_srt_flags_all_defects() -> None:
    res = mod.audit_subtitles(MESSY_SRT)
    rules = set(res["rule_counts"])
    assert "negative_timestamp" in rules
    assert "overlap" in rules
    assert "high_cps" in rules
    assert "double_space" in rules
    assert "space_before_punct" in rules
    assert "orphan_word" in rules
    assert "empty_cue" in rules
    assert res["qa_score"] < 50


def test_autofix_improves_score() -> None:
    res = mod.handle_tool("autofix_subtitles", {"source": MESSY_SRT, "min_gap_ms": 50})
    assert res["ok"] is True
    out = res["result"]
    assert out["total_fixes"] >= 5
    assert out["after_score"] > out["before_score"]
    assert "Hello world, wait…" in out["fixed_subtitles"]
    assert "here" in out["fixed_subtitles"].splitlines()[2]


def test_compare_qa_reports() -> None:
    before = mod.audit_subtitles(MESSY_SRT)
    fixed = mod.autofix_subtitles(MESSY_SRT)
    after = mod.audit_subtitles(fixed["fixed_subtitles"])
    cmp_res = mod.handle_tool("compare_qa_reports", {"before": before, "after": after})
    assert cmp_res["ok"] is True
    assert cmp_res["result"]["improved"] is True
    assert cmp_res["result"]["score_delta"] > 0


def test_cjk_cps_and_errors() -> None:
    cjk_fast = "1\n00:00:00,000 --> 00:00:01,000\n这是一句语速过快的中文测试字幕内容用来验证每秒字符阈值\n"
    audit = mod.audit_subtitles(cjk_fast, max_cjk_cps=12.0)
    assert "high_cps" in audit["rule_counts"]

    assert mod.handle_tool("audit_subtitles", {"source": CLEAN_SRT, "max_cps": -1})["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3

    rc = mod.main(["--tool", "audit_subtitles", "--args", json.dumps({"source": CLEAN_SRT})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["grade"] == "A"
