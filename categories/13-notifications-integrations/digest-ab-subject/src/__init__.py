"""Public exports for superai-digest-ab-subject."""

from .digest_ab_subject import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subject_line,
    compare_ab_subjects,
    handle_tool_call,
    lint_digest_batch,
    preview_client_truncations,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_subject_line",
    "preview_client_truncations",
    "compare_ab_subjects",
    "lint_digest_batch",
]
