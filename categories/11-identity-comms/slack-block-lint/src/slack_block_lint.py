"""Pure-stdlib Block-Kit-style rich interactive message card JSON validator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-slack-block-lint"

SUPPORTED_BLOCKS = frozenset({"header", "section", "divider", "context", "actions", "image"})
LIMITS = {
    "header_text": 150,
    "section_text": 3000,
    "field_text": 2000,
    "button_text": 75,
    "alt_text": 2000,
    "action_id": 255,
    "max_fields": 10,
    "max_actions": 5,
    "max_context": 10,
}
_VAGUE_LABELS = frozenset({"click", "click here", "here", "submit", "button", "ok"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_block_message",
        "description": "Validate Block-Kit-style card blocks, character limits, action_ids, and fallback text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "max_blocks": {"type": "integer"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "check_action_ids",
        "description": "Check all interactive elements for missing, duplicate, or over-length action_ids.",
        "inputSchema": {
            "type": "object",
            "properties": {"payload": {"type": "object"}},
            "required": ["payload"],
        },
    },
    {
        "name": "audit_accessibility",
        "description": "Audit fallback text, image alt_text, and button label clarity.",
        "inputSchema": {
            "type": "object",
            "properties": {"payload": {"type": "object"}},
            "required": ["payload"],
        },
    },
    {
        "name": "render_plain_fallback",
        "description": "Generate a clean plain-text notification fallback string from card blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "max_chars": {"type": "integer"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "estimate_card_metrics",
        "description": "Compute block counts, interactive elements, text volume, and limit headroom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "max_blocks": {"type": "integer"},
            },
            "required": ["payload"],
        },
    },
]


def _issue(severity: str, code: str, message: str, path: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"severity": severity, "code": code, "message": message}
    if path is not None:
        out["path"] = path
    return out


def _iter_interactive_elements(blocks: list[Any]) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    for idx, blk in enumerate(blocks):
        if not isinstance(blk, dict):
            continue
        btype = str(blk.get("type", "")).lower()
        if btype == "actions":
            for e_idx, el in enumerate(blk.get("elements", []) or []):
                if isinstance(el, dict):
                    found.append((f"blocks[{idx}].elements[{e_idx}]", el))
        elif btype == "section" and isinstance(blk.get("accessory"), dict):
            acc = blk["accessory"]
            if str(acc.get("type", "")).lower() != "image":
                found.append((f"blocks[{idx}].accessory", acc))
    return found


def check_action_ids(payload: dict[str, Any]) -> dict[str, Any]:
    """Audit interactive card elements for unique, non-empty, valid action_ids."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    blocks = payload.get("blocks", [])
    if not isinstance(blocks, list):
        raise ValueError("payload.blocks must be a list")

    seen: set[str] = set()
    duplicates: list[str] = []
    missing: list[str] = []
    too_long: list[str] = []
    all_ids: list[str] = []

    for path, el in _iter_interactive_elements(blocks):
        aid = el.get("action_id")
        if not isinstance(aid, str) or not aid.strip():
            missing.append(path)
            continue
        clean = aid.strip()
        all_ids.append(clean)
        if len(clean) > LIMITS["action_id"]:
            too_long.append(clean)
        if clean in seen:
            duplicates.append(clean)
        seen.add(clean)

    return {
        "interactive_count": len(all_ids) + len(missing),
        "action_ids": all_ids,
        "duplicate_ids": sorted(set(duplicates)),
        "missing_paths": missing,
        "too_long_ids": too_long,
        "valid": not (duplicates or missing or too_long),
    }


def _check_text_obj(obj: Any, max_len: int, path: str, issues: list[dict[str, Any]], require_plain: bool = False) -> None:
    if not isinstance(obj, dict):
        issues.append(_issue("high", "INVALID_TEXT_OBJECT", "Expected text object", path))
        return
    t_type = str(obj.get("type", "")).lower()
    if t_type not in ("plain_text", "mrkdwn"):
        issues.append(_issue("high", "INVALID_TEXT_TYPE", f"Unsupported text type '{t_type}'", path))
    if require_plain and t_type != "plain_text":
        issues.append(_issue("high", "REQUIRES_PLAIN_TEXT", "This field requires plain_text", path))
    text_val = str(obj.get("text", ""))
    if not text_val.strip():
        issues.append(_issue("medium", "EMPTY_TEXT", "Text value cannot be empty", path))
    elif len(text_val) > max_len:
        issues.append(_issue("high", "TEXT_TOO_LONG", f"Text length {len(text_val)} exceeds {max_len}", path))


