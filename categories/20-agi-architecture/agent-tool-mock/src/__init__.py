"""SuperAI plugin package for agent-tool-mock."""

from .agent_tool_mock import (
    PLUGIN_ID,
    TOOL_SPEC,
    assert_expectations,
    coverage_report,
    handle_tool_call,
    simulate_calls,
    validate_fixtures,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "assert_expectations",
    "coverage_report",
    "handle_tool_call",
    "simulate_calls",
    "validate_fixtures",
]
