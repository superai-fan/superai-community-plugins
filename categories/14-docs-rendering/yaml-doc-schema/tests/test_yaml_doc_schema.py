"""Unit tests for yaml-doc-schema plugin."""

from __future__ import annotations

import json

import pytest

from src.yaml_doc_schema import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_env_template,
    handle_tool_call,
    main,
    parse_annotated_yaml,
    render_config_html,
    render_config_markdown,
)

SAMPLE_YAML = """
server:
  # Public listen host
  host: "localhost"
  port: 8080 # HTTP port
  debug: false
logging:
  # Log verbosity level
  level: info
  tags: [api, core]
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-yaml-doc-schema"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_annotated_yaml",
        "render_config_markdown",
        "render_config_html",
        "generate_env_template",
    }


def test_parse_annotated_yaml_nested_types_and_comments() -> None:
    parsed = parse_annotated_yaml(SAMPLE_YAML, env_prefix="SVC")
    assert parsed["entry_count"] == 5
    by_path = {e["path"]: e for e in parsed["entries"]}
    assert by_path["server.port"]["type"] == "integer"
    assert by_path["server.port"]["default"] == 8080
    assert by_path["server.port"]["env_var"] == "SVC_SERVER_PORT"
    assert "HTTP port" in by_path["server.port"]["description"]
    assert by_path["logging.tags"]["type"] == "array"
    assert by_path["server.debug"]["default"] is False


def test_parse_counts_undocumented_keys() -> None:
    res = parse_annotated_yaml("timeout: 30\n# Documented\nretries: 3")
    assert res["undocumented_count"] == 1


def test_render_config_markdown_grouped() -> None:
    out = render_config_markdown(SAMPLE_YAML, title="Service Config", env_prefix="SVC")
    md = out["markdown"]
    assert "# Service Config" in md
    assert "## `server`" in md
    assert "## `logging`" in md
    assert "`SVC_SERVER_HOST`" in md


def test_render_config_html_zero_cdn_and_escaped() -> None:
    xss_yaml = 'app:\n  # Note <script>\n  name: "Demo"\n'
    out = render_config_html(xss_yaml, title="Config <v1>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script>" not in doc
    assert "&lt;script&gt;" in doc
    assert "Config &lt;v1&gt;" in doc


def test_generate_env_template() -> None:
    out = generate_env_template(SAMPLE_YAML, env_prefix="MYAPP")
    assert out["template_name"] == "env.example"
    assert out["variable_count"] == 5
    assert "MYAPP_SERVER_PORT=8080" in out["content"]
    assert "MYAPP_LOGGING_TAGS=api,core" in out["content"]


def test_parse_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        parse_annotated_yaml(123)  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("generate_env_template", {"yaml_text": SAMPLE_YAML})
    assert out["variable_count"] == 5
