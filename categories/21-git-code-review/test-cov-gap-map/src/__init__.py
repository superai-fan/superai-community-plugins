"""Changed-Function to Unit-Test Gap Mapper plugin exports."""

from .test_cov_gap_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_changed_test_gaps,
    handle_tool_call,
    map_symbols_to_tests,
    rank_test_priorities,
    render_gap_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "find_changed_test_gaps",
    "handle_tool_call",
    "map_symbols_to_tests",
    "rank_test_priorities",
    "render_gap_report",
]
