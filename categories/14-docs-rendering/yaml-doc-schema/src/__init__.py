"""YAML Config to Reference Docs Generator plugin package."""

from .yaml_doc_schema import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_env_template,
    handle_tool_call,
    parse_annotated_yaml,
    render_config_html,
    render_config_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_env_template",
    "handle_tool_call",
    "parse_annotated_yaml",
    "render_config_html",
    "render_config_markdown",
]
