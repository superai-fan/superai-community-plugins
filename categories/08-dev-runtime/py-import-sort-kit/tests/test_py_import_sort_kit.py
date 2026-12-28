"""Tests for py-import-sort-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import py_import_sort_kit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-py-import-sort-kit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_classify_imports_four_groups() -> None:
    src = (
        "from __future__ import annotations\n"
        "import json\n"
        "import some_third_party\n"
        "from myapp import config\n"
        "from . import helpers\n"
    )
    out = mod.handle_tool("classify_imports", {"source": src, "first_party": ["myapp"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    counts = out["result"]["counts"]
    assert counts["future"] == 1
    assert counts["stdlib"] == 1
    assert counts["third_party"] == 1
    assert counts["first_party"] == 2


def test_sort_imports_dedupes_and_orders() -> None:
    src = (
        "from myapp.api import route\n"
        "import sys\n"
        "import json\n"
        "import json\n"
        "from __future__ import annotations\n"
        "import alpha_lib\n"
        "from pathlib import PurePath, Path\n"
    )
    out = mod.handle_tool("sort_imports", {"source": src, "first_party": ["myapp"]})
    assert out["ok"] is True
    assert out["result"]["duplicates_removed"] == 1
    expected = (
        "from __future__ import annotations\n\n"
        "import json\n"
        "import sys\n"
        "from pathlib import Path, PurePath\n\n"
        "import alpha_lib\n\n"
        "from myapp.api import route"
    )
    assert out["result"]["sorted_block"] == expected


def test_audit_import_hygiene_flags_all_codes() -> None:
    src = (
        "import sys\n"
        "import json\n"
        "import json\n"
        "from math import *\n"
        "x = sys.version\n"
    )
    out = mod.handle_tool("audit_import_hygiene", {"source": src})
    assert out["ok"] is True
    codes = {i["code"] for i in out["result"]["issues"]}
    assert {"IMP001", "IMP002", "IMP003", "IMP004"}.issubset(codes)


def test_audit_import_hygiene_respects_dunder_all() -> None:
    src = (
        "import json\n\n"
        "__all__ = ['json']\n"
    )
    out = mod.handle_tool("audit_import_hygiene", {"source": src})
    assert out["ok"] is True
    assert out["result"]["clean"] is True


def test_verify_dunder_all_detects_missing_and_duplicates() -> None:
    src = (
        "from math import sqrt\n"
        "def alpha():\n"
        "    return 1\n"
        "def beta():\n"
        "    return 2\n"
        "__all__ = ['alpha', 'alpha', 'ghost', 'sqrt']\n"
    )
    out = mod.handle_tool("verify_dunder_all", {"source": src})
    assert out["ok"] is True
    res = out["result"]
    assert res["consistent"] is False
    assert res["duplicates"] == ["alpha"]
    assert res["missing_definitions"] == ["ghost"]
    assert res["unlisted_public_definitions"] == ["beta"]


def test_check_sort_needed_clean_and_unsorted() -> None:
    clean = "import json\nimport sys\n\nprint(json, sys)\n"
    dirty = "import sys\nimport json\n\nprint(json, sys)\n"
    assert mod.check_sort_needed(clean)["needs_sort"] is False
    assert mod.check_sort_needed(dirty)["needs_sort"] is True


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("sort_imports", {"source": "import ("})["ok"] is False
    assert mod.handle_tool("verify_dunder_all", {"source": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"source": "import sys\nimport os\n"})
    assert mod.main(["--tool", "sort_imports", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["sorted_block"] == "import os\nimport sys"
