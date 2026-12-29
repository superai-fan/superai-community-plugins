"""Pure-Python Classical Test Theory quiz QA lab: difficulty p, discrimination D, r_pbis, Cronbach's alpha, distractors."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-quiz-irt-scorer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_exam_matrix",
        "description": "Compute per-item difficulty p-value, upper/lower-27% discrimination D, point-biserial r, and Cronbach's alpha.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "number"}},
                    "description": "Rows are learners, columns are items (0/1 scored or numeric).",
                },
                "item_ids": {"type": "array", "items": {"type": "string"}, "description": "Optional labels per item column."},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "compute_cronbach_alpha",
        "description": "Compute Cronbach's alpha internal consistency reliability for a learner-by-item score matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "audit_mcq_distractors",
        "description": "Evaluate MCQ option selection rates across learners and flag non-functioning distractors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "responses": {"type": "array", "items": {"type": "string"}, "description": "Selected option per learner."},
                "correct_option": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "total_scores": {"type": "array", "items": {"type": "number"}, "description": "Optional total exam scores aligned with responses."},
            },
            "required": ["responses", "correct_option", "options"],
        },
    },
    {
        "name": "render_quiz_qa_markdown",
        "description": "Export an exam matrix analysis as a concise Markdown QA report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "item_ids": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["matrix"],
        },
    },
]


def _validate_matrix(matrix: list[list[float]]) -> tuple[list[list[float]], int, int]:
    if len(matrix) < 2:
        raise ValueError("At least 2 learner rows are required.")
    k = len(matrix[0])
    if k < 2:
        raise ValueError("At least 2 item columns are required.")
    clean: list[list[float]] = []
    for r in matrix:
        if len(r) != k:
            raise ValueError("All learner rows must have identical item count.")
        clean.append([float(v) for v in r])
    return clean, len(clean), k


def _sample_var(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    mean = sum(values) / n
    return sum((x - mean) ** 2 for x in values) / (n - 1)


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs)
    dy = sum((y - my) ** 2 for y in ys)
    denom = math.sqrt(dx * dy)
    return (num / denom) if denom > 0 else 0.0


def compute_cronbach_alpha(matrix: list[list[float]]) -> dict[str, Any]:
    """Calculate Cronbach's alpha reliability coefficient and qualitative band."""
    data, n, k = _validate_matrix(matrix)
    totals = [sum(row) for row in data]
    total_var = _sample_var(totals)
    item_vars = [_sample_var([data[i][j] for i in range(n)]) for j in range(k)]
    sum_item_var = sum(item_vars)
    if total_var <= 0:
        alpha = 0.0
    else:
        alpha = (k / (k - 1)) * (1.0 - (sum_item_var / total_var))
    alpha_r = round(alpha, 4)
    if alpha_r >= 0.90:
        band = "excellent"
    elif alpha_r >= 0.80:
        band = "good"
    elif alpha_r >= 0.70:
        band = "acceptable"
    elif alpha_r >= 0.60:
        band = "questionable"
    else:
        band = "poor"
    return {
        "learner_count": n,
        "item_count": k,
        "cronbach_alpha": alpha_r,
        "reliability_band": band,
        "mean_total_score": round(sum(totals) / n, 3),
        "total_variance": round(total_var, 4),
    }


