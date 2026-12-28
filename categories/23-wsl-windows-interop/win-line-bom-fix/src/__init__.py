"""SuperAI plugin package for win-line-bom-fix."""

from .win_line_bom_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_audit_buffers,
    handle_tool_call,
    inspect_text_hygiene,
    main,
    normalize_text_hygiene,
    recommend_eol_policy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "batch_audit_buffers",
    "handle_tool_call",
    "inspect_text_hygiene",
    "main",
    "normalize_text_hygiene",
    "recommend_eol_policy",
]
