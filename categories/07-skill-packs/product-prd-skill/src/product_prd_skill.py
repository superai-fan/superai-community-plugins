"""Pure-Python stdlib engine for the SuperAI Product PRD & RICE Skill."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-product-prd-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "draft_prd",
        "description": "Draft a structured PRD (problem, goals, non-goals, user stories, acceptance criteria, risks).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "problem": {"type": "string"},
                "goals": {"type": "array", "items": {"type": "string"}},
                "non_goals": {"type": "array", "items": {"type": "string"}},
                "user_stories": {"type": "array", "items": {"type": "string"}},
                "risks": {"type": "array", "items": {"type": "string"}},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["title", "problem"],
        },
    },
    {
        "name": "prioritize_rice",
        "description": "Score and rank roadmap features using (Reach * Impact * Confidence) / Effort.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "reach": {"type": "number"},
                            "impact": {"type": "number"},
                            "confidence": {"type": "number"},
                            "effort": {"type": "number"},
                        },
                        "required": ["name", "reach", "impact", "confidence", "effort"],
                    },
                },
            },
            "required": ["items"],
        },
    },
    {
        "name": "generate_edge_cases",
        "description": "Generate a categorized edge-case checklist tailored to feature traits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feature_name": {"type": "string"},
                "traits": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["auth", "payment", "realtime", "upload", "i18n", "mobile", "batch"],
                    },
                },
            },
            "required": ["feature_name"],
        },
    },
]

_BASE_EDGE_CASES: dict[str, list[str]] = {
    "empty_and_boundary": [
        "Empty list / first-run zero state displays clear guidance instead of blank UI.",
        "Minimum, maximum, negative, and off-by-one numeric inputs are validated consistently.",
        "Extremely long strings (255+ chars, Unicode emoji, CJK) wrap or truncate safely.",
    ],
    "network_and_resilience": [
        "Request timeout, offline state, and HTTP 429/500 responses show recoverable error states.",
        "Duplicate clicks or retried requests are idempotent and do not create duplicate records.",
        "Partial failure leaves data consistent with rollback or clear retry actions.",
    ],
    "audit_and_observability": [
        "Key state transitions emit structured logs without leaking secrets or PII.",
        "Feature flag or rollback switch allows safe disablement if regressions appear.",
    ],
}

_TRAIT_EDGE_CASES: dict[str, list[str]] = {
    "auth": [
        "Expired or revoked session redirects cleanly without losing unsaved form input.",
        "Unauthorized role accessing deep link directly receives 403 and no leaked metadata.",
        "Cross-tenant resource ID tampering is strictly rejected server-side.",
    ],
    "payment": [
        "Double-submit on checkout cannot charge the customer twice (idempotency key).",
        "Currency rounding, tax calculation, zero-amount coupons, and refunds reconcile cleanly.",
        "Webhook arriving out of order or twice updates order status safely.",
    ],
    "realtime": [
        "Reconnect after brief disconnect resyncs missed events without duplicates.",
        "Concurrent edits from two sessions follow documented conflict resolution rules.",
    ],
    "upload": [
        "Oversized file, mismatched MIME type, and corrupted archive fail with clear feedback.",
        "Interrupted upload cleans up partial temporary objects and supports retry.",
    ],
    "i18n": [
        "Date/time zones, DST transitions, and locale number formats render consistently.",
        "Expanded translated labels do not clip or break button layouts.",
    ],
    "mobile": [
        "Small viewports, virtual keyboard overlay, and notch safe areas keep CTAs accessible.",
        "Backgrounding and resuming the app preserves active draft state.",
    ],
    "batch": [
        "Large batch sizes (1k+ rows) paginate or stream without blocking the main thread.",
        "Mixed valid/invalid rows produce row-level error reports instead of silent drops.",
    ],
}


def _clean_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("Expected a list of strings")
    return [str(item).strip() for item in raw if str(item).strip()]


def draft_prd(
    title: str,
    problem: str,
    goals: list[str] | None = None,
    non_goals: list[str] | None = None,
    user_stories: list[str] | None = None,
    risks: list[str] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Produce a structured PRD dictionary and rendered Markdown document."""
    clean_title = str(title).strip()
    clean_problem = str(problem).strip()
    if not clean_title or not clean_problem:
        raise ValueError("title and problem must be non-empty strings")
    lang = str(language).strip().lower()
    if lang not in {"en", "zh"}:
        raise ValueError("language must be 'en' or 'zh'")

    g_list = _clean_list(goals) or (
        ["明确核心用户体验目标与可量化指标。"] if lang == "zh" else ["Deliver measurable improvement on the primary user workflow."]
    )
    ng_list = _clean_list(non_goals) or (
        ["本阶段暂不包含历史数据全量迁移。"] if lang == "zh" else ["Out of scope: full legacy data migration in v1."]
    )
    us_list = _clean_list(user_stories) or (
        [f"作为目标用户，我希望通过“{clean_title}”解决当前痛点并获得清晰反馈。"]
        if lang == "zh"
        else [f"As a target user, I want {clean_title} so that the core workflow is faster and clearer."]
    )
    r_list = _clean_list(risks) or (
        ["上线初期可能存在边界输入异常，需通过灰度开关与监控兜底。"]
        if lang == "zh"
        else ["Unexpected edge-case inputs on launch; mitigate via phased rollout and monitoring."]
    )

    acceptance_criteria = [
        {
            "id": f"AC-{idx:02d}",
            "given": "An authenticated user with valid permissions" if lang == "en" else "具备合法权限的用户",
            "when": f"They complete story US-{idx:02d}" if lang == "en" else f"执行用户故事 US-{idx:02d}",
            "then": "The state updates accurately with clear confirmation and audit log"
            if lang == "en"
            else "系统准确更新状态、给出明确反馈并记录审计日志",
        }
        for idx, _ in enumerate(us_list, start=1)
    ]

    if lang == "zh":
        md_lines = [
            f"# PRD：{clean_title}",
            "",
            "## 1. 问题背景",
            clean_problem,
            "",
            "## 2. 本期目标",
            *[f"- {g}" for g in g_list],
            "",
            "## 3. 非目标范围",
            *[f"- {ng}" for ng in ng_list],
            "",
            "## 4. 用户故事",
            *[f"- **US-{i:02d}**: {s}" for i, s in enumerate(us_list, start=1)],
            "",
            "## 5. 验收标准 (Given / When / Then)",
            *[f"- **{ac['id']}**: 给定 {ac['given']}，当 {ac['when']}，则 {ac['then']}。" for ac in acceptance_criteria],
            "",
            "## 6. 风险与应对",
            *[f"- {r}" for r in r_list],
        ]
    else:
        md_lines = [
            f"# PRD: {clean_title}",
            "",
            "## 1. Problem Statement",
            clean_problem,
            "",
            "## 2. Goals",
            *[f"- {g}" for g in g_list],
            "",
            "## 3. Non-Goals",
            *[f"- {ng}" for ng in ng_list],
            "",
            "## 4. User Stories",
            *[f"- **US-{i:02d}**: {s}" for i, s in enumerate(us_list, start=1)],
            "",
            "## 5. Acceptance Criteria (Given / When / Then)",
            *[f"- **{ac['id']}**: Given {ac['given']}, when {ac['when']}, then {ac['then']}." for ac in acceptance_criteria],
            "",
            "## 6. Risks & Mitigations",
            *[f"- {r}" for r in r_list],
        ]

    return {
        "title": clean_title,
        "language": lang,
        "problem": clean_problem,
        "goals": g_list,
        "non_goals": ng_list,
        "user_stories": [{"id": f"US-{i:02d}", "story": s} for i, s in enumerate(us_list, start=1)],
        "acceptance_criteria": acceptance_criteria,
        "risks": r_list,
        "markdown": "\n".join(md_lines),
    }