def analyze_exam_matrix(
    matrix: list[list[float]],
    item_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Analyze item difficulty p, upper/lower-27% discrimination D, r_pbis, and reliability."""
    data, n, k = _validate_matrix(matrix)
    labels = [
        (str(item_ids[j]) if item_ids and j < len(item_ids) else f"Q{j + 1}")
        for j in range(k)
    ]
    totals = [sum(row) for row in data]
    ranked_indices = sorted(range(n), key=lambda i: totals[i], reverse=True)
    group_n = max(1, int(round(n * 0.27)))
    upper_idx = ranked_indices[:group_n]
    lower_idx = ranked_indices[-group_n:]

    items: list[dict[str, Any]] = []
    flagged: list[str] = []
    for j in range(k):
        col = [data[i][j] for i in range(n)]
        col_min, col_max = min(col), max(col)
        scale_max = 1.0 if col_max <= 1.0 and col_min >= 0.0 else col_max
        p_val = (sum(col) / n) / scale_max if scale_max > 0 else 0.0
        upper_p = (sum(col[i] for i in upper_idx) / group_n) / scale_max if scale_max > 0 else 0.0
        lower_p = (sum(col[i] for i in lower_idx) / group_n) / scale_max if scale_max > 0 else 0.0
        disc_d = upper_p - lower_p
        r_pbis = _pearson(col, totals)

        flags: list[str] = []
        if p_val >= 0.90:
            flags.append("too_easy")
        elif p_val <= 0.20:
            flags.append("too_hard")
        if disc_d < 0.0:
            flags.append("negative_discrimination")
        elif disc_d < 0.20:
            flags.append("low_discrimination")
        if flags:
            flagged.append(labels[j])

        items.append(
            {
                "item_id": labels[j],
                "difficulty_p": round(p_val, 3),
                "discrimination_d": round(disc_d, 3),
                "point_biserial_r": round(r_pbis, 3),
                "upper_group_p": round(upper_p, 3),
                "lower_group_p": round(lower_p, 3),
                "flags": flags,
            }
        )

    alpha_info = compute_cronbach_alpha(data)
    return {
        "learner_count": n,
        "item_count": k,
        "cronbach_alpha": alpha_info["cronbach_alpha"],
        "reliability_band": alpha_info["reliability_band"],
        "mean_total_score": alpha_info["mean_total_score"],
        "flagged_items": flagged,
        "items": items,
    }


def audit_mcq_distractors(
    responses: list[str],
    correct_option: str,
    options: list[str],
    total_scores: list[float] | None = None,
) -> dict[str, Any]:
    """Check selection share and optional score correlation for every MCQ option."""
    if not responses:
        raise ValueError("responses cannot be empty.")
    if correct_option not in options:
        raise ValueError("correct_option must be present in options.")
    if total_scores is not None and len(total_scores) != len(responses):
        raise ValueError("total_scores length must match responses length.")
    n = len(responses)
    counts = Counter(responses)
    report: list[dict[str, Any]] = []
    weak_distractors: list[str] = []

    for opt in options:
        cnt = counts.get(opt, 0)
        share = cnt / n
        is_key = opt == correct_option
        mean_score = None
        if total_scores is not None and cnt > 0:
            mean_score = round(sum(total_scores[i] for i, r in enumerate(responses) if r == opt) / cnt, 2)
        status = "key" if is_key else ("functional" if share >= 0.05 else "non_functioning")
        if not is_key and share < 0.05:
            weak_distractors.append(opt)
        report.append(
            {
                "option": opt,
                "is_correct": is_key,
                "count": cnt,
                "selection_rate": round(share, 3),
                "mean_total_score": mean_score,
                "status": status,
            }
        )
    return {
        "learner_count": n,
        "correct_option": correct_option,
        "p_value": round(counts.get(correct_option, 0) / n, 3),
        "weak_distractors": weak_distractors,
        "options": report,
    }


def render_quiz_qa_markdown(
    matrix: list[list[float]],
    item_ids: list[str] | None = None,
    title: str = "Quiz Quality Report",
) -> dict[str, Any]:
    """Render item difficulty, discrimination, and reliability as Markdown."""
    res = analyze_exam_matrix(matrix, item_ids=item_ids)
    lines = [
        f"# {title}",
        "",
        f"- Learners: **{res['learner_count']}** | Items: **{res['item_count']}**",
        f"- Mean score: **{res['mean_total_score']}**",
        f"- Cronbach's alpha: **{res['cronbach_alpha']}** (`{res['reliability_band']}`)",
        "",
        "| Item | Difficulty (p) | Discrimination (D) | Point-Biserial (r) | Flags |",
        "| --- | --- | --- | --- | --- |",
    ]
    for it in res["items"]:
        flg = ", ".join(it["flags"]) if it["flags"] else "ok"
        lines.append(f"| {it['item_id']} | {it['difficulty_p']} | {it['discrimination_d']} | {it['point_biserial_r']} | {flg} |")
    return {"title": title, "cronbach_alpha": res["cronbach_alpha"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding quiz QA function."""
    args = arguments or {}
    if name == "analyze_exam_matrix":
        return analyze_exam_matrix(matrix=list(args["matrix"]), item_ids=args.get("item_ids"))
    if name == "compute_cronbach_alpha":
        return compute_cronbach_alpha(matrix=list(args["matrix"]))
    if name == "audit_mcq_distractors":
        return audit_mcq_distractors(
            responses=list(args["responses"]),
            correct_option=str(args["correct_option"]),
            options=list(args["options"]),
            total_scores=args.get("total_scores"),
        )
    if name == "render_quiz_qa_markdown":
        return render_quiz_qa_markdown(
            matrix=list(args["matrix"]),
            item_ids=args.get("item_ids"),
            title=str(args.get("title", "Quiz Quality Report")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Item Difficulty, Discrimination & Quiz QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
