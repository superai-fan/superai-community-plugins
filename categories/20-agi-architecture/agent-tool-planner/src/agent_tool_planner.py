"""Agent tool-call planner and preflight validator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-agent-tool-planner"
RISK_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
TOKEN_RE = re.compile(r"[a-zA-Z0-9_\u4e00-\u9fff]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_tool_calls",
        "description": "Match a goal and planned steps to tool schemas, validate arguments, estimate cost and risk, build a rollback plan, and emit a ReAct plan trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "tools": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                            "inputSchema": {"type": "object"},
                            "estimated_cost": {"type": "number", "minimum": 0},
                            "risk_level": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                            "mutating": {"type": "boolean"},
                            "rollback_tool": {"type": "string"},
                        },
                        "required": ["name", "inputSchema"],
                    },
                },
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "intent": {"type": "string"},
                            "tool": {"type": "string"},
                            "arguments": {"type": "object"},
                        },
                    },
                },
                "budget_limit": {"type": "number", "minimum": 0},
            },
            "required": ["goal", "tools"],
        },
    },
    {
        "name": "validate_tool_call",
        "description": "Preflight validate a single tool call against a JSON Schema definition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "string"},
                "arguments": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["tool", "arguments", "schema"],
        },
    },
    {
        "name": "build_rollback_plan",
        "description": "Build a reverse-order compensating rollback plan for planned mutating tool calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "planned_steps": {"type": "array", "items": {"type": "object"}},
                "tools": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["planned_steps"],
        },
    },
]


def _tokenize(text: str) -> set[str]:
    return {t.lower() for t in TOKEN_RE.findall(text) if len(t) > 1}


def _validate_value_type(value: Any, expected_type: str) -> bool:
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "null":
        return value is None
    return True


def _validate_args_against_schema(
    arguments: dict[str, Any],
    schema: dict[str, Any],
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(arguments, dict):
        return ["arguments must be a JSON object"], warnings
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []

    for req_key in required:
        if req_key not in arguments or arguments[req_key] is None:
            errors.append(f"missing required argument '{req_key}'")

    for key, val in arguments.items():
        if props and key not in props:
            if schema.get("additionalProperties") is False:
                errors.append(f"disallowed extra argument '{key}'")
            else:
                warnings.append(f"undeclared argument '{key}'")
            continue
        spec = props.get(key)
        if not isinstance(spec, dict):
            continue
        expected = spec.get("type")
        if expected:
            allowed = expected if isinstance(expected, list) else [expected]
            if not any(_validate_value_type(val, t) for t in allowed):
                errors.append(f"argument '{key}' expected type {expected}")
                continue
        if "enum" in spec and val not in spec["enum"]:
            errors.append(f"argument '{key}' value {val!r} not in enum {spec['enum']}")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"argument '{key}' below minimum {spec['minimum']}")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"argument '{key}' above maximum {spec['maximum']}")
        if isinstance(val, str) and "minLength" in spec and len(val) < spec["minLength"]:
            errors.append(f"argument '{key}' shorter than minLength {spec['minLength']}")
    return errors, warnings


def _infer_risk(tool_def: dict[str, Any]) -> str:
    explicit = str(tool_def.get("risk_level", "")).lower()
    if explicit in RISK_RANK:
        return explicit
    name_desc = f"{tool_def.get('name', '')} {tool_def.get('description', '')}".lower()
    if any(k in name_desc for k in ("delete", "drop", "destroy", "wipe", "terminate")):
        return "high"
    if tool_def.get("mutating") or any(k in name_desc for k in ("write", "update", "create", "deploy", "send")):
        return "medium"
    return "low"


def _match_best_tool(intent: str, tool_map: dict[str, dict[str, Any]]) -> tuple[str | None, float]:
    intent_tokens = _tokenize(intent)
    best_name: str | None = None
    best_score = 0.0
    for name, tdef in tool_map.items():
        haystack = f"{name.replace('_', ' ').replace('-', ' ')} {tdef.get('description', '')}"
        tool_tokens = _tokenize(haystack)
        if not intent_tokens or not tool_tokens:
            continue
        overlap = len(intent_tokens & tool_tokens)
        score = overlap / max(len(intent_tokens), 1)
        if score > best_score:
            best_score = score
            best_name = name
    return best_name, round(best_score, 3)


def _build_rollback_impl(
    planned_steps: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    tool_map = {str(t["name"]): t for t in (tools or []) if isinstance(t, dict) and t.get("name")}
    rollback_actions: list[dict[str, Any]] = []
    for step in reversed(planned_steps):
        tname = str(step.get("tool", ""))
        tdef = tool_map.get(tname, {})
        mutating = bool(step.get("mutating", tdef.get("mutating", False)))
        risk = str(step.get("risk_level", _infer_risk(tdef)))
        if not mutating and risk == "low":
            continue
        rb_tool = step.get("rollback_tool") or tdef.get("rollback_tool")
        if rb_tool:
            action = f"invoke {rb_tool}"
            automated = True
        else:
            action = f"manual revert of '{tname}' (step {step.get('step', '?')})"
            automated = False
        rollback_actions.append({
            "reverts_step": step.get("step"),
            "original_tool": tname,
            "rollback_tool": rb_tool,
            "automated": automated,
            "action": action,
        })
    return {
        "rollback_needed": bool(rollback_actions),
        "step_count": len(rollback_actions),
        "fully_automated": all(a["automated"] for a in rollback_actions),
        "actions": rollback_actions,
    }


def _plan_tool_calls_impl(args: dict[str, Any]) -> dict[str, Any]:
    goal = str(args.get("goal", "")).strip()
    if not goal:
        raise ValueError("goal must be a non-empty string")
    tools = args.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    budget_limit = args.get("budget_limit")

    tool_map: dict[str, dict[str, Any]] = {}
    for t in tools:
        if not isinstance(t, dict) or not t.get("name"):
            raise ValueError("each tool requires a non-empty 'name'")
        tool_map[str(t["name"])] = t

    raw_steps = args.get("steps")
    if not raw_steps:
        raw_steps = [{"intent": goal, "arguments": {}}]

    planned: list[dict[str, Any]] = []
    react_lines: list[str] = [f"Goal: {goal}"]
    total_cost = 0.0
    max_risk = "low"
    all_valid = True

    for idx, step in enumerate(raw_steps, start=1):
        intent = str(step.get("intent") or goal)
        explicit_tool = step.get("tool")
        call_args = step.get("arguments") if isinstance(step.get("arguments"), dict) else {}
        if explicit_tool:
            chosen = str(explicit_tool)
            match_score = 1.0 if chosen in tool_map else 0.0
        else:
            chosen, match_score = _match_best_tool(intent, tool_map)

        if not chosen or chosen not in tool_map:
            all_valid = False
            planned.append({
                "step": idx,
                "intent": intent,
                "tool": chosen,
                "match_score": match_score,
                "valid": False,
                "errors": [f"no matching tool registered for '{chosen or intent}'"],
                "warnings": [],
                "estimated_cost": 0.0,
                "risk_level": "low",
                "mutating": False,
            })
            react_lines.append(f"Thought {idx}: No registered tool matched '{intent}'.")
            continue

        tdef = tool_map[chosen]
        schema = tdef.get("inputSchema") if isinstance(tdef.get("inputSchema"), dict) else {}
        errs, warns = _validate_args_against_schema(call_args, schema)
        step_cost = float(tdef.get("estimated_cost", 1.0))
        risk = _infer_risk(tdef)
        mutating = bool(tdef.get("mutating", risk in ("medium", "high", "critical")))
        total_cost += step_cost
        if RISK_RANK[risk] > RISK_RANK[max_risk]:
            max_risk = risk
        step_ok = not errs
        if not step_ok:
            all_valid = False

        planned.append({
            "step": idx,
            "intent": intent,
            "tool": chosen,
            "match_score": match_score,
            "arguments": call_args,
            "valid": step_ok,
            "errors": errs,
            "warnings": warns,
            "estimated_cost": round(step_cost, 3),
            "risk_level": risk,
            "mutating": mutating,
            "rollback_tool": tdef.get("rollback_tool"),
        })
        react_lines.append(f"Thought {idx}: To satisfy '{intent}', call '{chosen}' (risk={risk}, cost={step_cost:g}).")
        react_lines.append(f"Action {idx}: {chosen}")
        react_lines.append(f"Action Input {idx}: {json.dumps(call_args, ensure_ascii=False)}")
        react_lines.append(
            f"Preflight {idx}: {'PASS' if step_ok else 'FAIL — ' + '; '.join(errs)}"
        )

    over_budget = budget_limit is not None and total_cost > float(budget_limit)
    if over_budget:
        all_valid = False
    rollback = _build_rollback_impl(planned, tools)
    return {
        "goal": goal,
        "preflight_ok": all_valid,
        "requires_approval": max_risk in ("high", "critical"),
        "max_risk_level": max_risk,
        "total_estimated_cost": round(total_cost, 3),
        "budget_limit": budget_limit,
        "over_budget": over_budget,
        "planned_steps": planned,
        "rollback_plan": rollback,
        "react_trace": "\n".join(react_lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for agent-tool-planner."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "plan_tool_calls":
            return {"ok": True, "result": _plan_tool_calls_impl(args)}
        if tool_name == "validate_tool_call":
            schema = args.get("schema")
            if not isinstance(schema, dict):
                raise ValueError("schema must be an object")
            errs, warns = _validate_args_against_schema(args.get("arguments", {}), schema)
            return {
                "ok": True,
                "result": {
                    "tool": str(args.get("tool", "")),
                    "valid": not errs,
                    "errors": errs,
                    "warnings": warns,
                },
            }
        if tool_name == "build_rollback_plan":
            return {
                "ok": True,
                "result": _build_rollback_impl(args.get("planned_steps", []), args.get("tools")),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent Tool Planner MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool")
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
