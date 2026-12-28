"""Tests for superai-legal-contract-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import legal_contract_skill as mod  # noqa: E402

SAMPLE_CONTRACT = (
    "1. Payment: Invoices are due Net 30.\n"
    "2. Confidentiality: Both parties protect confidential information for 3 years.\n"
    "3. Intellectual Property: Customer owns paid deliverables.\n"
    "4. Termination: Either party may terminate on 30 days notice.\n"
    "5. Liability: Vendor accepts unlimited liability for all losses.\n"
    "6. Renewal: This agreement will automatically renew each year.\n"
    "7. Changes: Vendor may modify this agreement at any time.\n"
)


def test_analyze_clauses_coverage_and_missing() -> None:
    res = mod.analyze_clauses(SAMPLE_CONTRACT)
    assert res["total_categories"] == 9
    assert res["found_count"] == 5
    found_keys = {c["key"] for c in res["found_clauses"]}
    assert {"payment", "confidentiality", "ip", "termination", "liability"} <= found_keys
    assert res["missing_count"] == 4
    assert "NOT legal advice" in res["disclaimer_en"]


def test_highlight_redlines_detects_risks() -> None:
    res = mod.highlight_redlines(SAMPLE_CONTRACT)
    assert res["risk_posture"] == "HIGH"
    assert res["severity_counts"]["high"] >= 2
    assert res["severity_counts"]["medium"] >= 1
    codes = {f["code"] for f in res["findings"]}
    assert {"unlimited_liability", "auto_renewal", "unilateral_amendment"} <= codes
    assert "不构成正式法律意见" in res["disclaimer_zh"]


def test_highlight_redlines_zh_and_low_risk() -> None:
    zh = mod.highlight_redlines("双方应遵守保密义务，付款节点按合同附件执行。")
    assert zh["risk_posture"] == "LOW"
    assert zh["redline_count"] == 0

    zh_high = mod.highlight_redlines("乙方承担无限责任，且甲方有权单方面变更条款。")
    assert zh_high["risk_posture"] == "HIGH"
    assert zh_high["redline_count"] == 2


def test_build_bilingual_summary() -> None:
    res = mod.build_bilingual_summary(SAMPLE_CONTRACT, contract_title="SaaS MSA")
    assert "SaaS MSA" in res["summary_en"]
    assert "《SaaS MSA》" in res["summary_zh"]
    assert "NOT legal advice" in res["summary_en"]
    assert "不构成正式法律意见" in res["summary_zh"]
    assert len(res["questions_for_counsel"]) >= 2


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("analyze_clauses", {"text": "  "})["ok"] is False
    assert mod.handle_tool("highlight_redlines", {})["ok"] is False
    assert mod.handle_tool("build_bilingual_summary", {"text": ""})["ok"] is False
    assert mod.handle_tool("analyze_clauses", "bad")["ok"] is False  # type: ignore[arg-type]


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-legal-contract-skill"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "build_bilingual_summary",
        "--args",
        json.dumps({"text": SAMPLE_CONTRACT, "contract_title": "MSA"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["risk_posture"] == "HIGH"


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-legal-contract-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: legal-contract-skill" in skill_text
    assert "NOT legal advice" in skill_text
