"""SuperAI Kubernetes NetworkPolicy Simulator plugin package."""

from .network_policy_k8s import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
