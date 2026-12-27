"""SuperAI Historical Rotor-Machine Educational Lab plugin package."""

from .cipher_enigma_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_settings,
    handle_tool_call,
    list_hardware,
    run_enigma,
    verify_reciprocity,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "list_hardware",
    "run_enigma",
    "verify_reciprocity",
    "compare_settings",
    "handle_tool_call",
]
