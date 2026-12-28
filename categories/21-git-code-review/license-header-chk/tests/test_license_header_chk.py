"""Unit tests for license_header_chk."""

from __future__ import annotations

import json
import pytest

from src.license_header_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_spdx_headers,
    check_license_compatibility,
    generate_third_party_notices,
    handle_tool_call,
    insert_spdx_headers,
    main,
)


def test_audit_spdx_headers_mixed_statuses() -> None:
    files = [
        {"path": "src/a.py", "content": "# SPDX-License-Identifier: MIT\nx = 1\n"},
        {"path": "src/b.ts", "content": "export const b = 2;\n"},
        {"path": "src/c.go", "content": "// SPDX-License-Identifier: Apache-2.0\npackage main\n"},
        {"path": "src/d.rs", "content": "// SPDX-License-Identifier: MIT\n// SPDX-License-Identifier: BSD-3-Clause\n"},
        {"path": "vendor/lib.js", "content": "console.log(1);\n"},
    ]
    res = audit_spdx_headers(files, expected_spdx="MIT", ignore_patterns=["vendor"])
    assert res["status_counts"]["compliant"] == 1
    assert res["status_counts"]["missing"] == 1
    assert res["status_counts"]["mismatch"] == 1
    assert res["status_counts"]["duplicate"] == 1
    assert res["status_counts"]["ignored"] == 1
    assert res["mixed_licenses"] is True
    assert res["all_compliant"] is False


def test_audit_spdx_require_copyright() -> None:
    res = audit_spdx_headers(
        [{"path": "app.py", "content": "# SPDX-License-Identifier: MIT\nprint(1)\n"}],
        expected_spdx="MIT",
        require_copyright=True,
    )
    assert res["status_counts"]["mismatch"] == 1
    assert "copyright" in res["files"][0]["issues"][0].lower()


def test_insert_spdx_preserves_shebang_and_encoding() -> None:
    files = [
        {"path": "run.py", "content": "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nprint('ok')\n"},
        {"path": "main.ts", "content": "export const x = 1;\n"},
        {"path": "style.css", "content": "body { margin: 0; }\n"},
    ]
    res = insert_spdx_headers(files, spdx_id="MIT", copyright_holder="Acme Labs", year="2026")
    assert res["modified_count"] == 3

    py_lines = res["files"][0]["content"].splitlines()
    assert py_lines[0] == "#!/usr/bin/env python3"
    assert py_lines[1] == "# -*- coding: utf-8 -*-"
    assert "SPDX-FileCopyrightText: 2026 Acme Labs" in py_lines[2]
    assert py_lines[3] == "# SPDX-License-Identifier: MIT"
    assert res["files"][1]["content"].startswith("// SPDX-FileCopyrightText:")
    assert res["files"][2]["content"].startswith("/* SPDX-FileCopyrightText:")


def test_insert_spdx_replace_existing() -> None:
    files = [{"path": "mod.go", "content": "// SPDX-License-Identifier: ISC\npackage mod\n"}]
    unchanged = insert_spdx_headers(files, spdx_id="MIT", replace_existing=False)
    assert unchanged["modified_count"] == 0
    assert unchanged["files"][0]["action"] == "unchanged"

    replaced = insert_spdx_headers(files, spdx_id="MIT", replace_existing=True)
    assert replaced["modified_count"] == 1
    assert "SPDX-License-Identifier: MIT" in replaced["files"][0]["content"]


def test_check_license_compatibility() -> None:
    ok = check_license_compatibility("MIT", ["Apache-2.0", "BSD-3-Clause", "ISC"])
    assert ok["overall_status"] == "compatible"
    assert ok["incompatible_count"] == 0

    bad = check_license_compatibility("MIT", ["Apache-2.0", "GPL-3.0-only", "Custom-1.0"])
    assert bad["overall_status"] == "incompatible"
    assert bad["incompatible_count"] == 1
    assert bad["review_count"] == 1

    gpl_ok = check_license_compatibility("GPL-3.0-only", ["GPL-3.0-or-later", "MIT"])
    assert gpl_ok["overall_status"] == "compatible"


def test_generate_third_party_notices() -> None:
    res = generate_third_party_notices(
        [
            {"name": "alpha", "version": "1.2.0", "license": "MIT", "copyright": "2025 Alpha Team"},
            {"name": "beta", "version": "2.0.0", "license": "Apache-2.0", "notice": "See NOTICE file"},
            {"name": "gamma", "version": "0.9.1", "license": "MIT"},
        ],
        project_name="Demo App",
        generated_date="2026-12-26",
    )
    assert res["license_groups"] == {"Apache-2.0": 1, "MIT": 2}
    md = res["markdown"]
    assert "# Third-Party Notices — Demo App" in md
    assert "## MIT (2)" in md
    assert "## Apache-2.0 (1)" in md


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        insert_spdx_headers([], spdx_id="   ")
    with pytest.raises(ValueError):
        check_license_compatibility("", ["MIT"])
    with pytest.raises(ValueError):
        generate_third_party_notices([{"version": "1.0"}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-license-header-chk"
    assert len(TOOL_SPEC) == 4
    dispatched = handle_tool_call(
        "check_license_compatibility",
        {"project_license": "Apache-2.0", "dependency_licenses": ["MIT"]},
    )
    assert dispatched["overall_status"] == "compatible"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
