"""SuperAI Offline SBOM & SPDX Builder plugin package."""

from .sbom_spdx_builder import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
