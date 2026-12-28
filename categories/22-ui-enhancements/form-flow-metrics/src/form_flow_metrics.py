"""Pure-stdlib form friction, field load, input optimization, and abandonment risk auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-form-flow-metrics"

# Base effort in seconds by input type
_TYPE_SECONDS: dict[str, float] = {
    "checkbox": 3.0,
    "radio": 4.0,
    "toggle": 3.0,
    "select": 6.0,
    "date": 8.0,
    "email": 6.0,
    "tel": 7.0,
    "url": 9.0,
    "number": 6.0,
    "password": 10.0,
    "text": 8.0,
    "textarea": 18.0,
    "file": 22.0,
    "combobox": 7.0,
}

# Base cognitive friction weight per field type
_TYPE_FRICTION: dict[str, float] = {
    "checkbox": 1.2,
    "radio": 2.0,
    "toggle": 1.0,
    "select": 3.5,
    "date": 4.0,
    "email": 2.5,
    "tel": 4.5,
    "url": 4.0,
    "number": 3.0,
    "password": 6.0,
    "text": 3.5,
    "textarea": 7.0,
    "file": 9.5,
    "combobox": 3.2,
}

_SECTION_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("identity", ("name", "first", "last", "username", "title", "role", "company", "org")),
    ("contact", ("email", "phone", "tel", "mobile", "wechat", "website", "url")),
    ("address", ("address", "street", "city", "state", "province", "zip", "postal", "country")),
    ("billing", ("card", "cvv", "billing", "invoice", "tax", "vat", "iban", "bank", "plan")),
    ("security", ("password", "passcode", "otp", "token", "mfa", "pin")),
    ("preferences", ("newsletter", "notify", "opt_in", "consent", "theme", "language", "locale")),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_form_friction",
        "description": "Score a form schema on cognitive load, required ratio, completion time, and abandonment risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "items": {"type": "object"}},
                "context": {"type": "string", "enum": ["signup", "checkout", "onboarding", "settings", "general"], "default": "general"},
            },
            "required": ["fields"],
        },
    },
    {
        "name": "suggest_input_upgrades",
        "description": "Suggest semantic HTML5 types, inputmode, autocomplete, and better choice controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["fields"],
        },
    },
    {
        "name": "optimize_form_grouping",
        "description": "Group flat fields into balanced semantic sections with effort estimates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fields": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["fields"],
        },
    },
    {
        "name": "compare_form_variants",
        "description": "Compare before and after form designs for friction delta and time saved.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "array", "items": {"type": "object"}},
                "after": {"type": "array", "items": {"type": "object"}},
                "context": {"type": "string", "default": "general"},
            },
            "required": ["before", "after"],
        },
    },
]


def _normalize_fields(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(fields, list) or not fields:
        raise ValueError("fields must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(fields):
        if not isinstance(raw, dict) or "name" not in raw:
            raise ValueError(f"Field at index {idx} must be an object with 'name'")
        out.append(
            {
                "name": str(raw["name"]).strip(),
                "label": str(raw.get("label") or raw["name"]),
                "type": str(raw.get("type", "text")).lower().strip(),
                "required": bool(raw.get("required", False)),
                "group": str(raw.get("group", "")).strip(),
                "autocomplete": str(raw.get("autocomplete", "")).strip(),
                "options_count": int(raw.get("options_count", 0) or 0),
                "has_helper": bool(raw.get("has_helper", False)),
            }
        )
    return out


def _risk_band(score: float) -> str:
    if score < 25:
        return "low"
    if score < 50:
        return "medium"
    if score < 75:
        return "high"
    return "critical"


def score_form_friction(fields: list[dict[str, Any]], context: str = "general") -> dict[str, Any]:
    """Calculate cognitive friction, completion time, and abandonment risk."""
    norm = _normalize_fields(fields)
    context_multiplier = {
        "signup": 1.25,
        "checkout": 1.15,
        "onboarding": 1.10,
        "settings": 0.90,
        "general": 1.0,
    }.get(context, 1.0)

    total_friction = 0.0
    total_seconds = 0.0
    breakdown: list[dict[str, Any]] = []
    required_count = 0
    ungrouped = 0

    for f in norm:
        ftype = f["type"]
        base_f = _TYPE_FRICTION.get(ftype, 3.5)
        base_s = _TYPE_SECONDS.get(ftype, 8.0)
        if f["required"]:
            required_count += 1
            base_f += 1.5
        if f["autocomplete"]:
            base_f *= 0.72
            base_s *= 0.55
        if f["options_count"] > 12 and ftype == "select":
            base_f += 2.5
            base_s += 4.0
        if f["has_helper"]:
            base_f *= 0.90
        if not f["group"]:
            ungrouped += 1
        total_friction += base_f
        total_seconds += base_s
        breakdown.append(
            {
                "name": f["name"],
                "type": ftype,
                "required": f["required"],
                "friction": round(base_f, 2),
                "est_seconds": round(base_s, 1),
            }
        )

    # Grouping penalty when long form is flat
    if len(norm) >= 7 and ungrouped == len(norm):
        total_friction += 8.0

    scaled_score = min(100.0, round(total_friction * context_multiplier, 1))
    req_ratio = round(required_count / len(norm), 2)
    tips: list[str] = []
    if len(norm) > 6 and context == "signup":
        tips.append("Signup forms with >6 fields see sharp drop-off; move optional fields to onboarding.")
    if required_count > 0 and req_ratio > 0.85 and len(norm) >= 5:
        tips.append("Nearly all fields are required; consider making secondary attributes optional.")
    if len(norm) >= 7 and ungrouped == len(norm):
        tips.append("Group fields into logical sections or steps to reduce perceived complexity.")
    if any(f["type"] in {"phone", "tel"} and f["required"] for f in norm):
        tips.append("Required phone number fields noticeably raise abandonment unless SMS auth is mandatory.")

    return {
        "context": context,
        "field_count": len(norm),
        "required_count": required_count,
        "required_ratio": req_ratio,
        "friction_score": scaled_score,
        "abandonment_risk": _risk_band(scaled_score),
        "estimated_seconds": round(total_seconds, 1),
        "recommendations": tips,
        "field_breakdown": breakdown,
    }


def suggest_input_upgrades(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Recommend semantic HTML5 input types, inputmode, autocomplete, and better widgets."""
    norm = _normalize_fields(fields)
    suggestions: list[dict[str, str]] = []

    for f in norm:
        name_low = f["name"].lower()
        ftype = f["type"]
        if ftype == "text":
            if "email" in name_low:
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "email", "autocomplete": "email", "reason": "Triggers email keyboard and built-in validation."})
            elif any(k in name_low for k in ("phone", "tel", "mobile")):
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "tel", "autocomplete": "tel", "reason": "Triggers numeric/telephone keypad on mobile."})
            elif any(k in name_low for k in ("url", "website", "homepage")):
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "url", "autocomplete": "url", "reason": "Provides URL keyboard hints and validation."})
            elif any(k in name_low for k in ("zip", "postal")):
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "text (inputmode=numeric)", "autocomplete": "postal-code", "reason": "Enables numeric entry and browser autofill."})
            elif "password" in name_low:
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "password", "autocomplete": "current-password", "reason": "Masks sensitive input and supports password managers."})
            elif "date" in name_low or "birth" in name_low:
                suggestions.append({"field": f["name"], "current": ftype, "suggested": "date", "autocomplete": "bday" if "birth" in name_low else "", "reason": "Offers native date picker and avoids format errors."})
        elif ftype == "select":
            if 2 <= f["options_count"] <= 4:
                suggestions.append({"field": f["name"], "current": "select", "suggested": "radio", "autocomplete": "", "reason": "2–4 options are faster to scan and pick as visible radio buttons."})
            elif f["options_count"] >= 15:
                suggestions.append({"field": f["name"], "current": "select", "suggested": "combobox", "autocomplete": "", "reason": f"{f['options_count']} options warrant a searchable combobox instead of a long dropdown."})

    return {
        "checked_fields": len(norm),
        "upgrade_count": len(suggestions),
        "suggestions": suggestions,
    }


