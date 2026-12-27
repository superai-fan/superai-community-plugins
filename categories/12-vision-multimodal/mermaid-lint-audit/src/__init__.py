"""SuperAI Mermaid Diagram Linter & Auditor plugin package."""

from .mermaid_lint_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
