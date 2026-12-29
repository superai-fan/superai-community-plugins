"""SuperAI Supply-Chain Hash & SLSA Verifier plugin package."""

from .supply_hash_verify import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
