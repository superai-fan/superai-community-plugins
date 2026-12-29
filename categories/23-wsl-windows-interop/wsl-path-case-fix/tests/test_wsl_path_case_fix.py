"""Unit tests for wsl_path_case_fix."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_case_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_import_cases,
    extract_relative_imports,
    find_case_collisions,
    generate_case_patch_plan,
    handle_tool_call,
    main,
)

BS = chr(92)


def test_audit_import_cases_clean_js_and_py() -> None:
    res = audit_import_cases(
        repo_files=["src/app.ts", "src/components/Header.tsx", "pkg/core.py", "pkg/utils.py"],
        imports=[
            {"source": "src/app.ts", "specifier": "./components/Header", "lang": "ts"},
            {"source": "pkg/core.py", "specifier": ".utils", "lang": "py"},
        ],
    )
    assert res["status"] == "pass"
    assert res["exact_match_count"] == 2
    assert res["score"] == 100


def test_audit_import_cases_flags_mismatch_and_missing() -> None:
    bs_spec = f".{BS}components{BS}Header"
    res = audit_import_cases(
        repo_files=["src/app.ts", "src/components/Header.tsx", "pkg/core.py", "pkg/Utils.py"],
        imports=[
            {"source": "src/app.ts", "specifier": "./components/header", "lang": "ts"},
            {"source": "pkg/core.py", "specifier": ".utils", "lang": "py"},
            {"source": "src/app.ts", "specifier": "./missing", "lang": "ts"},
            {"source": "src/app.ts", "specifier": bs_spec, "lang": "ts"},
        ],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "IMPORT_CASE_MISMATCH" in codes
    assert "IMPORT_TARGET_MISSING" in codes
    assert "BACKSLASH_IN_IMPORT" in codes


def test_extract_relative_imports_js_and_py() -> None:
    js = "import Header from './Header';\nexport { a } from '../shared/a';\nimport react from 'react';\n"
    py = "from .utils import helper\nfrom ..core.mod import x\nimport os\n"
    assert extract_relative_imports(js, lang="js")["specifiers"] == ["./Header", "../shared/a"]
    assert extract_relative_imports(py, lang="py")["specifiers"] == [".utils", "..core.mod"]


def test_find_case_collisions() -> None:
    rep = find_case_collisions(["src/Util.py", "src/util.py", "src/app.py"])
    assert rep["status"] == "fail"
    assert rep["collision_count"] == 1
    assert rep["collisions"][0]["paths"] == ["src/Util.py", "src/util.py"]


def test_generate_case_patch_plan() -> None:
    plan = generate_case_patch_plan(
        repo_files=["src/app.ts", "src/Utils.ts", "pkg/a.py", "pkg/Helper.py"],
        imports=[
            {"source": "src/app.ts", "specifier": "./utils", "lang": "ts"},
            {"source": "pkg/a.py", "specifier": ".helper", "lang": "py"},
        ],
    )
    assert plan["patch_count"] == 2
    assert plan["patches"][0]["replacement"] == "./Utils"
    assert plan["patches"][1]["replacement"] == ".Helper"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="lang must be one of"):
        extract_relative_imports("", lang="ruby")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("find_case_collisions", {"repo_files": ["a.py", "b.py"]})
    assert out["status"] == "pass"


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-case-fix"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
