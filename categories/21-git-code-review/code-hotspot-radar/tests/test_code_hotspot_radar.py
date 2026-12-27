"""Tests for code-hotspot-radar plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import code_hotspot_radar as mod  # noqa: E402


COMPLEX_PY = """
def dispatch_event(event, flags, mode):
    total = 0
    if event == "a" and flags:
        for item in flags:
            if item > 0:
                total += item
            elif item < -5 or mode == "strict":
                total -= 1
    elif event == "b":
        while total < 3:
            total += 1
    try:
        return total
    except ValueError:
        return -1
"""

SIMPLE_PY = """
def add(a, b):
    return a + b
"""

SAMPLE_NUMSTAT = """COMMIT: aaa111 | alice
40\t10\tsrc/engine.py
12\t3\tsrc/helper.py

COMMIT: bbb222 | alice
25\t5\tsrc/engine.py
5\t1\tsrc/helper.py

COMMIT: ccc333 | alice
30\t8\tsrc/engine.py
"""


def test_analyze_commit_churn_numstat_and_coupling():
    res = mod.analyze_commit_churn(numstat_log=SAMPLE_NUMSTAT)
    assert res["commits_analyzed"] == 3
    top = res["files"][0]
    assert top["path"] == "src/engine.py"
    assert top["commits"] == 3
    assert top["total_churn"] == 118
    assert top["bus_factor_risk"] is True
    assert res["couplings"][0]["co_changes"] == 2


def test_analyze_python_complexity_metrics():
    res = mod.analyze_python_complexity({"src/engine.py": COMPLEX_PY, "src/helper.py": SIMPLE_PY})
    assert res["files_analyzed"] == 2
    assert res["parse_errors"] == []
    by_path = {f["path"]: f for f in res["files"]}
    assert by_path["src/engine.py"]["max_complexity"] >= 8
    assert by_path["src/engine.py"]["functions"][0]["max_nesting"] >= 2
    assert by_path["src/helper.py"]["max_complexity"] == 1


def test_analyze_python_complexity_syntax_error():
    res = mod.analyze_python_complexity({"broken.py": "def oops(:\n  pass"})
    assert res["files_analyzed"] == 0
    assert len(res["parse_errors"]) == 1


def test_rank_hotspots_prioritizes_churn_plus_complexity():
    res = mod.rank_hotspots(
        numstat_log=SAMPLE_NUMSTAT,
        sources={"src/engine.py": COMPLEX_PY, "src/helper.py": SIMPLE_PY},
    )
    assert res["total_files"] == 2
    first = res["hotspots"][0]
    assert first["path"] == "src/engine.py"
    assert first["priority"] in ("P0", "P1")
    assert first["risk_score"] > res["hotspots"][1]["risk_score"]
    assert "| Rank | Priority | File |" in res["markdown"]


def test_handle_tool_validation_errors():
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("analyze_python_complexity", {})["ok"] is False
    assert mod.handle_tool("analyze_commit_churn", {"top_n": 0})["ok"] is False
    ok = mod.handle_tool("rank_hotspots", {"commits": [{"author": "bob", "files": [{"path": "a.py", "additions": 10, "deletions": 2}]}]})
    assert ok["ok"] is True


def test_cli_main_and_manifest(capsys):
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-code-hotspot-radar"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "analyze_python_complexity",
        "--args",
        json.dumps({"sources": {"s.py": SIMPLE_PY}}),
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-code-hotspot-radar"
    assert manifest["category"] == "Git 与代码评审"
    assert manifest["execution_mode"] == "local_bridge"
    assert len(manifest) == 14
