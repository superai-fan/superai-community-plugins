"""Pure-Python deterministic interactive fiction & branching story engine."""

from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-text-adventure-eng"

SAMPLE_STORY: dict[str, Any] = {
    "title": "Clockwork Conservatory",
    "start_room": "atrium",
    "rooms": {
        "atrium": {
            "name": "Glass Atrium",
            "description": "Sunbeams filter through brass ribs. A locked gate faces north; a workbench sits east.",
            "choices": [
                {
                    "id": "go_workbench",
                    "label": "Inspect the east workbench",
                    "target": "workbench",
                },
                {
                    "id": "unlock_gate",
                    "label": "Unlock the northern conservatory gate",
                    "target": "garden",
                    "requires_items": ["brass_key"],
                    "set_flags": {"gate_open": True},
                    "consume_items": ["brass_key"],
                    "message": "The brass key turns smoothly and the iron gate swings open.",
                },
                {
                    "id": "enter_open_gate",
                    "label": "Walk through the open gate",
                    "target": "garden",
                    "requires_flags": {"gate_open": True},
                },
            ],
        },
        "workbench": {
            "name": "Botanist's Workbench",
            "description": "Gears, soil vials, and a folded diagram cover the oak bench.",
            "choices": [
                {
                    "id": "take_key",
                    "label": "Take the brass key under the diagram",
                    "target": "workbench",
                    "requires_missing_items": ["brass_key"],
                    "requires_not_flags": {"gate_open": True},
                    "add_items": ["brass_key"],
                    "set_flags": {"found_key": True},
                    "message": "You pocket the warm brass key.",
                },
                {
                    "id": "read_note",
                    "label": "Read the folded diagram",
                    "target": "workbench",
                    "set_flags": {"read_diagram": True},
                    "message": "It hints that the greenhouse chime responds to humming gears.",
                },
                {
                    "id": "back_atrium",
                    "label": "Return to the glass atrium",
                    "target": "atrium",
                },
            ],
        },
        "garden": {
            "name": "Sunlit Clockwork Garden",
            "description": "Mechanical vines spiral around a crystal sundial. You found the sanctuary!",
            "ending": True,
            "choices": [
                {
                    "id": "ring_chime",
                    "label": "Ring the crystal sundial chime",
                    "target": "garden",
                    "requires_flags": {"read_diagram": True},
                    "set_flags": {"secret_ending": True},
                    "message": "A crystalline melody wakes every brass butterfly in the dome!",
                },
                {
                    "id": "return_atrium",
                    "label": "Step back into the atrium",
                    "target": "atrium",
                },
            ],
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "start_story",
        "description": "Initialize a deterministic text adventure session from the built-in sample or a custom blueprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "story": {"type": "object", "description": "Optional custom story blueprint JSON."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "step_story",
        "description": "Execute a choice transition on the current story state, checking item and flag prerequisites.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {"type": "object", "description": "Current session state object."},
                "choice_id": {"type": "string", "description": "ID of the choice to take."},
                "story": {"type": "object", "description": "Optional custom story blueprint JSON."},
            },
            "required": ["state", "choice_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "load_snapshot",
        "description": "Restore and verify a JSON snapshot string produced by start_story or step_story.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot": {"type": "string", "description": "JSON snapshot string."},
                "story": {"type": "object", "description": "Optional custom story blueprint JSON."},
            },
            "required": ["snapshot"],
            "additionalProperties": False,
        },
    },
    {
        "name": "validate_story",
        "description": "Validate room references, reachability, dead-ends, and choice uniqueness of a story blueprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "story": {"type": "object", "description": "Story blueprint to validate (defaults to built-in sample)."},
            },
            "additionalProperties": False,
        },
    },
]


def _resolve_story(story: dict[str, Any] | None) -> dict[str, Any]:
    if story is None:
        return SAMPLE_STORY
    if not isinstance(story, dict):
        raise ValueError("story must be an object")
    if "rooms" not in story or not isinstance(story["rooms"], dict) or not story["rooms"]:
        raise ValueError("story.rooms must be a non-empty object")
    if "start_room" not in story or story["start_room"] not in story["rooms"]:
        raise ValueError("story.start_room must exist in story.rooms")
    return story


