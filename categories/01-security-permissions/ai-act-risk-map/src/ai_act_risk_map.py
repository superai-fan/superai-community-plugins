"""Offline EU AI Act risk-tier classifier and governance checklist mapper."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ai-act-risk-map"

PROHIBITED_FLAGS = {
    "subliminal_manipulation": "Subliminal or deceptive manipulation causing harm.",
    "vulnerability_exploitation": "Exploiting age/disability/social vulnerabilities.",
    "social_scoring": "Social scoring leading to unjustified detrimental treatment.",
    "untargeted_facial_scraping": "Untargeted scraping of facial images for recognition DBs.",
    "emotion_recognition_workplace": "Emotion inference in workplace or education settings.",
}

HIGH_RISK_DOMAINS = {
    "biometrics", "critical_infrastructure", "education", "employment",
    "essential_services", "credit_scoring", "law_enforcement", "migration",
    "justice", "medical_device", "safety_component",
}

LIMITED_FLAGS = {"chatbot", "synthetic_media", "deepfake", "emotion_general", "voice_clone"}

CONFORMITY_CONTROLS: tuple[dict[str, Any], ...] = (
    {"key": "risk_management_system", "min_tier": "high_risk", "weight": 5, "title": "Lifecycle risk-management system documented"},
    {"key": "data_governance", "min_tier": "high_risk", "weight": 5, "title": "Training/eval data bias and quality governance"},
    {"key": "technical_documentation", "min_tier": "high_risk", "weight": 4, "title": "Up-to-date Annex IV technical documentation"},
    {"key": "automatic_logging", "min_tier": "high_risk", "weight": 4, "title": "Automatic event logging for traceability"},
    {"key": "human_oversight", "min_tier": "high_risk", "weight": 5, "title": "Effective human oversight and override controls"},
    {"key": "accuracy_robustness_cyber", "min_tier": "high_risk", "weight": 5, "title": "Accuracy, robustness, and cybersecurity testing"},
    {"key": "post_market_monitoring", "min_tier": "high_risk", "weight": 4, "title": "Post-market monitoring and incident reporting"},
    {"key": "user_transparency_notice", "min_tier": "limited", "weight": 4, "title": "Clear disclosure that user interacts with AI"},
    {"key": "synthetic_content_labeling", "min_tier": "limited", "weight": 3, "title": "Machine-readable labeling for synthetic outputs"},
)

TIER_RANK = {"minimal": 1, "limited": 2, "high_risk": 3, "prohibited": 4}

TOOL_SPEC = [
    {
        "name": "classify_ai_system",
        "description": "Classify an AI system metadata dict into EU AI Act risk tier with legal rationale.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system": {"type": "object"},
            },
            "required": ["system"],
        },
    },
    {
        "name": "get_tier_obligations",
        "description": "Return mandatory governance and transparency obligations for an EU AI Act risk tier.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string"},
                "is_gpai": {"type": "boolean"},
                "systemic_risk_gpai": {"type": "boolean"},
            },
            "required": ["tier"],
        },
    },
    {
        "name": "score_conformity",
        "description": "Score an AI system's compliance readiness against applicable conformity controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string"},
                "controls": {"type": "object"},
            },
            "required": ["tier", "controls"],
        },
    },
    {
        "name": "audit_ai_portfolio",
        "description": "Evaluate risk-tier distribution and conformity gaps across an inventory of AI systems.",
        "input_schema": {
            "type": "object",
            "properties": {
                "systems": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["systems"],
        },
    },
    {
        "name": "generate_governance_plan",
        "description": "Generate prioritized deployment-readiness obligations for an AI system.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system": {"type": "object"},
                "controls": {"type": "object"},
            },
            "required": ["system"],
        },
    },
]


def classify_ai_system(args: dict[str, Any]) -> dict[str, Any]:
    sys_info = args.get("system")
    if not isinstance(sys_info, dict):
        raise ValueError("'system' must be a JSON object.")
    name = str(sys_info.get("name") or "unnamed-ai")
    flags = {str(f).strip().lower() for f in (sys_info.get("capabilities") or sys_info.get("flags") or [])}
    domain = str(sys_info.get("domain") or "").strip().lower()

    reasons: list[str] = []
    prohibited_hits = [desc for key, desc in PROHIBITED_FLAGS.items() if key in flags or sys_info.get(key) is True]
    if prohibited_hits:
        return {
            "name": name,
            "risk_tier": "prohibited",
            "deployment_permitted": False,
            "is_gpai": bool(sys_info.get("is_gpai", False)),
            "reasons": prohibited_hits,
        }

    if domain in HIGH_RISK_DOMAINS or sys_info.get("safety_component") is True or (domain in ("hr", "finance") and sys_info.get("automated_decision") is True):
        reasons.append(f"Domain '{domain or 'safety_component'}' falls under Annex III / high-risk classification.")
        tier = "high_risk"
    elif flags & LIMITED_FLAGS or sys_info.get("user_facing_generative") is True:
        reasons.append("System triggers transparency obligations (chat/synthetic/labeling).")
        tier = "limited"
    else:
        reasons.append("No prohibited, high-risk, or limited transparency triggers detected.")
        tier = "minimal"

    return {
        "name": name,
        "risk_tier": tier,
        "deployment_permitted": True,
        "is_gpai": bool(sys_info.get("is_gpai", False)),
        "systemic_risk_gpai": bool(sys_info.get("systemic_risk_gpai", False)),
        "reasons": reasons,
    }


def get_tier_obligations(args: dict[str, Any]) -> dict[str, Any]:
    tier = str(args.get("tier") or "").strip().lower()
    if tier not in TIER_RANK:
        raise ValueError(f"Unknown tier '{tier}'. Expected one of {sorted(TIER_RANK)}.")
    if tier == "prohibited":
        return {"tier": tier, "obligations": ["Do not place on market or put into service (prohibited practice)."], "count": 1}

    rank = TIER_RANK[tier]
    obls = [c["title"] for c in CONFORMITY_CONTROLS if TIER_RANK[c["min_tier"]] <= rank]
    if not obls:
        obls = ["Voluntary codes of conduct and internal AI literacy recommended."]
    if args.get("is_gpai"):
        obls.append("Maintain GPAI technical docs, copyright policy, and training-content summary.")
    if args.get("systemic_risk_gpai"):
        obls.append("Perform adversarial red-teaming, systemic-risk assessments, and incident reporting.")
    return {"tier": tier, "count": len(obls), "obligations": obls}


def score_conformity(args: dict[str, Any]) -> dict[str, Any]:
    tier = str(args.get("tier") or "").strip().lower()
    controls = args.get("controls")
    if tier not in TIER_RANK or not isinstance(controls, dict):
        raise ValueError("Valid 'tier' and dict 'controls' are required.")
    if tier == "prohibited":
        return {"tier": tier, "score": 0.0, "compliant": False, "missing": ["prohibited_use_case"]}
    if tier == "minimal":
        return {"tier": tier, "score": 100.0, "compliant": True, "missing": []}

    rank = TIER_RANK[tier]
    applicable = [c for c in CONFORMITY_CONTROLS if TIER_RANK[c["min_tier"]] <= rank]
    total_w = sum(c["weight"] for c in applicable)
    earned_w = 0
    missing = []
    for c in applicable:
        if controls.get(c["key"], False):
            earned_w += c["weight"]
        else:
            missing.append(c["key"])
    score = round((earned_w / total_w) * 100.0, 2) if total_w else 100.0
    return {
        "tier": tier,
        "applicable_count": len(applicable),
        "score": score,
        "compliant": len(missing) == 0,
        "missing": missing,
    }


def audit_ai_portfolio(args: dict[str, Any]) -> dict[str, Any]:
    systems = args.get("systems")
    if not isinstance(systems, list) or not systems:
        raise ValueError("'systems' must be a non-empty list.")
    tier_counts = {"minimal": 0, "limited": 0, "high_risk": 0, "prohibited": 0}
    entries = []
    for item in systems:
        if not isinstance(item, dict):
            continue
        cls = classify_ai_system({"system": item})
        sc = score_conformity({"tier": cls["risk_tier"], "controls": item.get("controls") or {}})
        tier_counts[cls["risk_tier"]] += 1
        entries.append({"name": cls["name"], "risk_tier": cls["risk_tier"], "score": sc["score"], "compliant": sc["compliant"]})

    return {
        "system_count": len(entries),
        "tier_counts": tier_counts,
        "prohibited_count": tier_counts["prohibited"],
        "compliant_count": sum(1 for e in entries if e["compliant"]),
        "systems": entries,
    }


def generate_governance_plan(args: dict[str, Any]) -> dict[str, Any]:
    cls = classify_ai_system({"system": args.get("system")})
    sc = score_conformity({"tier": cls["risk_tier"], "controls": args.get("controls") or {}})
    ctrl_lookup = {c["key"]: c for c in CONFORMITY_CONTROLS}
    actions = []
    for key in sc["missing"]:
        meta = ctrl_lookup.get(key)
        actions.append({
            "key": key,
            "weight": meta["weight"] if meta else 10,
            "action": meta["title"] if meta else "Decommission or redesign prohibited AI capability.",
        })
    actions.sort(key=lambda a: (-a["weight"], a["key"]))
    return {
        "name": cls["name"],
        "risk_tier": cls["risk_tier"],
        "deployment_permitted": cls["deployment_permitted"],
        "current_score": sc["score"],
        "action_count": len(actions),
        "actions": actions,
    }


_HANDLERS = {
    "classify_ai_system": classify_ai_system,
    "get_tier_obligations": get_tier_obligations,
    "score_conformity": score_conformity,
    "audit_ai_portfolio": audit_ai_portfolio,
    "generate_governance_plan": generate_governance_plan,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EU AI Act risk-tier mapper CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
