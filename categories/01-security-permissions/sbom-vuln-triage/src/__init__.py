"""SuperAI plugin package exports for sbom-vuln-triage."""

from .sbom_vuln_triage import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
