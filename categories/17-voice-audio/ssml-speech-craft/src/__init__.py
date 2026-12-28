"""SuperAI plugin exports for ssml-speech-craft."""

from .ssml_speech_craft import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_ssml,
    compile_script_to_ssml,
    estimate_ssml_duration,
    handle_tool_call,
    validate_ssml,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_ssml",
    "compile_script_to_ssml",
    "estimate_ssml_duration",
    "handle_tool_call",
    "validate_ssml",
]
