"""SuperAI plugin exports for mobile-deep-qr."""

from .mobile_deep_qr import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_app_link_spec,
    build_association_manifests,
    build_landing_card_html,
    generate_deeplink_matrix_svg,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_landing_card_html",
    "generate_deeplink_matrix_svg",
    "audit_app_link_spec",
    "build_association_manifests",
    "handle_tool_call",
    "main",
]
