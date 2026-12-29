"""Tests for svg-sequence-gen plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_sequence_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SAMPLE_DSL = """
participant U as User
participant A as API
U->>A: Request
activate A
A->>A: Validate
alt Valid
A-->>U: 200 OK
end
deactivate A
note over U,A: Done
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-sequence-gen"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_sequence_dsl() -> None:
    res = mod.parse_sequence_dsl(SAMPLE_DSL)
    assert len(res["participants"]) == 2
    assert len(res["frames"]) == 1
    assert len(res["activations"]) == 1
    assert res["issues"] == []


def test_validate_sequence_dsl_errors() -> None:
    bad = "participant A\nA->>B: hi\nloop forever\nB-->>A: yo"
    res = mod.validate_sequence_dsl(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "unclosed_frame" in codes
    assert "undeclared_participant" in codes


def test_compute_sequence_stats() -> None:
    st = mod.compute_sequence_stats(SAMPLE_DSL)
    assert st["participant_count"] == 2
    assert st["message_count"] == 3
    assert st["self_call_count"] == 1
    assert st["busiest_participant"] == "A"


def test_render_sequence_svg_light_and_dark() -> None:
    res = mod.render_sequence_svg(SAMPLE_DSL, title="Auth <Flow>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Flow&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_sequence_svg(SAMPLE_DSL, theme="light")
    ET.fromstring(light["svg"])


def test_export_mermaid_sequence() -> None:
    res = mod.export_mermaid_sequence(SAMPLE_DSL)
    assert res["mermaid"].startswith("sequenceDiagram")
    assert "participant U as User" in res["mermaid"]
    assert "Note over U,A: Done" in res["mermaid"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_sequence_dsl", {"dsl": "  "})["ok"] is False
    assert mod.handle_tool("render_sequence_svg", {"dsl": SAMPLE_DSL, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"dsl": SAMPLE_DSL})
    assert mod.main(["--tool", "compute_sequence_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["message_count"] == 3
