"""SuperAI plugin package for win-wsl-utf8-qa."""

from .win_wsl_utf8_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_encoding_manifest,
    audit_locale_env,
    handle_tool_call,
    inspect_byte_sample,
    main,
    recommend_utf8_env,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_encoding_manifest",
    "audit_locale_env",
    "handle_tool_call",
    "inspect_byte_sample",
    "main",
    "recommend_utf8_env",
]
