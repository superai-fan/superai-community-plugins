"""Tests for py-doc-sync-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_doc_sync_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-doc-sync-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_extract_python_blocks_and_syntax() -> None:
    md = "Intro\n```python\nx = 1 + 2\n```\n```bash\necho hi\n```\n```py\ndef broken(:\n```\n"
    ext = mod.handle_tool("extract_python_blocks", {"markdown": md})
    assert ext["ok"] is True
    assert ext["plugin_id"] == mod.PLUGIN_ID
    assert ext["result"]["block_count"] == 2

    syn = mod.handle_tool("check_snippets_syntax", {"markdown": md})
    assert syn["ok"] is True
    assert syn["result"]["valid_count"] == 1
    assert syn["result"]["error_count"] == 1


def test_audit_doc_sync_catches_drift_and_undocumented() -> None:
    src = (
        "def compute(left, right):\n    return left + right\n"
        "def unused_helper():\n    return 0\n"
    )
    md = "```python\ncompute(1, 2, 3, stale_kw=True)\n```\n"
    out = mod.handle_tool("audit_doc_sync", {"markdown": md, "source": src})
    assert out["ok"] is True
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"DS003", "DS004", "DS005"}.issubset(codes)
    assert out["result"]["undocumented_apis"] == ["unused_helper"]


def test_clean_synced_doc_gets_grade_a() -> None:
    src = "def greet(name: str, excited: bool = False) -> str:\n    return name\n"
    md = "```python\ngreet('world', excited=True)\n```\n"
    out = mod.handle_tool("audit_doc_sync", {"markdown": md, "source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_extract_module_api_and_undocumented() -> None:
    src = "def alpha(x):\n    return x\ndef beta(y):\n    return y\n"
    api = mod.handle_tool("extract_module_api", {"source": src})
    assert api["ok"] is True and api["result"]["api_count"] == 2
    undoc = mod.handle_tool("find_undocumented_apis", {"markdown": "```python\nalpha(1)\n```", "source": src})
    assert undoc["result"]["undocumented_apis"] == ["beta"]
    assert undoc["result"]["coverage_pct"] == 50.0


def test_unclosed_fence_flagged() -> None:
    out = mod.audit_doc_sync("```python\nx = 1\n", "def f():\n    pass\n")
    assert any(f["code"] == "DS001" for f in out["findings"])


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("extract_python_blocks", {"markdown": 123})["ok"] is False
    assert mod.handle_tool("extract_module_api", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"markdown": "```python\nx = 1\n```\n"})
    assert mod.main(["--tool", "check_snippets_syntax", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["all_valid"] is True