def prioritize_rice(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute RICE scores and rank feature candidates descending."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    ranked: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object")
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError(f"items[{idx}].name must be non-empty")
        reach = float(item["reach"])
        impact = float(item["impact"])
        confidence = float(item["confidence"])
        effort = float(item["effort"])
        if reach < 0 or impact <= 0 or not (0.0 < confidence <= 1.0) or effort <= 0:
            raise ValueError(
                f"items[{idx}] out of bounds: reach>=0, impact>0, 0<confidence<=1, effort>0"
            )
        score = round((reach * impact * confidence) / effort, 2)
        if score >= 500:
            tier = "P0"
        elif score >= 200:
            tier = "P1"
        elif score >= 50:
            tier = "P2"
        else:
            tier = "Backlog"
        ranked.append({
            "name": name,
            "reach": reach,
            "impact": impact,
            "confidence": confidence,
            "effort": effort,
            "rice_score": score,
            "tier": tier,
            "low_confidence_flag": confidence < 0.6,
        })

    ranked.sort(key=lambda r: r["rice_score"], reverse=True)
    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank
    return {
        "count": len(ranked),
        "formula": "(Reach * Impact * Confidence) / Effort",
        "ranked": ranked,
    }


def generate_edge_cases(
    feature_name: str,
    traits: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a categorized edge-case checklist tailored to feature traits."""
    name = str(feature_name).strip()
    if not name:
        raise ValueError("feature_name must be a non-empty string")
    chosen_traits = [str(t).strip().lower() for t in (traits or []) if str(t).strip()]
    unknown = [t for t in chosen_traits if t not in _TRAIT_EDGE_CASES]
    if unknown:
        raise ValueError(f"Unknown traits {unknown}; valid choices: {sorted(_TRAIT_EDGE_CASES)}")

    categories: dict[str, list[str]] = {k: list(v) for k, v in _BASE_EDGE_CASES.items()}
    for trait in chosen_traits:
        categories[trait] = list(_TRAIT_EDGE_CASES[trait])

    total_checks = sum(len(v) for v in categories.values())
    return {
        "feature_name": name,
        "traits": chosen_traits,
        "category_count": len(categories),
        "total_checks": total_checks,
        "checklist": categories,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH tool calls with a uniform response envelope."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "draft_prd":
            return {
                "ok": True,
                "result": draft_prd(
                    title=args["title"],
                    problem=args["problem"],
                    goals=args.get("goals"),
                    non_goals=args.get("non_goals"),
                    user_stories=args.get("user_stories"),
                    risks=args.get("risks"),
                    language=args.get("language", "en"),
                ),
            }
        if tool_name == "prioritize_rice":
            return {"ok": True, "result": prioritize_rice(items=args["items"])}
        if tool_name == "generate_edge_cases":
            return {
                "ok": True,
                "result": generate_edge_cases(
                    feature_name=args["feature_name"],
                    traits=args.get("traits"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except KeyError as exc:
        return {"ok": False, "error": f"Missing required argument: {exc.args[0]}"}
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI Product PRD & RICE Skill CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1

    response = handle_tool(parsed.tool, arguments)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
