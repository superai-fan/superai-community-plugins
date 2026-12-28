"""Public exports for superai-microcopy-i18n-qa."""

from .microcopy_i18n_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_expansion_risk,
    check_placeholder_parity,
    check_plural_coverage,
    diff_locale_keys,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_expansion_risk",
    "check_placeholder_parity",
    "check_plural_coverage",
    "diff_locale_keys",
    "handle_tool_call",
]
