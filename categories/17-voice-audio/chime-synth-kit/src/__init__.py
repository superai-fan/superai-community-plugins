"""SuperAI plugin exports for chime-synth-kit."""

from .chime_synth_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_earcon_presets,
    synthesize_custom_chime,
    synthesize_earcon,
    synthesize_earcon_pack,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "list_earcon_presets",
    "synthesize_custom_chime",
    "synthesize_earcon",
    "synthesize_earcon_pack",
]
