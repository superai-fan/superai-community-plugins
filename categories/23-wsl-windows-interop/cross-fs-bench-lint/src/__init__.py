"""Cross-FS I/O & Symlink Compatibility Linter package exports."""

from .cross_fs_bench_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_paths,
    audit_symlinks,
    handle_tool_call,
    score_io_hotspots,
    suggest_rename_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_paths",
    "audit_symlinks",
    "handle_tool_call",
    "score_io_hotspots",
    "suggest_rename_fixes",
]
