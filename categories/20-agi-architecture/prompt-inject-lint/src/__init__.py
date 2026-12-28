"""SuperAI plugin package for prompt-inject-lint."""

from .prompt_inject_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_prompt_template,
    handle_tool_call,
    harden_template,
    scan_untrusted_text,
    score_boundary_posture,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_prompt_template",
    "handle_tool_call",
    "harden_template",
    "scan_untrusted_text",
    "score_boundary_posture",
]
