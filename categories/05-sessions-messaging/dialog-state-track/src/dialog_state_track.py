"""Pure-stdlib multi-turn slot-filling, confirmation, correction, and dialog state tracker."""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dialog-state-track"

_CONFIRM_RE = re.compile(r"\b(?:yes|confirmed?|looks good|go ahead|correct|approved?|sounds good)\b|确认|好的|没问题|同意|是的", re.IGNORECASE)
_REJECT_RE = re.compile(r"\b(?:no|cancel|never mind|wrong|not right|stop|reject|abort)\b|不对|取消|不是|拒绝|重来", re.IGNORECASE)
_CORRECTION_RE = re.compile(r"\b(?:actually|instead|correction|change .+ to|make it|update .+ to)\b|改成|改为|其实是|更正|换成", re.IGNORECASE)
_KV_RE = re.compile(r"\b([a-z][a-z0-9_]{1,24})\s*[=:]\s*([^\s,;，；]+)", re.IGNORECASE)
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "update_dialog_state",
        "description": "Apply a single turn update (intent, slots, confirmation, rejection, reset) to dialog state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object"},
                "turn": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["turn"],
        },
    },
    {
        "name": "track_conversation_slots",
        "description": "Replay a sequence of conversation turns against a slot schema and track corrections and lineage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "turns": {"type": "array", "items": {"type": "object"}},
                "schema": {"type": "object"},
                "initial_state": {"type": "object"},
            },
            "required": ["turns"],
        },
    },
    {
        "name": "validate_dialog_state",
        "description": "Validate required slots, value types, enums, regex patterns, and confirmation status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object"},
                "schema": {"type": "object"},
            },
            "required": ["state", "schema"],
        },
    },
    {
        "name": "next_clarifying_prompt",
        "description": "Generate the next concise clarifying prompt for missing, invalid, or unconfirmed slots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object"},
                "schema": {"type": "object"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["state", "schema"],
        },
    },
    {
        "name": "summarize_dialog_state",
        "description": "Render a Markdown or JSON completion summary of the current dialog state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object"},
                "schema": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
            },
            "required": ["state"],
        },
    },
]


def _empty_state() -> dict[str, Any]:
    return {
        "intent": None,
        "turn_count": 0,
        "slots": {},
        "slot_meta": {},
        "confirmed": False,
        "status": "collecting",
        "override_count": 0,
        "changes": [],
    }


def _ensure_state(state: dict[str, Any] | None) -> dict[str, Any]:
    if state is None:
        return _empty_state()
    if not isinstance(state, dict):
        raise ValueError("state must be an object")
    out = _empty_state()
    out["intent"] = state.get("intent")
    out["turn_count"] = int(state.get("turn_count", 0))
    out["slots"] = copy.deepcopy(state.get("slots", {}))
    out["slot_meta"] = copy.deepcopy(state.get("slot_meta", {}))
    out["confirmed"] = bool(state.get("confirmed", False))
    out["status"] = str(state.get("status", "collecting"))
    out["override_count"] = int(state.get("override_count", 0))
    out["changes"] = copy.deepcopy(state.get("changes", []))
    return out