def optimize_form_grouping(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Assign flat fields into semantic groups with estimated duration per section."""
    norm = _normalize_fields(fields)
    sections: dict[str, list[dict[str, Any]]] = {}

    for f in norm:
        if f["group"]:
            sec = f["group"].lower()
        else:
            name_low = f["name"].lower()
            sec = "details"
            for candidate, keywords in _SECTION_KEYWORDS:
                if any(kw in name_low for kw in keywords):
                    sec = candidate
                    break
        sections.setdefault(sec, []).append(f)

    ordered: list[dict[str, Any]] = []
    for sec_name, items in sections.items():
        est_sec = round(sum(_TYPE_SECONDS.get(i["type"], 8.0) for i in items), 1)
        ordered.append(
            {
                "section": sec_name,
                "field_count": len(items),
                "estimated_seconds": est_sec,
                "fields": [i["name"] for i in items],
            }
        )

    return {
        "section_count": len(ordered),
        "total_fields": len(norm),
        "recommended_steps": max(1, (len(norm) + 4) // 5),
        "sections": ordered,
    }


def compare_form_variants(
    before: list[dict[str, Any]],
    after: list[dict[str, Any]],
    context: str = "general",
) -> dict[str, Any]:
    """Compare baseline and revised form schemas on friction and completion time."""
    s_before = score_form_friction(before, context=context)
    s_after = score_form_friction(after, context=context)
    friction_delta = round(s_after["friction_score"] - s_before["friction_score"], 1)
    time_delta = round(s_after["estimated_seconds"] - s_before["estimated_seconds"], 1)
    field_delta = s_after["field_count"] - s_before["field_count"]
    # Conservative heuristic: every 10 points of friction reduced yields ~3-5% relative completion lift
    est_lift_pct = round(max(-50.0, min(50.0, -friction_delta * 0.4)), 1)
    return {
        "before": {
            "field_count": s_before["field_count"],
            "friction_score": s_before["friction_score"],
            "abandonment_risk": s_before["abandonment_risk"],
            "estimated_seconds": s_before["estimated_seconds"],
        },
        "after": {
            "field_count": s_after["field_count"],
            "friction_score": s_after["friction_score"],
            "abandonment_risk": s_after["abandonment_risk"],
            "estimated_seconds": s_after["estimated_seconds"],
        },
        "delta": {
            "fields": field_delta,
            "friction_score": friction_delta,
            "estimated_seconds": time_delta,
            "projected_completion_lift_pct": est_lift_pct,
        },
        "improved": friction_delta < 0 or (friction_delta == 0 and time_delta < 0),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-form-flow-metrics."""
    args = arguments or {}
    if name == "score_form_friction":
        if "fields" not in args:
            raise ValueError("Missing required argument: fields")
        return score_form_friction(args["fields"], context=str(args.get("context", "general")))
    if name == "suggest_input_upgrades":
        if "fields" not in args:
            raise ValueError("Missing required argument: fields")
        return suggest_input_upgrades(args["fields"])
    if name == "optimize_form_grouping":
        if "fields" not in args:
            raise ValueError("Missing required argument: fields")
        return optimize_form_grouping(args["fields"])
    if name == "compare_form_variants":
        if "before" not in args or "after" not in args:
            raise ValueError("Missing required arguments: before, after")
        return compare_form_variants(args["before"], args["after"], context=str(args.get("context", "general")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Form Friction, Field Count & Abandonment Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
