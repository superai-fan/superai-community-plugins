"""SuperAI plugin package for wsl-path-case-fix."""

from .wsl_path_case_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_import_cases,
    extract_relative_imports,
    find_case_collisions,
    generate_case_patch_plan,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_import_cases",
    "extract_relative_imports",
    "find_case_collisions",
    "generate_case_patch_plan",
    "handle_tool_call",
    "main",
]
