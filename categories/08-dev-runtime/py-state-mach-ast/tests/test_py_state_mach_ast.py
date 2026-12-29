"""Tests for superai-py-state-mach-ast."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

_SAMPLE = (
    "class OrderJob:\n"
    "    def __init__(self):\n"
    "        self.is_queued = True\n"
    "        self.is_running = False\n"
    "        self.is_done = False\n"
    "        self.has_failed = False\n"
    "    def start(self):\n"
    "        self.is_queued = False\n"
    "        self.is_running = True\n"
    "    def finish(self):\n"
    "        self.is_running = False\n"
    "        self.is_done = True\n"
    "class SimpleBox:\n"
    "    def __init__(self, val):\n"
    "        self.val = val\n"
)


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-state-mach-ast"
    assert data["slug"] == "py-state-mach-ast"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_detect_implicit_states() -> None:
    res = handle_tool("detect_implicit_states", {"source": _SAMPLE, "min_flags": 3})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["flagged_count"] == 1
    finding = res["result"]["findings"][0]
    assert finding["class_name"] == "OrderJob"
    assert finding["flag_count"] == 4
    assert finding["theoretical_states"] == 16
    assert finding["severity"] == "high"


def test_extract_flag_transitions() -> None:
    res = handle_tool("extract_flag_transitions", {"source": _SAMPLE})
    assert res["ok"] is True
    cls_info = res["result"]["classes"][0]
    edges = {(t["method"], t["from_flag"], t["to_flag"]) for t in cls_info["transitions"]}
    assert ("start", "is_queued", "is_running") in edges
    assert ("finish", "is_running", "is_done") in edges


def test_suggest_enum_refactor() -> None:
    res = handle_tool("suggest_enum_refactor", {"source": _SAMPLE})
    assert res["ok"] is True
    sg = res["result"]["suggestions"][0]
    assert sg["enum_name"] == "OrderJobState"
    assert sg["state_reduction"] == "16 -> 4"
    assert "class OrderJobState(Enum):" in sg["enum_stub"]
    assert 'RUNNING = "running"' in sg["enum_stub"]


def test_score_state_complexity() -> None:
    res = handle_tool("score_state_complexity", {"source": _SAMPLE})
    assert res["ok"] is True
    rows = res["result"]["classes"]
    assert rows[0]["class_name"] == "OrderJob"
    assert rows[0]["risk_tier"] == "high"
    assert rows[1]["class_name"] == "SimpleBox"
    assert rows[1]["risk_tier"] == "low"


def test_render_state_mermaid() -> None:
    res = handle_tool("render_state_mermaid", {"source": _SAMPLE, "class_name": "OrderJob"})
    assert res["ok"] is True
    md = res["result"]["mermaid"]
    assert md.startswith("stateDiagram-v2")
    assert "QUEUED --> RUNNING : start" in md
    assert "RUNNING --> DONE : finish" in md


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("detect_implicit_states", {"source": "class bad(:"})["ok"] is False
    assert handle_tool("detect_implicit_states", {"source": _SAMPLE, "min_flags": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"source": _SAMPLE, "min_flags": 3})
    assert main(["--tool", "detect_implicit_states", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["flagged_count"] == 1
    assert main(["--tool", "detect_implicit_states", "--args", "{bad"]) == 1
