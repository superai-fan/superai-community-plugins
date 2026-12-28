"""SuperAI IAM Policy Least-Privilege Reducer plugin package."""

from .iam_policy_shrink import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
