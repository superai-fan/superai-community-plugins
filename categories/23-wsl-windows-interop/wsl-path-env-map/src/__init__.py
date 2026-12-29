"""SuperAI plugin package for wsl-path-env-map."""

from .wsl_path_env_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dir_policy,
    export_xdg_env_snippet,
    handle_tool_call,
    main,
    map_tool_roots,
    resolve_xdg_layout,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_dir_policy",
    "export_xdg_env_snippet",
    "handle_tool_call",
    "main",
    "map_tool_roots",
    "resolve_xdg_layout",
]
