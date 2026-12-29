"""Public exports for superai-table-csv-a11y."""

from .table_csv_a11y import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_table_accessibility,
    compile_csv_table_html,
    compile_json_table_html,
    handle_tool_call,
    inspect_table_dataset,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_table_accessibility",
    "compile_csv_table_html",
    "compile_json_table_html",
    "handle_tool_call",
    "inspect_table_dataset",
]
