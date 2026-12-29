"""SuperAI plugin package for prompt-var-linter."""

from .prompt_var_linter import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_template_inventory,
    handle_tool_call,
    infer_input_schema,
    lint_template,
    render_safe,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "extract_template_inventory",
    "handle_tool_call",
    "infer_input_schema",
    "lint_template",
    "render_safe",
]
