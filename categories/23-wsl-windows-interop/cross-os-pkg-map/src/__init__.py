"""APT / Winget / Brew Package Parity Mapper package exports."""

from .cross_os_pkg_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_package_parity,
    export_install_manifest,
    handle_tool_call,
    map_packages,
    render_parity_table,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_package_parity",
    "export_install_manifest",
    "handle_tool_call",
    "map_packages",
    "render_parity_table",
]
