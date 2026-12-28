"""Public exports for superai-notif-i18n-lint."""

from .notif_i18n_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_locale_parity,
    audit_plural_forms,
    check_expansion_risks,
    check_placeholder_consistency,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_locale_parity",
    "check_placeholder_consistency",
    "audit_plural_forms",
    "check_expansion_risks",
]
