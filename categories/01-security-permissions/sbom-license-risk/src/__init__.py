"""SuperAI plugin package exports for sbom-license-risk."""

from .sbom_license_risk import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