def audit_accessibility(payload: dict[str, Any]) -> dict[str, Any]:
    """Audit card fallback text, image alt_text, and button label clarity."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    blocks = payload.get("blocks", []) if isinstance(payload.get("blocks"), list) else []
    issues: list[dict[str, Any]] = []

    fallback = payload.get("text")
    if not isinstance(fallback, str) or not fallback.strip():
        issues.append(_issue("medium", "MISSING_FALLBACK_TEXT", "Include top-level 'text' fallback for notifications/screen readers"))

    for idx, blk in enumerate(blocks):
        if not isinstance(blk, dict):
            continue
        btype = str(blk.get("type", "")).lower()
        if btype == "image" and not str(blk.get("alt_text", "")).strip():
            issues.append(_issue("high", "MISSING_ALT_TEXT", "Image block requires non-empty 'alt_text'", f"blocks[{idx}]"))
        if btype == "section" and isinstance(blk.get("accessory"), dict) and str(blk["accessory"].get("type", "")).lower() == "image":
            if not str(blk["accessory"].get("alt_text", "")).strip():
                issues.append(_issue("high", "MISSING_ALT_TEXT", "Image accessory requires non-empty 'alt_text'", f"blocks[{idx}].accessory"))

    for path, el in _iter_interactive_elements(blocks):
        if str(el.get("type", "")).lower() == "button" and isinstance(el.get("text"), dict):
            lbl = str(el["text"].get("text", "")).strip().lower()
            if lbl in _VAGUE_LABELS:
                issues.append(_issue("low", "VAGUE_BUTTON_LABEL", f"Button label '{lbl}' is vague; use action verb + object", path))

    accessible = not any(i["severity"] in ("critical", "high") for i in issues)
    return {"accessible": accessible, "issue_count": len(issues), "issues": issues}


def validate_block_message(payload: dict[str, Any], max_blocks: int = 50) -> dict[str, Any]:
    """Validate Block-Kit-style interactive message card JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if int(max_blocks) < 1:
        raise ValueError("max_blocks must be >= 1")
    issues: list[dict[str, Any]] = []
    blocks = payload.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        issues.append(_issue("critical", "MISSING_BLOCKS", "payload requires a non-empty 'blocks' array"))
        return {"valid": False, "verdict": "fail", "block_count": 0, "issues": issues}

    if len(blocks) > int(max_blocks):
        issues.append(_issue("high", "TOO_MANY_BLOCKS", f"Block count {len(blocks)} exceeds limit {max_blocks}"))

    for idx, blk in enumerate(blocks):
        path = f"blocks[{idx}]"
        if not isinstance(blk, dict):
            issues.append(_issue("high", "INVALID_BLOCK", "Each block must be an object", path))
            continue
        btype = str(blk.get("type", "")).lower()
        if btype not in SUPPORTED_BLOCKS:
            issues.append(_issue("high", "UNSUPPORTED_BLOCK_TYPE", f"Unsupported block type '{btype}'", path))
            continue
        if btype == "header":
            _check_text_obj(blk.get("text"), LIMITS["header_text"], f"{path}.text", issues, require_plain=True)
        elif btype == "section":
            if "text" in blk:
                _check_text_obj(blk["text"], LIMITS["section_text"], f"{path}.text", issues)
            if "fields" in blk:
                fields = blk["fields"]
                if not isinstance(fields, list):
                    issues.append(_issue("high", "INVALID_FIELDS", "'fields' must be an array", f"{path}.fields"))
                else:
                    if len(fields) > LIMITS["max_fields"]:
                        issues.append(_issue("high", "TOO_MANY_FIELDS", f"Section has {len(fields)} fields (max {LIMITS['max_fields']})", path))
                    for f_idx, f_obj in enumerate(fields):
                        _check_text_obj(f_obj, LIMITS["field_text"], f"{path}.fields[{f_idx}]", issues)
            if "text" not in blk and "fields" not in blk:
                issues.append(_issue("high", "EMPTY_SECTION", "Section block requires 'text' or 'fields'", path))
        elif btype == "image":
            img_url = str(blk.get("image_url", "")).strip()
            parsed = urlparse(img_url)
            if not img_url or parsed.scheme.lower() != "https" or not parsed.netloc:
                issues.append(_issue("high", "INSECURE_IMAGE_URL", "Image block requires HTTPS image_url", path))
            alt = str(blk.get("alt_text", ""))
            if len(alt) > LIMITS["alt_text"]:
                issues.append(_issue("high", "ALT_TEXT_TOO_LONG", f"alt_text exceeds {LIMITS['alt_text']} chars", path))
        elif btype == "actions":
            elems = blk.get("elements", [])
            if not isinstance(elems, list) or not elems:
                issues.append(_issue("high", "EMPTY_ACTIONS", "Actions block requires non-empty 'elements'", path))
            elif len(elems) > LIMITS["max_actions"]:
                issues.append(_issue("high", "TOO_MANY_ACTIONS", f"Actions block has {len(elems)} elements (max {LIMITS['max_actions']})", path))
            else:
                for e_idx, el in enumerate(elems):
                    if isinstance(el, dict) and str(el.get("type", "")).lower() == "button":
                        _check_text_obj(el.get("text"), LIMITS["button_text"], f"{path}.elements[{e_idx}].text", issues, require_plain=True)
        elif btype == "context":
            elems = blk.get("elements", [])
            if not isinstance(elems, list) or len(elems) > LIMITS["max_context"]:
                issues.append(_issue("high", "INVALID_CONTEXT", f"Context elements must be list <= {LIMITS['max_context']}", path))

    aid_res = check_action_ids(payload)
    for dup in aid_res["duplicate_ids"]:
        issues.append(_issue("high", "DUPLICATE_ACTION_ID", f"Duplicate action_id '{dup}'"))
    for mp in aid_res["missing_paths"]:
        issues.append(_issue("medium", "MISSING_ACTION_ID", "Interactive element lacks action_id", mp))
    for tl in aid_res["too_long_ids"]:
        issues.append(_issue("high", "ACTION_ID_TOO_LONG", f"action_id '{tl[:24]}...' exceeds {LIMITS['action_id']} chars"))

    issues.extend(audit_accessibility(payload)["issues"])
    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {"valid": verdict != "fail", "verdict": verdict, "block_count": len(blocks), "issues": issues}


