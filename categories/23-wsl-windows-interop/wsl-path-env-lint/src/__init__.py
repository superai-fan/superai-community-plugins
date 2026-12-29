"""Cross-OS Script Shebang & Entrypoint Linter package exports."""

from .wsl_path_env_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_entrypoint,
    audit_entrypoint_batch,
    handle_tool_call,
    render_wrapper_script,
    suggest_shebang,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_entrypoint",
    "audit_entrypoint_batch",
    "handle_tool_call",
    "render_wrapper_script",
    "suggest_shebang",
]
