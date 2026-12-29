"""SuperAI plugin exports for voice-glossary-ipa."""

from .voice_glossary_ipa import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_lexicon_to_text,
    export_pls_xml,
    handle_tool_call,
    scan_script_pronunciation,
    validate_lexicon,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "apply_lexicon_to_text",
    "export_pls_xml",
    "handle_tool_call",
    "scan_script_pronunciation",
    "validate_lexicon",
]
