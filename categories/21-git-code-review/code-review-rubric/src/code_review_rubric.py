"""Structured PR Review Rubric & Score Builder (code-review-rubric).

Pure Python 3.12 stdlib implementation providing:
- Weighted PR rubric scoring across correctness, tests, readability, security, performance, docs
- Rubric preset library (default / security / frontend)
- Conventional Comments style constructive feedback formatter
- Markdown review scorecard summary renderer
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-code-review-rubric"

RUBRIC_PRESETS: dict[str, dict[str, float]] = {
    "default": {
        "correctness": 0.30,
        "tests": 0.20,
        "readability": 0.15,
        "security": 0.15,
        "performance": 0.10,
        "docs": 0.10,
    },
    "security": {
        "correctness": 0.25,
        "tests": 0.20,
        "readability": 0.10,
        "security": 0.30,
        "performance": 0.05,
        "docs": 0.10,
    },
    "frontend": {
        "correctness": 0.25,
        "tests": 0.15,
        "readability": 0.20,
        "security": 0.10,
        "performance": 0.20,
        "docs": 0.10,
    },
}

_LABEL_ORDER = ("blocker", "issue", "question", "suggestion", "nit", "praise")
_LABEL_PREFIX = {
    "blocker": "BLOCKER (must fix)",
    "issue": "ISSUE (non-blocking)",
    "question": "QUESTION",
    "suggestion": "SUGGESTION",
    "nit": "NIT (optional)",
    "praise": "PRAISE",
}


def compare_rubric_presets() -> dict[str, Any]:
    """Return all built-in weighted rubric presets and their dimension weights."""
    return {
        "preset_count": len(RUBRIC_PRESETS),
        "presets": RUBRIC_PRESETS,
        "dimensions": list(RUBRIC_PRESETS["default"].keys()),
        "scale": {"min": 0, "max": 5},
    }


def score_pr_rubric(
    scores: dict[str, float],
    preset: str = "default",
    custom_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Score a PR across weighted rubric dimensions on a 0..5 scale."""
    if not isinstance(scores, dict) or not scores:
        raise ValueError("'scores' must be a non-empty mapping of dimension -> 0..5 score.")

    if custom_weights is not None:
        if not isinstance(custom_weights, dict) or not custom_weights:
            raise ValueError("'custom_weights' must be a non-empty mapping.")
        weights = {str(k): float(v) for k, v in custom_weights.items() if float(v) > 0}
        preset_used = "custom"
    else:
        key = preset.strip().lower()
        if key not in RUBRIC_PRESETS:
            raise ValueError(f"Unknown rubric preset: {preset!r}. Available: {sorted(RUBRIC_PRESETS)}")
        weights = dict(RUBRIC_PRESETS[key])
        preset_used = key

    total_w = sum(weights.values())
    if total_w <= 0:
        raise ValueError("Rubric weights must sum to a positive number.")

    breakdown: list[dict[str, Any]] = []
    weighted_sum = 0.0
    weak_areas: list[str] = []
    critical_fail = False

    for dim, w in weights.items():
        if dim not in scores:
            raise ValueError(f"Missing score for rubric dimension '{dim}'.")
        val = float(scores[dim])
        if not (0.0 <= val <= 5.0):
            raise ValueError(f"Score for '{dim}' must be between 0 and 5.")
        norm_w = w / total_w
        contrib = (val / 5.0) * 100.0 * norm_w
        weighted_sum += contrib
        if val < 3.0:
            weak_areas.append(dim)
        if dim in {"correctness", "security"} and val <= 1.0:
            critical_fail = True
        breakdown.append(
            {
                "dimension": dim,
                "score": val,
                "weight": round(norm_w, 3),
                "weighted_points": round(contrib, 2),
            }
        )

    final_score = round(weighted_sum, 1)
    if critical_fail or final_score < 60.0:
        verdict = "request_changes"
    elif final_score < 80.0 or weak_areas:
        verdict = "comment"
    else:
        verdict = "approve"

    grade = (
        "A" if final_score >= 90 else
        "B" if final_score >= 80 else
        "C" if final_score >= 70 else
        "D" if final_score >= 60 else
        "F"
    )
    return {
        "preset": preset_used,
        "final_score": final_score,
        "grade": grade,
        "verdict": verdict,
        "critical_fail": critical_fail,
        "weak_areas": weak_areas,
        "breakdown": breakdown,
    }


