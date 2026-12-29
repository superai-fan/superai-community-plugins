"""SuperAI Plot-Twist & Foreshadowing Audit Forge plugin package."""

from .story_plot_twist import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_foreshadowing,
    export_twist_card,
    generate_twist_blueprint,
    handle_tool_call,
    list_twist_archetypes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "list_twist_archetypes",
    "generate_twist_blueprint",
    "audit_foreshadowing",
    "export_twist_card",
    "handle_tool_call",
]
