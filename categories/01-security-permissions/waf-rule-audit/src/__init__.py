"""SuperAI WAF & Rate-Limit Rule Auditor plugin package."""

from .waf_rule_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