def render_plain_fallback(payload: dict[str, Any], max_chars: int = 300) -> dict[str, Any]:
    """Synthesize a clean plain-text fallback string from card blocks."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    chunks: list[str] = []
    for blk in payload.get("blocks", []) or []:
        if not isinstance(blk, dict):
            continue
        btype = str(blk.get("type", "")).lower()
        if btype in ("header", "section") and isinstance(blk.get("text"), dict):
            txt = str(blk["text"].get("text", "")).strip()
            if txt:
                chunks.append(txt)
        if btype == "section" and isinstance(blk.get("fields"), list):
            for f in blk["fields"]:
                if isinstance(f, dict) and str(f.get("text", "")).strip():
                    chunks.append(str(f["text"]).strip())
        if btype == "image" and str(blk.get("alt_text", "")).strip():
            chunks.append(f"[Image: {blk['alt_text'].strip()}]")
    joined = " | ".join(chunks)
    if len(joined) > int(max_chars):
        joined = joined[: max(0, int(max_chars) - 3)].rstrip() + "..."
    return {"text": joined, "length": len(joined)}


def estimate_card_metrics(payload: dict[str, Any], max_blocks: int = 50) -> dict[str, Any]:
    """Compute block counts, interactive count, text chars, and headroom."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    blocks = payload.get("blocks", []) if isinstance(payload.get("blocks"), list) else []
    type_counts: dict[str, int] = {}
    for blk in blocks:
        if isinstance(blk, dict):
            bt = str(blk.get("type", "unknown")).lower()
            type_counts[bt] = type_counts.get(bt, 0) + 1
    interactive = len(_iter_interactive_elements(blocks))
    raw_bytes = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return {
        "block_count": len(blocks),
        "block_headroom": max(0, int(max_blocks) - len(blocks)),
        "interactive_count": interactive,
        "payload_bytes": raw_bytes,
        "block_types": dict(sorted(type_counts.items())),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_block_message":
            res = validate_block_message(args["payload"], int(args.get("max_blocks", 50)))
        elif tool_name == "check_action_ids":
            res = check_action_ids(args["payload"])
        elif tool_name == "audit_accessibility":
            res = audit_accessibility(args["payload"])
        elif tool_name == "render_plain_fallback":
            res = render_plain_fallback(args["payload"], int(args.get("max_chars", 300)))
        elif tool_name == "estimate_card_metrics":
            res = estimate_card_metrics(args["payload"], int(args.get("max_blocks", 50)))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Interactive block card JSON linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
