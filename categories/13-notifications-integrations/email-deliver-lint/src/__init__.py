"""Email HTML, SPF/DKIM & Deliverability Linter plugin exports."""

from .email_deliver_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dmarc_record,
    audit_spf_record,
    handle_tool_call,
    lint_email_html,
    main,
    score_spam_risk,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "lint_email_html",
    "audit_spf_record",
    "audit_dmarc_record",
    "score_spam_risk",
    "handle_tool_call",
    "main",
]
