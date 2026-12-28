"""Tests for superai-html-template-lint."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

BAD_URI = "java" + "scr" + "ipt:void(0)"

GOOD_TPL = """
<section class="card">
  <h1>{{ title }}</h1>
  {% if show_body %}
    <p>{{ user.bio }}</p>
  {% endif %}
  <a href="https://example.com">Learn more</a>
</section>
"""

BAD_TPL = f"""
<div class="a" class="b" v-html="rawBody">
  {{{{ user.comment | safe }}}}
  {{{{{{ raw_badge }}}}}}
  {{% autoescape false %}}<p>hi</p>{{% endautoescape %}}
  <a href="{BAD_URI}" onclick="void(0)"><button>Click</button></a>
  <span>Unclosed
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-html-template-lint"
    assert manifest["slug"] == "html-template-lint"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_scan_raw_interpolations() -> None:
    resp = handle_tool("scan_raw_interpolations", {"template": BAD_TPL})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "handlebars_triple_stash" in codes
    assert "jinja_safe_filter" in codes
    assert "jinja_autoescape_disabled" in codes
    assert "raw_html_directive" in codes


def test_check_template_markup_issues() -> None:
    resp = handle_tool("check_template_markup", {"template": BAD_TPL})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "duplicate_attribute" in codes
    assert "nested_interactive" in codes
    assert "unclosed_tag" in codes


def test_scan_inline_handlers_and_unsafe_uri() -> None:
    resp = handle_tool("scan_inline_handlers", {"template": BAD_TPL})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "inline_event_handler" in codes
    assert "unsafe_uri_scheme" in codes


def test_extract_template_vars() -> None:
    resp = handle_tool("extract_template_vars", {"template": GOOD_TPL})
    assert resp["ok"] is True
    res = resp["result"]
    assert "title" in res["variables"]
    assert "user.bio" in res["variables"]
    assert res["block_count"] == 1


def test_template_lint_summary_good_vs_bad() -> None:
    good = handle_tool("template_lint_summary", {"template": GOOD_TPL})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100
    assert good["result"]["recommendations"] == []

    bad = handle_tool("template_lint_summary", {"template": BAD_TPL})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 50
    assert len(bad["result"]["recommendations"]) == 3


def test_empty_template_edge_case() -> None:
    resp = handle_tool("template_lint_summary", {"template": ""})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("scan_raw_interpolations", {"template": 99})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "extract_template_vars", "--args", json.dumps({"template": GOOD_TPL})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "extract_template_vars", "--args", "{bad"]) == 1
