"""SuperAI plugin package exports for cosign-attest-lint."""

from .cosign_attest_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
