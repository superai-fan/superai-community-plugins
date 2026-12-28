"""Offline MCP prompts template library validator and bundle exporter."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-prompt-pack"
_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_DANGEROUS_TAG_RE = re.compile(r"\{\%|\{\#|__\w+__")
_ALLOWED_ROLES = ("user", "assistant")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_prompt_pack",
        "description": "Validate MCP prompt definitions, argument schemas, placeholders, roles, and size caps.",
        "inputSchema": {
            "type": "object",
            "required": ["prompts"],
            "properties": {
                "prompts": {"type": "array", "items": {"type": "object"}},
                "max_prompt_chars": {"type": "integer", "default": 8000},
                "allow_system_role": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "render_prompt_template",
        "description": "Safely render {{var}} placeholders in a prompt template without recursive expansion.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt", "variables"],
            "properties": {
                "prompt": {"type": "object"},
                "variables": {"type": "object"},
                "strict_missing": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "audit_role_alternation",
        "description": "Audit a message list for allowed MCP roles and strict user/assistant alternation.",
        "inputSchema": {
            "type": "object",
            "required": ["messages"],
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "allow_system_role": {"type": "boolean", "default": False},
                "require_user_end": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "export_prompt_bundle",
        "description": "Export a canonicalized MCP prompt library JSON bundle with SHA-256 digest.",
        "inputSchema": {
            "type": "object",
            "required": ["pack_name", "prompts"],
            "properties": {
                "pack_name": {"type": "string"},
                "version": {"type": "string", "default": "1.0.0"},
                "prompts": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _extract_msg_text(msg: dict[str, Any]) -> str:
    if isinstance(msg.get("text"), str):
        return msg["text"]
    content = msg.get("content")
    if isinstance(content, dict) and isinstance(content.get("text"), str):
        return content["text"]
    if isinstance(content, str):
        return content
    return ""


def _check_roles(messages: Any, allow_system: bool, require_user_end: bool) -> dict[str, Any]:
    if not isinstance(messages, list) or not messages:
        return {"valid": False, "issues": ["'messages' must be a non-empty array."], "roles": []}
    allowed = set(_ALLOWED_ROLES) | ({"system"} if allow_system else set())
    issues: list[str] = []
    roles: list[str] = []

    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            issues.append(f"Message {idx} must be an object.")
            continue
        role = str(msg.get("role", "")).strip().lower()
        roles.append(role)
        if role not in allowed:
            issues.append(f"Message {idx} uses disallowed role '{role}'.")
        if role == "system" and idx != 0:
            issues.append(f"Message {idx} places 'system' role after index 0.")
        if idx > 0 and role in _ALLOWED_ROLES and roles[idx - 1] == role:
            issues.append(f"Consecutive '{role}' messages at indices {idx - 1} and {idx}.")

    non_sys = [r for r in roles if r != "system"]
    if non_sys and non_sys[0] != "user":
        issues.append("First non-system message must have role 'user'.")
    if require_user_end and non_sys and non_sys[-1] != "user":
        issues.append("Final message should have role 'user' for prompt completion.")

    return {"valid": len(issues) == 0, "roles": roles, "message_count": len(messages), "issues": issues}


def _validate_single_prompt(prompt: dict[str, Any], max_chars: int, allow_system: bool) -> tuple[list[str], list[str], int]:
    issues: list[str] = []
    warnings: list[str] = []
    name = str(prompt.get("name", "")).strip()
    if not _NAME_RE.match(name):
        issues.append(f"Prompt name '{name}' must match lowercase slug pattern [a-z][a-z0-9_-]{{1,63}}.")

    declared_args: dict[str, bool] = {}
    for idx, arg in enumerate(prompt.get("arguments", [])):
        if not isinstance(arg, dict) or not str(arg.get("name", "")).strip():
            issues.append(f"Prompt '{name}' argument {idx} missing non-empty 'name'.")
            continue
        aname = str(arg["name"]).strip()
        if aname in declared_args:
            issues.append(f"Prompt '{name}' declares duplicate argument '{aname}'.")
        declared_args[aname] = bool(arg.get("required", False))

    messages = prompt.get("messages")
    role_check = _check_roles(messages, allow_system, require_user_end=True)
    for err in role_check["issues"]:
        issues.append(f"Prompt '{name}': {err}")

    used_vars: set[str] = set()
    total_chars = 0
    if isinstance(messages, list):
        for idx, msg in enumerate(messages):
            if not isinstance(msg, dict):
                continue
            txt = _extract_msg_text(msg)
            total_chars += len(txt)
            if not txt.strip():
                issues.append(f"Prompt '{name}' message {idx} has empty text.")
            if _DANGEROUS_TAG_RE.search(txt):
                issues.append(f"Prompt '{name}' message {idx} contains disallowed template control syntax.")
            used_vars.update(_PLACEHOLDER_RE.findall(txt))

    for var in sorted(used_vars - set(declared_args.keys())):
        issues.append(f"Prompt '{name}' references undeclared placeholder '{{{{{var}}}}}'.")
    for arg_name in sorted(set(declared_args.keys()) - used_vars):
        warnings.append(f"Prompt '{name}' declares unused argument '{arg_name}'.")
    if total_chars > max_chars:
        issues.append(f"Prompt '{name}' size {total_chars} chars exceeds max_prompt_chars {max_chars}.")
    return issues, warnings, total_chars


def _tool_validate_prompt_pack(args: dict[str, Any]) -> dict[str, Any]:
    prompts = args.get("prompts")
    if not isinstance(prompts, list) or not prompts:
        raise ValueError("'prompts' must be a non-empty array.")
    max_chars = max(1, int(args.get("max_prompt_chars", 8000)))
    allow_system = bool(args.get("allow_system_role", False))

    issues: list[str] = []
    warnings: list[str] = []
    seen_names: set[str] = set()
    total_chars = 0
    valid_prompts = 0

    for idx, prompt in enumerate(prompts):
        if not isinstance(prompt, dict):
            issues.append(f"Prompt at index {idx} must be an object.")
            continue
        pname = str(prompt.get("name", "")).strip()
        if pname in seen_names:
            issues.append(f"Duplicate prompt name: '{pname}'.")
        seen_names.add(pname)
        p_issues, p_warnings, p_chars = _validate_single_prompt(prompt, max_chars, allow_system)
        total_chars += p_chars
        issues.extend(p_issues)
        warnings.extend(p_warnings)
        if not p_issues:
            valid_prompts += 1

    return {
        "valid": len(issues) == 0,
        "prompt_count": len(prompts),
        "valid_prompt_count": valid_prompts,
        "total_chars": total_chars,
        "issues": issues,
        "warnings": warnings,
    }


def _tool_render_prompt_template(args: dict[str, Any]) -> dict[str, Any]:
    prompt = args.get("prompt")
    variables = args.get("variables")
    strict = bool(args.get("strict_missing", True))
    if not isinstance(prompt, dict) or not isinstance(variables, dict):
        raise ValueError("'prompt' and 'variables' must be JSON objects.")

    required = [
        str(a["name"]).strip()
        for a in prompt.get("arguments", [])
        if isinstance(a, dict) and bool(a.get("required", False)) and str(a.get("name", "")).strip()
    ]
    missing = [req for req in required if req not in variables]
    if missing and strict:
        raise ValueError(f"Missing required template variables: {', '.join(missing)}.")

    def replace_once(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            if strict:
                raise ValueError(f"Unbound template variable: '{key}'.")
            return match.group(0)
        val = variables[key]
        return val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)

    rendered_msgs: list[dict[str, Any]] = []
    for msg in prompt.get("messages", []):
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user")).strip().lower()
        txt = _extract_msg_text(msg)
        # Single-pass regex substitution prevents recursive placeholder expansion
        out_txt = _PLACEHOLDER_RE.sub(replace_once, txt)
        rendered_msgs.append({"role": role, "content": {"type": "text", "text": out_txt}})

    return {
        "name": str(prompt.get("name", "")),
        "message_count": len(rendered_msgs),
        "missing_required": missing,
        "messages": rendered_msgs,
    }


def _tool_audit_role_alternation(args: dict[str, Any]) -> dict[str, Any]:
    return _check_roles(
        args.get("messages"),
        bool(args.get("allow_system_role", False)),
        bool(args.get("require_user_end", True)),
    )


def _tool_export_prompt_bundle(args: dict[str, Any]) -> dict[str, Any]:
    pack_name = str(args.get("pack_name", "")).strip()
    if not pack_name:
        raise ValueError("'pack_name' must be non-empty.")
    version = str(args.get("version", "1.0.0")).strip() or "1.0.0"
    prompts = args.get("prompts")
    validation = _tool_validate_prompt_pack({"prompts": prompts})
    if not validation["valid"]:
        raise ValueError(f"Prompt pack failed validation: {validation['issues'][0]}")

    canonical_prompts: list[dict[str, Any]] = []
    for p in sorted(prompts, key=lambda item: str(item.get("name", ""))):
        canon_msgs = [
            {"role": str(m.get("role", "user")).strip().lower(), "content": {"type": "text", "text": _extract_msg_text(m)}}
            for m in p.get("messages", [])
            if isinstance(m, dict)
        ]
        canon_args = sorted(
            [
                {
                    "name": str(a["name"]).strip(),
                    "description": str(a.get("description", "")).strip(),
                    "required": bool(a.get("required", False)),
                }
                for a in p.get("arguments", [])
                if isinstance(a, dict)
            ],
            key=lambda a: a["name"],
        )
        canonical_prompts.append(
            {
                "name": str(p["name"]).strip(),
                "description": str(p.get("description", "")).strip(),
                "arguments": canon_args,
                "messages": canon_msgs,
            }
        )

    bundle = {"pack_name": pack_name, "version": version, "prompts": canonical_prompts}
    serialized = json.dumps(bundle, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return {
        "pack_name": pack_name,
        "version": version,
        "prompt_count": len(canonical_prompts),
        "bundle_bytes": len(serialized.encode("utf-8")),
        "sha256": digest,
        "bundle": bundle,
    }


_DISPATCH = {
    "validate_prompt_pack": _tool_validate_prompt_pack,
    "render_prompt_template": _tool_render_prompt_template,
    "audit_role_alternation": _tool_audit_role_alternation,
    "export_prompt_bundle": _tool_export_prompt_bundle,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="MCP Prompt Pack Validator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
