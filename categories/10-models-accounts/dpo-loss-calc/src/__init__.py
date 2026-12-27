"""DPO Loss & Margin Calculator plugin package."""

from .dpo_loss_calc import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
