"""SuperAI Kubernetes Deploy Review Skill plugin package."""

from .k8s_deploy_skill import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
