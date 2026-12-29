"""Public exports for the qr-vcard-wifi-gen plugin."""

from .qr_vcard_wifi_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_calendar_qr_payload,
    build_vcard_payload,
    build_wifi_qr_payload,
    handle_tool_call,
    render_svg_matrix_preview,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "build_vcard_payload",
    "build_wifi_qr_payload",
    "build_calendar_qr_payload",
    "render_svg_matrix_preview",
]
