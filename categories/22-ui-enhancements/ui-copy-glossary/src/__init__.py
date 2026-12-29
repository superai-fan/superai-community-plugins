"""Public exports for superai-ui-copy-glossary."""

from .ui_copy_glossary import (
    DEFAULT_GLOSSARY,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_button_verbs,
    audit_ui_terminology,
    build_glossary_report_md,
    check_bilingual_consistency,
    handle_tool_call,
)

__all__ = [
    "DEFAULT_GLOSSARY",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_button_verbs",
    "audit_ui_terminology",
    "build_glossary_report_md",
    "check_bilingual_consistency",
    "handle_tool_call",
]