def _extract_inline_slots(content: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    extracted: dict[str, Any] = {}
    if not content:
        return extracted
    slot_defs = (schema or {}).get("slots", {}) if isinstance(schema, dict) else {}
    for match in _KV_RE.finditer(content):
        key = match.group(1).lower()
        val = match.group(2).strip().rstrip(".")
        if not slot_defs or key in slot_defs:
            extracted[key] = val
    date_match = _DATE_RE.search(content)
    if date_match and isinstance(slot_defs, dict):
        for s_name, s_def in slot_defs.items():
            if isinstance(s_def, dict) and s_def.get("type") == "date" and s_name not in extracted:
                extracted[s_name] = date_match.group(1)
                break
    return extracted


def _check_slot_value(name: str, value: Any, spec: dict[str, Any]) -> str | None:
    expected_type = spec.get("type")
    if expected_type == "integer":
        try:
            iv = int(value)
        except (TypeError, ValueError):
            return f"slot '{name}' must be an integer"
        if "min" in spec and iv < int(spec["min"]):
            return f"slot '{name}' must be >= {spec['min']}"
        if "max" in spec and iv > int(spec["max"]):
            return f"slot '{name}' must be <= {spec['max']}"
    elif expected_type == "number":
        try:
            fv = float(value)
        except (TypeError, ValueError):
            return f"slot '{name}' must be a number"
        if "min" in spec and fv < float(spec["min"]):
            return f"slot '{name}' must be >= {spec['min']}"
        if "max" in spec and fv > float(spec["max"]):
            return f"slot '{name}' must be <= {spec['max']}"
    elif expected_type == "boolean":
        if not isinstance(value, bool) and str(value).lower() not in ("true", "false", "yes", "no"):
            return f"slot '{name}' must be a boolean"
    elif expected_type == "date":
        try:
            dt.date.fromisoformat(str(value).strip())
        except ValueError:
            return f"slot '{name}' must be YYYY-MM-DD"
    elif expected_type == "string":
        if not isinstance(value, str) or not value.strip():
            return f"slot '{name}' must be a non-empty string"

    if "enum" in spec and isinstance(spec["enum"], list):
        allowed = [str(v).lower() for v in spec["enum"]]
        if str(value).lower() not in allowed:
            return f"slot '{name}' must be one of {spec['enum']}"
    if "pattern" in spec and isinstance(spec["pattern"], str):
        if not re.fullmatch(spec["pattern"], str(value)):
            return f"slot '{name}' does not match required pattern"
    return None


def validate_dialog_state(state: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Validate required slots, constraints, and confirmation readiness against schema."""
    st = _ensure_state(state)
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    required = list(schema.get("required", []))
    slot_defs = schema.get("slots", {}) if isinstance(schema.get("slots"), dict) else {}
    require_confirmation = bool(schema.get("require_confirmation", False))

    missing: list[str] = []
    invalid: list[dict[str, str]] = []
    for req in required:
        if req not in st["slots"] or st["slots"][req] in (None, ""):
            missing.append(req)
    for slot_name, val in st["slots"].items():
        if val in (None, ""):
            continue
        spec = slot_defs.get(slot_name)
        if isinstance(spec, dict):
            err = _check_slot_value(slot_name, val, spec)
            if err:
                invalid.append({"slot": slot_name, "error": err})

    needs_confirm = require_confirmation and not missing and not invalid and not st["confirmed"]
    complete = not missing and not invalid and (not require_confirmation or st["confirmed"])
    filled_req = len(required) - len(missing)
    ratio = round(filled_req / len(required), 3) if required else (1.0 if st["slots"] else 0.0)
    return {
        "valid": not invalid,
        "complete": complete,
        "needs_confirmation": needs_confirm,
        "completion_ratio": ratio,
        "missing_slots": missing,
        "invalid_slots": invalid,
    }


def update_dialog_state(
    state: dict[str, Any] | None,
    turn: dict[str, Any],
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply one conversation turn update (intent, slots, confirmation, correction, reset)."""
    if not isinstance(turn, dict):
        raise ValueError("turn must be an object")
    st = _ensure_state(state)
    if turn.get("reset"):
        st = _empty_state()
    st["turn_count"] += 1
    turn_idx = st["turn_count"]
    content = str(turn.get("content", "")).strip()

    if turn.get("intent"):
        old_intent = st["intent"]
        new_intent = str(turn["intent"]).strip()
        if old_intent != new_intent:
            st["changes"].append({"turn": turn_idx, "field": "intent", "action": "set", "old": old_intent, "new": new_intent})
            st["intent"] = new_intent
            st["confirmed"] = False

    merged_slots: dict[str, Any] = _extract_inline_slots(content, schema)
    explicit_slots = turn.get("slots")
    if isinstance(explicit_slots, dict):
        merged_slots.update(explicit_slots)

    is_correction = bool(turn.get("correction")) or bool(_CORRECTION_RE.search(content))
    for slot_name, raw_val in merged_slots.items():
        if raw_val is None:
            if slot_name in st["slots"]:
                old_val = st["slots"].pop(slot_name)
                st["changes"].append({"turn": turn_idx, "field": slot_name, "action": "clear", "old": old_val, "new": None})
                st["confirmed"] = False
            continue
        if slot_name in st["slots"] and st["slots"][slot_name] != raw_val:
            st["override_count"] += 1
            action = "override" if is_correction else "update"
            st["changes"].append({"turn": turn_idx, "field": slot_name, "action": action, "old": st["slots"][slot_name], "new": raw_val})
            st["confirmed"] = False
        elif slot_name not in st["slots"]:
            st["changes"].append({"turn": turn_idx, "field": slot_name, "action": "fill", "old": None, "new": raw_val})
        st["slots"][slot_name] = raw_val
        st["slot_meta"][slot_name] = {"turn": turn_idx, "corrected": is_correction, "source": str(turn.get("role", "user"))}

    if turn.get("confirmed") is True or (content and _CONFIRM_RE.search(content) and not _REJECT_RE.search(content)):
        st["confirmed"] = True
        st["changes"].append({"turn": turn_idx, "field": "confirmed", "action": "confirm", "old": False, "new": True})
    elif turn.get("confirmed") is False or (content and _REJECT_RE.search(content) and not merged_slots):
        st["confirmed"] = False
        st["status"] = "cancelled" if "cancel" in content.lower() or "取消" in content else "collecting"
        st["changes"].append({"turn": turn_idx, "field": "confirmed", "action": "reject", "old": True, "new": False})

    validation = validate_dialog_state(st, schema) if schema else None
    if st["status"] != "cancelled":
        if validation is not None:
            st["status"] = "completed" if validation["complete"] else ("awaiting_confirmation" if validation["needs_confirmation"] else "collecting")
        else:
            st["status"] = "completed" if st["confirmed"] else "collecting"

    return {"state": st, "validation": validation}


def track_conversation_slots(
    turns: list[dict[str, Any]],
    schema: dict[str, Any] | None = None,
    initial_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Replay a list of turns and emit final tracked state plus validation and audit log."""
    if not isinstance(turns, list) or not turns:
        raise ValueError("turns must be a non-empty list of objects")
    state = _ensure_state(initial_state)
    last_val = None
    for turn in turns:
        res = update_dialog_state(state, turn, schema=schema)
        state = res["state"]
        last_val = res["validation"]
    return {
        "state": state,
        "validation": last_val,
        "change_count": len(state["changes"]),
        "override_count": state["override_count"],
    }


def next_clarifying_prompt(
    state: dict[str, Any],
    schema: dict[str, Any],
    language: str = "en",
) -> dict[str, Any]:
    """Produce the next concise clarifying question for missing, invalid, or unconfirmed slots."""
    if language not in ("en", "zh"):
        raise ValueError("language must be 'en' or 'zh'")
    val = validate_dialog_state(state, schema)
    slot_defs = schema.get("slots", {}) if isinstance(schema.get("slots"), dict) else {}

    if val["invalid_slots"]:
        first = val["invalid_slots"][0]
        sname = first["slot"]
        spec = slot_defs.get(sname, {})
        if language == "zh":
            prompt = f"您提供的「{sname}」格式有误（{first['error']}），请重新确认。"
        else:
            prompt = f"The value for '{sname}' is invalid ({first['error']}). Could you provide a valid {spec.get('type', 'value')}?"
        return {"action": "clarify_invalid", "target_slot": sname, "prompt": prompt, "complete": False}

    if val["missing_slots"]:
        sname = val["missing_slots"][0]
        spec = slot_defs.get(sname, {})
        hint = spec.get("prompt") or spec.get("description") or ""
        if language == "zh":
            prompt = hint or f"请问「{sname}」的具体值是什么？"
        else:
            enum_hint = f" (options: {', '.join(str(x) for x in spec['enum'])})" if isinstance(spec.get("enum"), list) else ""
            prompt = hint or f"Could you please provide '{sname}'{enum_hint}?"
        return {"action": "request_slot", "target_slot": sname, "prompt": prompt, "complete": False}

    if val["needs_confirmation"]:
        summary = ", ".join(f"{k}={v}" for k, v in state.get("slots", {}).items())
        prompt = f"请确认以上信息是否正确：{summary}？" if language == "zh" else f"Please confirm these details: {summary}. Is everything correct?"
        return {"action": "confirm_all", "target_slot": None, "prompt": prompt, "complete": False}

    return {
        "action": "complete",
        "target_slot": None,
        "prompt": "所有必填信息已确认完成。" if language == "zh" else "All required slots are filled and confirmed.",
        "complete": True,
    }


def summarize_dialog_state(
    state: dict[str, Any],
    schema: dict[str, Any] | None = None,
    fmt: str = "markdown",
) -> dict[str, Any]:
    """Render a completion summary of tracked dialog state as Markdown or JSON."""
    st = _ensure_state(state)
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    val = validate_dialog_state(st, schema) if schema else None
    if fmt == "json":
        obj = {"state": st, "validation": val}
        return {"format": "json", "rendered": json.dumps(obj, ensure_ascii=False, indent=2)}

    lines = [
        f"# Dialog State Summary — {st['intent'] or 'unspecified'}",
        f"- **Status**: `{st['status']}` | **Turns**: {st['turn_count']} | **Confirmed**: {st['confirmed']} | **Overrides**: {st['override_count']}",
    ]
    if val:
        lines.append(f"- **Completion**: {round(val['completion_ratio'] * 100)}% | **Missing**: {', '.join(val['missing_slots']) or 'none'}")
    lines.append("")
    lines.append("## Slots")
    if not st["slots"]:
        lines.append("- _No slots filled._")
    else:
        for k, v in st["slots"].items():
            lines.append(f"- **{k}**: `{v}`")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "update_dialog_state":
            result = update_dialog_state(payload.get("state"), payload["turn"], payload.get("schema"))
        elif name == "track_conversation_slots":
            result = track_conversation_slots(payload["turns"], payload.get("schema"), payload.get("initial_state"))
        elif name == "validate_dialog_state":
            result = validate_dialog_state(payload["state"], payload["schema"])
        elif name == "next_clarifying_prompt":
            result = next_clarifying_prompt(payload["state"], payload["schema"], str(payload.get("language", "en")))
        elif name == "summarize_dialog_state":
            result = summarize_dialog_state(payload["state"], payload.get("schema"), str(payload.get("fmt", "markdown")))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-turn dialog state tracker")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