def format_review_comments(comments: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize and format review comments using Conventional Comments severity labels."""
    if not isinstance(comments, list):
        raise ValueError("'comments' must be a list of comment objects.")

    formatted: list[dict[str, Any]] = []
    counts = {lbl: 0 for lbl in _LABEL_ORDER}

    for idx, raw in enumerate(comments):
        if not isinstance(raw, dict):
            raise ValueError(f"Comment at index {idx} must be an object.")
        label = str(raw.get("label", "suggestion")).strip().lower()
        if label not in counts:
            label = "suggestion"
        counts[label] += 1
        message = str(raw.get("message", "")).strip()
        if not message:
            raise ValueError(f"Comment at index {idx} has empty 'message'.")
        location = str(raw.get("location", "")).strip()
        loc_prefix = f"[{location}] " if location else ""
        suggestion = str(raw.get("suggestion", "")).strip()
        rendered = f"**{_LABEL_PREFIX[label]}**: {loc_prefix}{message}"
        if suggestion:
            rendered += f" (Suggested: {suggestion})"
        formatted.append(
            {
                "label": label,
                "blocking": label == "blocker",
                "location": location,
                "message": message,
                "rendered": rendered,
            }
        )

    formatted.sort(key=lambda item: _LABEL_ORDER.index(item["label"]))
    return {
        "comment_count": len(formatted),
        "blocker_count": counts["blocker"],
        "label_counts": counts,
        "comments": formatted,
    }


def render_rubric_summary(
    scores: dict[str, float],
    comments: list[dict[str, Any]] | None = None,
    preset: str = "default",
    pr_title: str = "Pull Request",
) -> dict[str, Any]:
    """Combine rubric scoring and tagged comments into a Markdown review summary."""
    rubric = score_pr_rubric(scores, preset=preset)
    fmt = format_review_comments(comments or [])

    effective_verdict = rubric["verdict"]
    if fmt["blocker_count"] > 0:
        effective_verdict = "request_changes"

    lines = [
        f"## Review Rubric Summary: {pr_title}",
        "",
        f"- **Score**: `{rubric['final_score']}/100` (grade `{rubric['grade']}`, preset `{rubric['preset']}`)",
        f"- **Verdict**: `{effective_verdict}` | **Blockers**: {fmt['blocker_count']}",
        "",
        "### Dimension Scores",
    ]
    for row in rubric["breakdown"]:
        lines.append(f"- **{row['dimension']}**: `{row['score']}/5` (weight {row['weight']}, +{row['weighted_points']} pts)")

    if rubric["weak_areas"]:
        lines.extend(["", f"### Weak Areas: {', '.join(rubric['weak_areas'])}"])

    if fmt["comments"]:
        lines.extend(["", "### Review Feedback"])
        for item in fmt["comments"]:
            lines.append(f"- {item['rendered']}")

    return {
        "verdict": effective_verdict,
        "rubric": rubric,
        "feedback": fmt,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_pr_rubric",
        "description": "Score a PR across weighted rubric dimensions (0..5) and compute verdict and grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "object"},
                "preset": {"type": "string", "default": "default"},
                "custom_weights": {"type": ["object", "null"]},
            },
            "required": ["scores"],
        },
    },
    {
        "name": "format_review_comments",
        "description": "Format review comments with Conventional Comments severity tags.",
        "inputSchema": {
            "type": "object",
            "properties": {"comments": {"type": "array"}},
            "required": ["comments"],
        },
    },
    {
        "name": "compare_rubric_presets",
        "description": "Return built-in weighted rubric presets (default, security, frontend).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "render_rubric_summary",
        "description": "Render a combined Markdown review scorecard and tagged comment feedback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "object"},
                "comments": {"type": "array"},
                "preset": {"type": "string", "default": "default"},
                "pr_title": {"type": "string", "default": "Pull Request"},
            },
            "required": ["scores"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "score_pr_rubric":
        return score_pr_rubric(
            scores=args["scores"],
            preset=str(args.get("preset", "default")),
            custom_weights=args.get("custom_weights"),
        )
    if name == "format_review_comments":
        return format_review_comments(comments=args["comments"])
    if name == "compare_rubric_presets":
        return compare_rubric_presets()
    if name == "render_rubric_summary":
        return render_rubric_summary(
            scores=args["scores"],
            comments=args.get("comments"),
            preset=str(args.get("preset", "default")),
            pr_title=str(args.get("pr_title", "Pull Request")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Structured PR Review Rubric & Score Builder MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
