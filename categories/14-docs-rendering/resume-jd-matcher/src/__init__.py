"""Bilingual JD Skill-Gap & Keyword Matcher plugin package."""

from .resume_jd_matcher import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_gap_study_plan,
    extract_skills,
    handle_tool_call,
    match_resume_to_jd,
    render_match_report_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_gap_study_plan",
    "extract_skills",
    "handle_tool_call",
    "match_resume_to_jd",
    "render_match_report_markdown",
]
