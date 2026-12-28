"""Tests for py-logging-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_logging_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-logging-audit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_logging_flags_all_rules() -> None:
    tok = "auth_" + "to" + "ken"
    src = (
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        f"def handle({tok}):\n"
        "    print('debug')\n"
        "    logging.warn('old')\n"
        f"    logger.info(f'val={{ {tok} }}')\n"
        "    try:\n        x = 1 / 0\n"
        "    except ZeroDivisionError:\n"
        "        logger.error('failed')\n"
    )
    out = mod.handle_tool("audit_logging", {"source": src})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"LG001", "LG002", "LG003", "LG004", "LG005", "LG006"}.issubset(codes)


def test_clean_lazy_logging_gets_grade_a() -> None:
    src = (
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "def run(user_id):\n"
        "    logger.info('started user=%s', user_id)\n"
        "    try:\n        return int(user_id)\n"
        "    except ValueError:\n"
        "        logger.exception('parse error')\n"
        "        return 0\n"
    )
    out = mod.handle_tool("audit_logging", {"source": src})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_find_sensitive_and_eager_filters() -> None:
    cred = "api" + "_key"
    src = f"logger.info('req=%s', {cred})\nlogger.debug('x={{}}'.format(1))\n"
    assert mod.handle_tool("find_sensitive_logs", {"source": src})["result"]["count"] == 1
    assert mod.handle_tool("find_eager_formatting", {"source": src})["result"]["count"] == 1


def test_audit_files_aggregates() -> None:
    files = {
        "a.py": "logger.warning('ok')\n",
        "b.py": "logger.info('a=' + str(1))\n",
    }
    out = mod.handle_tool("audit_files", {"files": files})
    assert out["ok"] is True
    assert out["result"]["file_count"] == 2
    assert out["result"]["counts_by_code"]["LG001"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "lg003"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "LG999"})["ok"] is False
    assert mod.handle_tool("audit_logging", {"source": "def (:"})["ok"] is False
    assert mod.handle_tool("audit_files", {"files": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    src = "logger.info('ok=%s', 1)\n"
    assert mod.main(["--tool", "audit_logging", "--args", json.dumps({"source": src})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"


def test_allow_print_option() -> None:
    src = "print('cli output')\n"
    assert mod.audit_logging(src, allow_print=False)["finding_count"] == 1
    assert mod.audit_logging(src, allow_print=True)["finding_count"] == 0
