"""SuperAI Email MIME & Attachment Auditor plugin package."""

from .email_mime_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
