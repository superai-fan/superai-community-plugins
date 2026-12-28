"""Multi-Topic Newsletter & Digest Assembler plugin exports."""

from .newsletter_digest import (
    PLUGIN_ID,
    TOOL_SPEC,
    assemble_newsletter_bundle,
    curate_digest_topics,
    handle_tool_call,
    main,
    render_digest_html,
    render_digest_text,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "curate_digest_topics",
    "render_digest_html",
    "render_digest_text",
    "assemble_newsletter_bundle",
    "handle_tool_call",
    "main",
]
