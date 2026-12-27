"""SuperAI X.509 Certificate & Chain Auditor plugin package."""

from .cert_x509_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
