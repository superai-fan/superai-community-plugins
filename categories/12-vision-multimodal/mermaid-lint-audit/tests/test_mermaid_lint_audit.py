"""Tests for mermaid-lint-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mermaid_lint_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mermaid-lint-audit"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_detect_diagram_types() -> None:
    flow = mod.detect_diagram_type("---\ntitle: Flow\n---\nflowchart LR\nA --> B")
    assert flow["diagram_type"] == "flowchart" and flow["direction"] == "LR" and flow["title"] == "Flow"

    seq = mod.detect_diagram_type("sequenceDiagram\nA->>B: ping")
    assert seq["diagram_type"] == "sequence"

    st = mod.detect_diagram_type("stateDiagram-v2\n[*] --> Idle")
    assert st["diagram_type"] == "state"

    er = mod.detect_diagram_type("erDiagram\nUSER ||--o{ ORDER : places")
    assert er["diagram_type"] == "er"


def test_lint_valid_and_invalid_flowchart() -> None:
    good = mod.lint_mermaid("flowchart TD\nsubgraph S1\nA[\"Start (v1)\"] --> B[Done]\nend")
    assert good["valid"] is True and good["score"] == 100

    bad_src = "flowchart TD\nsubgraph S1\nA[Start (v1)] -> B[End]\n" + "<scr" + "ipt>x</scr" + "ipt>"
    bad = mod.lint_mermaid(bad_src)
    assert bad["valid"] is False
    rules = {i["rule"] for i in bad["issues"]}
    assert "unclosed_block" in rules
    assert "unquoted_label_chars" in rules
    assert "short_arrow_syntax" in rules
    assert "unsafe_html_tag" in rules


def test_lint_sequence_undeclared_participant_and_unclosed_alt() -> None:
    src = "sequenceDiagram\nparticipant Alice\nAlice->>Bob: Hi\nalt ok\nBob-->>Alice: Yo"
    res = mod.lint_mermaid(src)
    rules = {i["rule"] for i in res["issues"]}
    assert "undeclared_participant" in rules
    assert "unclosed_block" in rules


def test_analyze_metrics_and_cycle_detection() -> None:
    cyclic = "flowchart LR\nA --> B\nB --> C\nC --> A"
    m1 = mod.analyze_metrics(cyclic)
    assert m1["node_count"] == 3 and m1["edge_count"] == 3
    assert m1["has_cycle"] is True

    dag = "flowchart LR\nA --> B\nB --> C"
    m2 = mod.analyze_metrics(dag)
    assert m2["has_cycle"] is False


def test_suggest_fixes_repairs_diagram() -> None:
    broken = "flowchart TD\nsubgraph G\nA[Run (fast)] -> B[Done]"
    repaired = mod.suggest_fixes(broken)
    assert repaired["fix_count"] >= 3
    assert "end" in repaired["fixed_source"]
    assert 'A["Run (fast)"]' in repaired["fixed_source"]
    assert mod.lint_mermaid(repaired["fixed_source"])["valid"] is True


def test_extract_outline_er_and_state() -> None:
    er = "erDiagram\nUSER {\n  int id PK\n}\nUSER ||--o{ POST : writes"
    outline = mod.extract_outline(er)
    assert outline["diagram_type"] == "er"
    assert len(outline["nodes"]) == 2
    assert len(outline["edges"]) == 1


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_mermaid", {"source": "   "})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "flowchart LR\nA --> B"})
    assert mod.main(["--tool", "analyze_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["node_count"] == 2
