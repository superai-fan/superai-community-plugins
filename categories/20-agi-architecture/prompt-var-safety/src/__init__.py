"""Template Slot Typing & Boundary Sanitizer plugin exports."""

from .prompt_var_safety import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_template_slots,
    handle_tool_call,
    render_safe_prompt,
    sanitize_slot_value,
    validate_slot_bindings,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "extract_template_slots",
    "validate_slot_bindings",
    "sanitize_slot_value",
    "render_safe_prompt",
]
