"""Tests for py-docstr-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_docstr_auditor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-docstr-auditor"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_detect_style_google_numpy_rest() -> None:
    g = "Summary.\n\nArgs:\n    x: value\n\nReturns:\n    int\n"
    n = "Summary.\n\nParameters\n----------\nx : int\n    value\n"
    r = "Summary.\n:param x: value\n:returns: int\n:raises ValueError: bad\n"
    assert mod.handle_tool("detect_style", {"docstring": g})["result"]["style"] == "google"
    assert mod.handle_tool("detect_style", {"docstring": n})["result"]["style"] == "numpy"
    assert mod.handle_tool("detect_style", {"docstring": r})["result"]["style"] == "rest"


def test_check_signature_drift_flags_missing_stale_and_raises() -> None:
    src = (
        "def divide(a, b):\n"
        '    """Divide.\n\n'
        "    Args:\n"
        "        a: numerator\n"
        "        old_arg: removed\n"
        '    """\n'
        "    if b == 0:\n"
        "        raise ZeroDivisionError('zero')\n"
        "    return a / b\n"
    )
    out = mod.handle_tool("check_signature_drift", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"DOC002", "DOC003", "DOC004", "DOC005"}.issubset(codes)


def test_clean_google_docstring_gets_grade_a() -> None:
    src = (
        "def add(a: int, b: int) -> int:\n"
        '    """Add numbers.\n\n'
        "    Args:\n"
        "        a: First.\n"
        "        b: Second.\n\n"
        "    Returns:\n"
        "        Sum.\n"
        '    """\n'
        "    return a + b\n"
    )
    out = mod.handle_tool("audit_docstrings", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["coverage_pct"] == 100.0


def test_generate_docstring_skeleton() -> None:
    src = "def parse(text: str):\n    if not text:\n        raise ValueError('empty')\n    return text.strip()\n"
    out = mod.handle_tool("generate_docstring", {"source": src})
    assert out["ok"] is True
    doc = out["result"]["templates"][0]["docstring"]
    assert "Args:" in doc and "text:" in doc and "Returns:" in doc and "ValueError:" in doc


def test_audit_files_aggregates() -> None:
    files = {
        "a.py": 'def ok():\n    """Ok."""\n    return 1\n',
        "b.py": "def missing():\n    return 2\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["aggregate_coverage_pct"] == 50.0


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("audit_docstrings", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("detect_style", {"docstring": 123})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"docstring": "Summary.\n\nArgs:\n    x: val\n"})
    assert mod.main(["--tool", "detect_style", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["style"] == "google"
