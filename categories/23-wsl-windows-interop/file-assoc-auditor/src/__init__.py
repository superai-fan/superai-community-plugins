"""Cross-OS File Extension & MIME Handler Auditor package exports."""

from .file_assoc_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_associations,
    build_mapping_matrix,
    detect_mime_conflicts,
    handle_tool_call,
    lint_handler_security,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_associations",
    "build_mapping_matrix",
    "detect_mime_conflicts",
    "handle_tool_call",
    "lint_handler_security",
]
