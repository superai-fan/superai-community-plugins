"""Cross-OS JSON-RPC & Stdio Framing Validator package exports."""

from .ipc_pipe_schema import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_id_pairing,
    frame_jsonrpc_messages,
    handle_tool_call,
    validate_content_length_stream,
    validate_ndjson_stream,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_id_pairing",
    "frame_jsonrpc_messages",
    "handle_tool_call",
    "validate_content_length_stream",
    "validate_ndjson_stream",
]
