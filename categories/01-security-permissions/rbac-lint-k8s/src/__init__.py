"""SuperAI Kubernetes RBAC Least-Privilege Linter plugin package."""

from .rbac_lint_k8s import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
