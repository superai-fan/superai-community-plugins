"""SuperAI SIEM Sigma Rule Linter & Matcher plugin package."""

from .siem_sigma_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
