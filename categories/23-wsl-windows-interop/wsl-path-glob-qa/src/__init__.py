"""SuperAI plugin package for wsl-path-glob-qa."""

from .wsl_path_glob_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_glob_ruleset,
    diff_glob_patterns,
    handle_tool_call,
    lint_glob_syntax,
    main,
    match_glob_cross_os,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_glob_ruleset",
    "diff_glob_patterns",
    "handle_tool_call",
    "lint_glob_syntax",
    "main",
    "match_glob_cross_os",
]
