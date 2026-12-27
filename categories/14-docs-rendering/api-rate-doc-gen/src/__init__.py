"""Public exports for superai-api-rate-doc-gen."""

from .api_rate_doc_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    render_rate_docs_html,
    render_rate_docs_markdown,
    simulate_retry_schedule,
    validate_rate_policy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "render_rate_docs_html",
    "render_rate_docs_markdown",
    "simulate_retry_schedule",
    "validate_rate_policy",
]
