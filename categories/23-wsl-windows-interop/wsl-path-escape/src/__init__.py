"""SuperAI plugin package for wsl-path-escape."""

from .wsl_path_escape import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_path_metachars,
    build_safe_argv,
    escape_path_posix,
    handle_tool_call,
    main,
    normalize_argv_paths,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_path_metachars",
    "build_safe_argv",
    "escape_path_posix",
    "handle_tool_call",
    "main",
    "normalize_argv_paths",
]