def _state_checksum(state: dict[str, Any]) -> str:
    canonical = json.dumps(state, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _make_snapshot(state: dict[str, Any]) -> str:
    payload = {"state": state, "checksum": _state_checksum(state)}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _choice_available(choice: dict[str, Any], state: dict[str, Any]) -> bool:
    inventory = set(state.get("inventory", []))
    flags = dict(state.get("flags", {}))

    for item in choice.get("requires_items", []):
        if item not in inventory:
            return False
    for item in choice.get("requires_missing_items", []):
        if item in inventory:
            return False
    for key, expected in choice.get("requires_flags", {}).items():
        if flags.get(key) != expected:
            return False
    for key, forbidden in choice.get("requires_not_flags", {}).items():
        if flags.get(key) == forbidden:
            return False
    return True


def _render_view(story: dict[str, Any], state: dict[str, Any], message: str = "") -> dict[str, Any]:
    room_id = state["room"]
    room = story["rooms"][room_id]
    choices = [
        {"id": c["id"], "label": c["label"], "target": c["target"]}
        for c in room.get("choices", [])
        if _choice_available(c, state)
    ]
    return {
        "title": story.get("title", "Untitled Story"),
        "room_id": room_id,
        "room_name": room.get("name", room_id),
        "description": room.get("description", ""),
        "ending": bool(room.get("ending", False)),
        "message": message,
        "available_choices": choices,
        "state": state,
        "snapshot": _make_snapshot(state),
    }


def start_story(story: dict[str, Any] | None = None) -> dict[str, Any]:
    resolved = _resolve_story(story)
    state: dict[str, Any] = {
        "room": resolved["start_room"],
        "inventory": [],
        "flags": {},
        "turn": 0,
        "history": [resolved["start_room"]],
    }
    return _render_view(resolved, state, message="Adventure started.")


def step_story(
    state: dict[str, Any],
    choice_id: str,
    story: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(state, dict):
        raise ValueError("state must be an object")
    if not isinstance(choice_id, str) or not choice_id.strip():
        raise ValueError("choice_id must be a non-empty string")
    resolved = _resolve_story(story)
    room_id = state.get("room")
    if room_id not in resolved["rooms"]:
        raise ValueError(f"Unknown current room: {room_id!r}")

    room = resolved["rooms"][room_id]
    matched = None
    for choice in room.get("choices", []):
        if choice.get("id") == choice_id:
            matched = choice
            break
    if matched is None:
        raise ValueError(f"Choice {choice_id!r} does not exist in room {room_id!r}")
    if not _choice_available(matched, state):
        raise ValueError(f"Choice {choice_id!r} conditions are not satisfied")

    target = matched.get("target")
    if target not in resolved["rooms"]:
        raise ValueError(f"Choice {choice_id!r} points to missing room {target!r}")

    inventory = list(state.get("inventory", []))
    for item in matched.get("consume_items", []):
        if item in inventory:
            inventory.remove(item)
    for item in matched.get("add_items", []):
        if item not in inventory:
            inventory.append(item)

    flags = dict(state.get("flags", {}))
    for k, v in matched.get("set_flags", {}).items():
        flags[str(k)] = v

    history = list(state.get("history", [])) + [target]
    new_state: dict[str, Any] = {
        "room": target,
        "inventory": sorted(inventory),
        "flags": flags,
        "turn": int(state.get("turn", 0)) + 1,
        "history": history,
    }
    msg = str(matched.get("message", f"Moved to {resolved['rooms'][target].get('name', target)}."))
    return _render_view(resolved, new_state, message=msg)


def load_snapshot(snapshot: str, story: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(snapshot, str) or not snapshot.strip():
        raise ValueError("snapshot must be a non-empty JSON string")
    try:
        payload = json.loads(snapshot)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid snapshot JSON: {exc}") from exc

    if not isinstance(payload, dict) or "state" not in payload or "checksum" not in payload:
        raise ValueError("snapshot must contain 'state' and 'checksum' fields")
    state = payload["state"]
    if not isinstance(state, dict):
        raise ValueError("snapshot.state must be an object")
    if _state_checksum(state) != payload["checksum"]:
        raise ValueError("snapshot checksum mismatch")

    resolved = _resolve_story(story)
    if state.get("room") not in resolved["rooms"]:
        raise ValueError(f"snapshot room {state.get('room')!r} does not exist in story")
    return _render_view(resolved, state, message="Snapshot restored.")


def validate_story(story: dict[str, Any] | None = None) -> dict[str, Any]:
    resolved = _resolve_story(story)
    rooms: dict[str, Any] = resolved["rooms"]
    errors: list[str] = []
    warnings: list[str] = []
    adj: dict[str, list[str]] = {rid: [] for rid in rooms}

    for rid, room in rooms.items():
        if not isinstance(room, dict):
            errors.append(f"Room {rid!r} must be an object")
            continue
        choices = room.get("choices", [])
        if not isinstance(choices, list):
            errors.append(f"Room {rid!r} choices must be a list")
            continue
        seen_ids: set[str] = set()
        if not choices and not room.get("ending"):
            warnings.append(f"Room {rid!r} is a non-ending dead-end")
        for c in choices:
            cid = c.get("id")
            if not isinstance(cid, str) or not cid:
                errors.append(f"Room {rid!r} has a choice without valid id")
                continue
            if cid in seen_ids:
                errors.append(f"Room {rid!r} has duplicate choice id {cid!r}")
            seen_ids.add(cid)
            target = c.get("target")
            if target not in rooms:
                errors.append(f"Room {rid!r} choice {cid!r} targets missing room {target!r}")
            else:
                adj[rid].append(target)

    # BFS reachability from start_room
    visited: set[str] = set()
    queue: deque[str] = deque([resolved["start_room"]])
    while queue:
        cur = queue.popleft()
        if cur in visited:
            continue
        visited.add(cur)
        for nxt in adj.get(cur, []):
            if nxt not in visited:
                queue.append(nxt)

    unreachable = sorted(set(rooms.keys()) - visited)
    for rid in unreachable:
        warnings.append(f"Room {rid!r} is unreachable from start_room")

    return {
        "valid": len(errors) == 0,
        "room_count": len(rooms),
        "reachable_count": len(visited),
        "unreachable_rooms": unreachable,
        "errors": errors,
        "warnings": warnings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "start_story":
            return {"ok": True, "result": start_story(args.get("story"))}
        if tool_name == "step_story":
            return {
                "ok": True,
                "result": step_story(args["state"], args["choice_id"], args.get("story")),
            }
        if tool_name == "load_snapshot":
            return {"ok": True, "result": load_snapshot(args["snapshot"], args.get("story"))}
        if tool_name == "validate_story":
            return {"ok": True, "result": validate_story(args.get("story"))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Text Adventure Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
