"""Offline gRPC and Protobuf API design-review toolkit."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-grpc-api-skill"

_SNAKE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_PASCAL_RE = re.compile(r"^[A-Z][A-Za-z0-9]*$")
_VALID_RPC_KINDS = {"unary", "server_stream", "client_stream", "bidi_stream"}
_COMPAT_WIRE_GROUPS = {
    "int32": "varint",
    "int64": "varint",
    "uint32": "varint",
    "uint64": "varint",
    "bool": "varint",
    "sint32": "zigzag",
    "sint64": "zigzag",
    "fixed32": "i32",
    "sfixed32": "i32",
    "float": "i32",
    "fixed64": "i64",
    "sfixed64": "i64",
    "double": "i64",
    "string": "len",
    "bytes": "len",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_proto_messages",
        "description": "Lint Protobuf message/enum specs for tag collisions, reserved hygiene, and naming.",
        "input_schema": {
            "type": "object",
            "properties": {
                "messages": {"type": "array", "items": {"type": "object"}},
                "enums": {"type": "array", "items": {"type": "object"}},
            },
            "required": [],
        },
    },
    {
        "name": "diff_proto_compat",
        "description": "Evaluate wire backward compatibility between old and new Protobuf message fields.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message_name": {"type": "string"},
                "old_fields": {"type": "array", "items": {"type": "object"}},
                "new_fields": {"type": "array", "items": {"type": "object"}},
                "reserved_numbers": {"type": "array", "items": {"type": "integer"}},
                "reserved_names": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["message_name", "old_fields", "new_fields"],
        },
    },
    {
        "name": "audit_grpc_services",
        "description": "Audit gRPC RPC definitions for deadlines, streaming errors, and pagination.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rpcs": {"type": "array", "items": {"type": "object"}},
                "max_deadline_ms": {"type": "integer"},
            },
            "required": ["rpcs"],
        },
    },
    {
        "name": "generate_proto_checklist",
        "description": "Generate a tailored Protobuf/gRPC design-review checklist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "has_streaming": {"type": "boolean"},
                "has_list_rpcs": {"type": "boolean"},
                "public_api": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "render_grpc_review",
        "description": "Render a Markdown gRPC/Protobuf API design-review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "messages": {"type": "array", "items": {"type": "object"}},
                "enums": {"type": "array", "items": {"type": "object"}},
                "compat_diff": {"type": "object"},
                "rpcs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["service_name"],
        },
    },
]


def _lint_proto_messages(args: dict[str, Any]) -> dict[str, Any]:
    messages = args.get("messages", [])
    enums = args.get("enums", [])
    if not isinstance(messages, list) or not isinstance(enums, list):
        raise ValueError("messages and enums must be lists")

    blockers: list[str] = []
    warnings: list[str] = []

    for msg in messages:
        if not isinstance(msg, dict) or not msg.get("name"):
            raise ValueError("each message requires a name")
        mname = str(msg["name"]).strip()
        if not _PASCAL_RE.match(mname):
            warnings.append(f"Message '{mname}' should use PascalCase.")
        fields = msg.get("fields", [])
        res_nums = {int(n) for n in msg.get("reserved_numbers", [])}
        res_names = {str(s).strip() for s in msg.get("reserved_names", [])}
        seen_nums: set[int] = set()
        seen_names: set[str] = set()
        for f in fields:
            num = int(f.get("number", 0))
            fname = str(f.get("name", "")).strip()
            if num < 1 or num > 536870911 or (19000 <= num <= 19999):
                blockers.append(f"Message '{mname}.{fname}' uses invalid/internal field number {num}.")
            if num in seen_nums:
                blockers.append(f"Message '{mname}' duplicates field number {num}.")
            seen_nums.add(num)
            if num in res_nums:
                blockers.append(f"Message '{mname}.{fname}' reuses reserved field number {num}.")
            if fname in seen_names:
                blockers.append(f"Message '{mname}' duplicates field name '{fname}'.")
            seen_names.add(fname)
            if fname in res_names:
                blockers.append(f"Message '{mname}.{fname}' reuses reserved field name '{fname}'.")
            if fname and not _SNAKE_RE.match(fname):
                warnings.append(f"Field '{mname}.{fname}' should use lower_snake_case.")

    for en in enums:
        if not isinstance(en, dict) or not en.get("name"):
            raise ValueError("each enum requires a name")
        ename = str(en["name"]).strip()
        vals = en.get("values", [])
        zero_entries = [v for v in vals if int(v.get("number", -1)) == 0]
        if not zero_entries:
            blockers.append(f"Enum '{ename}' is missing a zero default value.")
        else:
            zname = str(zero_entries[0].get("name", "")).upper()
            if not zname.endswith("_UNSPECIFIED"):
                warnings.append(f"Enum '{ename}' zero entry '{zname}' should end with _UNSPECIFIED.")
        seen_ev: set[int] = set()
        for v in vals:
            vnum = int(v.get("number", -1))
            if vnum in seen_ev:
                warnings.append(f"Enum '{ename}' aliases numeric value {vnum} (verify allow_alias intent).")
            seen_ev.add(vnum)

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "messages_checked": len(messages),
        "enums_checked": len(enums),
        "blockers": blockers,
        "warnings": warnings,
    }


def _diff_proto_compat(args: dict[str, Any]) -> dict[str, Any]:
    mname = str(args.get("message_name", "")).strip()
    old_fields = args.get("old_fields")
    new_fields = args.get("new_fields")
    if not mname or not isinstance(old_fields, list) or not isinstance(new_fields, list):
        raise ValueError("message_name, old_fields, and new_fields are required")

    res_nums = {int(n) for n in args.get("reserved_numbers", [])}
    res_names = {str(s).strip() for s in args.get("reserved_names", [])}

    old_by_num = {int(f["number"]): f for f in old_fields}
    new_by_num = {int(f["number"]): f for f in new_fields}
    breaking: list[str] = []
    warnings: list[str] = []

    for num, old_f in old_by_num.items():
        oname = str(old_f["name"]).strip()
        otype = str(old_f["type"]).strip().lower()
        if num not in new_by_num:
            if num not in res_nums or oname not in res_names:
                breaking.append(f"{mname}: removed field '{oname}' (#{num}) must reserve both number and name.")
            continue
        new_f = new_by_num[num]
        nname = str(new_f["name"]).strip()
        ntype = str(new_f["type"]).strip().lower()
        if oname != nname:
            warnings.append(f"{mname} #{num}: renamed '{oname}' -> '{nname}' (breaks JSON/textproto consumers).")
        if otype != ntype:
            ogroup = _COMPAT_WIRE_GROUPS.get(otype)
            ngroup = _COMPAT_WIRE_GROUPS.get(ntype)
            if ogroup is None or ogroup != ngroup:
                breaking.append(f"{mname} #{num}: incompatible wire type change '{otype}' -> '{ntype}'.")
            else:
                warnings.append(f"{mname} #{num}: same wire family change '{otype}' -> '{ntype}'; check sign/width semantics.")

    old_names = {str(f["name"]).strip(): int(f["number"]) for f in old_fields}
    for num, new_f in new_by_num.items():
        nname = str(new_f["name"]).strip()
        if num in res_nums:
            breaking.append(f"{mname}: new field '{nname}' uses reserved number #{num}.")
        if nname in res_names:
            breaking.append(f"{mname}: new field '{nname}' uses reserved name.")
        if nname in old_names and old_names[nname] != num:
            breaking.append(f"{mname}: field '{nname}' changed tag #{old_names[nname]} -> #{num}.")

    status = "BLOCKED" if breaking else ("CONDITIONAL" if warnings else "READY")
    return {
        "message_name": mname,
        "status": status,
        "breaking_changes": breaking,
        "warnings": warnings,
        "backward_compatible": len(breaking) == 0,
    }


def _audit_grpc_services(args: dict[str, Any]) -> dict[str, Any]:
    rpcs = args.get("rpcs")
    if not isinstance(rpcs, list) or not rpcs:
        raise ValueError("rpcs must be a non-empty list")
    max_deadline = int(args.get("max_deadline_ms", 30000))

    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for rpc in rpcs:
        if not isinstance(rpc, dict) or not rpc.get("name"):
            raise ValueError("each rpc requires a name")
        rname = str(rpc["name"]).strip()
        kind = str(rpc.get("kind", "unary")).strip().lower()
        if kind not in _VALID_RPC_KINDS:
            raise ValueError(f"rpc '{rname}' kind must be one of {sorted(_VALID_RPC_KINDS)}")
        deadline_ms = int(rpc.get("deadline_ms", 0))
        is_list = bool(rpc.get("is_list", False))
        has_ps = bool(rpc.get("has_page_size", False))
        has_pt = bool(rpc.get("has_page_token", False))
        has_npt = bool(rpc.get("has_next_page_token", False))
        stream_err_doc = bool(rpc.get("streaming_error_model", False))
        max_msg_kb = int(rpc.get("max_message_kb", 0))

        issues: list[str] = []
        if deadline_ms <= 0:
            issues.append("missing_deadline")
            blockers.append(f"RPC '{rname}' must define a positive default deadline_ms.")
        elif deadline_ms > max_deadline and kind == "unary":
            issues.append("excessive_unary_deadline")
            warnings.append(f"Unary RPC '{rname}' deadline ({deadline_ms}ms) exceeds {max_deadline}ms.")

        if kind != "unary" and not stream_err_doc:
            issues.append("missing_streaming_error_model")
            warnings.append(f"Streaming RPC '{rname}' should document mid-stream error & resume semantics.")

        if is_list and not (has_ps and has_pt and has_npt):
            issues.append("incomplete_pagination")
            warnings.append(f"List RPC '{rname}' should include page_size, page_token, and next_page_token.")

        if max_msg_kb > 4096:
            issues.append("oversized_message_cap")
            warnings.append(f"RPC '{rname}' max_message_kb ({max_msg_kb}KB) > 4096KB default gRPC limit.")

        details.append({"name": rname, "kind": kind, "deadline_ms": deadline_ms, "issues": issues})

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_rpcs": len(rpcs),
        "blockers": blockers,
        "warnings": warnings,
        "rpcs": details,
    }


def _generate_proto_checklist(args: dict[str, Any]) -> dict[str, Any]:
    has_stream = bool(args.get("has_streaming", False))
    has_list = bool(args.get("has_list_rpcs", True))
    public_api = bool(args.get("public_api", False))

    items = [
        {"id": "G1", "category": "schema", "item": "Every removed field number and name is declared reserved."},
        {"id": "G2", "category": "schema", "item": "Every enum defines a <NAME>_UNSPECIFIED = 0 entry."},
        {"id": "G3", "category": "reliability", "item": "All RPCs specify explicit default deadlines and propagate cancellation."},
        {"id": "G4", "category": "errors", "item": "Error codes use canonical gRPC status codes with structured ErrorInfo details."},
    ]
    if has_list:
        items.append({"id": "G5", "category": "pagination", "item": "List RPCs enforce capped page_size and opaque page_token/next_page_token."})
    if has_stream:
        items.append({"id": "G6", "category": "streaming", "item": "Streaming RPCs define keepalive, flow-control bounds, and mid-stream resume tokens."})
    if public_api:
        items.append({"id": "G7", "category": "versioning", "item": "Package name carries major version (e.g., acme.orders.v1) with deprecation headers."})
    return {"total_items": len(items), "items": items}


def _render_grpc_review(args: dict[str, Any]) -> dict[str, Any]:
    service_name = str(args.get("service_name", "")).strip()
    if not service_name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# gRPC / Protobuf API Review: {service_name}", ""]
    statuses: list[str] = []

    if args.get("messages") or args.get("enums"):
        r = _lint_proto_messages({"messages": args.get("messages", []), "enums": args.get("enums", [])})
        statuses.append(r["status"])
        sections.extend(["## 1. Message & Enum Lint", f"- Status: **{r['status']}** (`{r['messages_checked']}` messages, `{r['enums_checked']}` enums)", ""])
    if isinstance(args.get("compat_diff"), dict):
        r = _diff_proto_compat(args["compat_diff"])
        statuses.append(r["status"])
        sections.extend(["## 2. Wire Backward Compatibility", f"- Status: **{r['status']}** (compatible: `{r['backward_compatible']}`)", ""])
    if args.get("rpcs"):
        r = _audit_grpc_services({"rpcs": args["rpcs"]})
        statuses.append(r["status"])
        sections.extend(["## 3. RPC Service Audit", f"- Status: **{r['status']}** (`{r['total_rpcs']}` RPCs)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": service_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "lint_proto_messages": _lint_proto_messages,
    "diff_proto_compat": _diff_proto_compat,
    "audit_grpc_services": _audit_grpc_services,
    "generate_proto_checklist": _generate_proto_checklist,
    "render_grpc_review": _render_grpc_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="grpc-api-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
