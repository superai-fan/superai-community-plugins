"""Webhook Signature & Replay Guard Kit plugin exports."""

from .webhook_sig_verify import (
    PLUGIN_ID,
    TOOL_SPEC,
    canonicalize_headers,
    check_replay_nonces,
    handle_tool_call,
    main,
    sign_webhook_payload,
    verify_webhook_signature,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "sign_webhook_payload",
    "verify_webhook_signature",
    "check_replay_nonces",
    "canonicalize_headers",
    "handle_tool_call",
    "main",
]
