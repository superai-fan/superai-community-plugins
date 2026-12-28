"""On-Call Readiness & Incident Drill Scorer plugin exports."""

from .pager_handoff_quiz import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_readiness_scorecard,
    generate_drill_scenario,
    handle_tool_call,
    main,
    score_drill_submission,
    verify_contact_recall,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_drill_scenario",
    "score_drill_submission",
    "verify_contact_recall",
    "build_readiness_scorecard",
    "handle_tool_call",
    "main",
]
