"""Public exports for the design-scale-lint plugin."""

from .design_scale_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_naming_conventions,
    check_monotonic_scale,
    handle_tool_call,
    lint_design_scales,
    main,
    suggest_canonical_scale,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_naming_conventions",
    "check_monotonic_scale",
    "handle_tool_call",
    "lint_design_scales",
    "main",
    "suggest_canonical_scale",
]
