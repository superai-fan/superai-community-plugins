"""Slash-Command & Chat Bot Menu Auditor plugin exports."""

from .bot_cmd_schema_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_command_schemas,
    detect_alias_collisions,
    export_command_docs,
    handle_tool_call,
    main,
    parse_slash_invocation,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_command_schemas",
    "detect_alias_collisions",
    "parse_slash_invocation",
    "export_command_docs",
    "handle_tool_call",
    "main",
]
