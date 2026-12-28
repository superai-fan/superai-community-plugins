"""Declarative Git Hook Pipeline Composer plugin exports."""

from .git_hook_composer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_hook_pipeline,
    compile_posix_hook,
    export_precommit_config,
    handle_tool_call,
    validate_hook_spec,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_hook_pipeline",
    "compile_posix_hook",
    "export_precommit_config",
    "handle_tool_call",
    "validate_hook_spec",
]
