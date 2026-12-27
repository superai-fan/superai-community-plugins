"""SuperAI plugin exports for episode-seo-titles."""

from .episode_seo_titles import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chapter_names,
    build_social_promo_copy,
    compare_title_variants,
    handle_tool_call,
    score_episode_title,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_chapter_names",
    "build_social_promo_copy",
    "compare_title_variants",
    "handle_tool_call",
    "score_episode_title",
]
