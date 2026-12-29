"""SuperAI plugin package for tool-schema-comp."""

from .tool_schema_comp import (
    PLUGIN_ID,
    TOOL_SPEC,
    compress_catalog,
    handle_tool_call,
    measure_footprint,
    recommend_trim_targets,
    verify_contract_parity,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compress_catalog",
    "handle_tool_call",
    "measure_footprint",
    "recommend_trim_targets",
    "verify_contract_parity",
]
