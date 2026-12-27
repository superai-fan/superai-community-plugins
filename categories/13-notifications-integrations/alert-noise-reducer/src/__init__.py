"""Alert Correlation & Fatigue Reducer plugin exports."""

from .alert_noise_reducer import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_maintenance_silences,
    correlate_alert_storms,
    handle_tool_call,
    main,
    rank_noisy_rules,
    suppress_flapping_and_duplicates,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "suppress_flapping_and_duplicates",
    "apply_maintenance_silences",
    "correlate_alert_storms",
    "rank_noisy_rules",
    "handle_tool_call",
    "main",
]
