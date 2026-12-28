"""SuperAI SAML 2.0 Metadata Auditor plugin package."""

from .saml_meta_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
