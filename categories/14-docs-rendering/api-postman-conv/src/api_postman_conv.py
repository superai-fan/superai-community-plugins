"""OpenAPI to Declarative Request Collection (OpenAPI 转接口调试集合编译器).

Pure Python 3.12 standard-library plugin providing:
- OpenAPI 3.x to tag-grouped declarative call collection JSON compilation
- Cycle-safe local $ref schema example synthesis
- Environment-variable placeholder export using safe RFC 2606 defaults
- Markdown smoke-test verification checklists and collection statistics
"""

from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-api-postman-conv"

_DEFAULT_BASE_URL = "https://api.example.com"
_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_to_collection",
        "description": "Convert an OpenAPI 3.x spec into a tag-grouped declarative call collection JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "build_smoke_checklist_markdown",
        "description": "Render a Markdown smoke-test checklist covering all OpenAPI operations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "export_environment_vars",
        "description": "Extract base URL, path param, and auth header placeholders into an env dict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "env_name": {"type": "string", "default": "sandbox"},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "summarize_collection",
        "description": "Summarize folders, HTTP method distribution, and auth coverage for an OpenAPI spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
]


def _resolve_ref(spec: dict[str, Any], ref: str) -> dict[str, Any]:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return {}
    node: Any = spec
    for part in ref[2:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and key in node:
            node = node[key]
        else:
            return {}
    return node if isinstance(node, dict) else {}


def _synthesize_sample(spec: dict[str, Any], schema: Any, seen: set[str] | None = None, depth: int = 0) -> Any:
    if not isinstance(schema, dict) or depth > 4:
        return {}
    visited = set() if seen is None else set(seen)
    ref = schema.get("$ref")
    if isinstance(ref, str):
        if ref in visited:
            return {}
        visited.add(ref)
        target = _resolve_ref(spec, ref)
        return _synthesize_sample(spec, target, visited, depth + 1)

    if "example" in schema:
        return schema["example"]
    if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
        return schema["enum"][0]

    stype = schema.get("type")
    if stype == "string":
        fmt = schema.get("format", "")
        if fmt == "email":
            return "user@example.com"
        if fmt == "date":
            return "2026-12-26"
        if fmt == "date-time":
            return "2026-12-26T10:00:00Z"
        return "sample"
    if stype == "integer":
        return 1
    if stype == "number":
        return 1.5
    if stype == "boolean":
        return True
    if stype == "array":
        return [_synthesize_sample(spec, schema.get("items", {}), visited, depth + 1)]
    if stype == "object" or "properties" in schema:
        return {k: _synthesize_sample(spec, v, visited, depth + 1) for k, v in (schema.get("properties") or {}).items()}
    return {}


def _safe_base_url(raw: str | None, spec: dict[str, Any]) -> str:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    cand = (raw or "").strip()
    if not cand:
        servers = spec.get("servers") or []
        if servers and isinstance(servers[0], dict):
            cand = str(servers[0].get("url", "")).strip()
    if not cand.startswith(("https://", "http://")):
        return _DEFAULT_BASE_URL
    return cand.rstrip("/")


def _iter_operations(spec: dict[str, Any], base_url: str) -> list[dict[str, Any]]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    ops: list[dict[str, Any]] = []
    global_sec = spec.get("security") or []

    for route, path_item in (spec.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        shared_params = path_item.get("parameters") or []
        for method in _METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            tags = [str(t).strip() for t in (op.get("tags") or ["General"]) if str(t).strip()]
            folder = tags[0] if tags else "General"
            params: list[dict[str, Any]] = []
            for raw_p in list(shared_params) + list(op.get("parameters") or []):
                p = _resolve_ref(spec, raw_p["$ref"]) if (isinstance(raw_p, dict) and isinstance(raw_p.get("$ref"), str)) else raw_p
                if isinstance(p, dict) and p.get("name"):
                    params.append(p)

            path_params = [str(p["name"]) for p in params if p.get("in") == "path"]
            query_params = {
                str(p["name"]): _synthesize_sample(spec, p.get("schema", {"type": "string"}))
                for p in params
                if p.get("in") == "query"
            }
            headers: dict[str, str] = {"Accept": "application/json"}
            for p in params:
                if p.get("in") == "header":
                    headers[str(p["name"])] = f"<{p['name']}>"

            sec_list = op.get("security") if "security" in op else global_sec
            auth_required = bool(sec_list)
            if auth_required:
                headers["Authorization"] = "Bearer {{AUTH_TOKEN}}"

            body_sample = None
            rb = op.get("requestBody")
            if isinstance(rb, dict):
                json_media = (rb.get("content") or {}).get("application/json")
                if isinstance(json_media, dict) and json_media.get("schema"):
                    headers["Content-Type"] = "application/json"
                    body_sample = _synthesize_sample(spec, json_media["schema"])

            url_template = "{{BASE_URL}}" + str(route)
            concrete_path = str(route)
            for pp in path_params:
                concrete_path = concrete_path.replace("{" + pp + "}", "{{" + pp.upper() + "}}")

            expected_codes = sorted(str(c) for c in (op.get("responses") or {}).keys())
            ops.append(
                {
                    "id": str(op.get("operationId") or f"{method}_{re.sub(r'[^a-zA-Z0-9]+', '_', str(route)).strip('_') or 'root'}"),
                    "name": str(op.get("summary") or f"{method.upper()} {route}"),
                    "folder": folder,
                    "method": method.upper(),
                    "path": str(route),
                    "url_template": url_template,
                    "resolved_sample_url": base_url + concrete_path,
                    "auth_required": auth_required,
                    "path_params": path_params,
                    "query_params": query_params,
                    "required_params": [str(p["name"]) for p in params if p.get("required")],
                    "headers": headers,
                    "json_body": body_sample,
                    "expected_statuses": expected_codes,
                }
            )
    return ops


def convert_to_collection(spec: dict[str, Any], base_url: str | None = None) -> dict[str, Any]:
    """Convert an OpenAPI 3.x spec into a declarative tag-grouped collection JSON."""
    safe_base = _safe_base_url(base_url, spec)
    info = spec.get("info") or {}
    ops = _iter_operations(spec, safe_base)
    folders: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for op in ops:
        folders.setdefault(op["folder"], []).append(op)

    folder_list = [{"name": fname, "item_count": len(items), "items": items} for fname, items in folders.items()]
    collection = {
        "schema": "declarative-api-collection/v1",
        "info": {
            "name": str(info.get("title", "API Collection")),
            "version": str(info.get("version", "1.0.0")),
            "description": str(info.get("description", "")).strip(),
        },
        "variables": [{"key": "BASE_URL", "value": safe_base}],
        "folders": folder_list,
    }
    return {
        "folder_count": len(folder_list),
        "operation_count": len(ops),
        "collection": collection,
    }


def export_environment_vars(
    spec: dict[str, Any],
    env_name: str = "sandbox",
    base_url: str | None = None,
) -> dict[str, Any]:
    """Extract collection base URL, path param, and auth header placeholders."""
    safe_base = _safe_base_url(base_url, spec)
    ops = _iter_operations(spec, safe_base)
    values: OrderedDict[str, str] = OrderedDict([("BASE_URL", safe_base)])

    has_auth = any(op["auth_required"] for op in ops)
    if has_auth:
        values["AUTH_TOKEN"] = "<set-bearer-token>"
    for op in ops:
        for pp in op["path_params"]:
            key = pp.upper()
            if key not in values:
                values[key] = f"<sample-{pp}>"

    return {
        "name": env_name,
        "variable_count": len(values),
        "values": [{"key": k, "value": v} for k, v in values.items()],
    }


def build_smoke_checklist_markdown(spec: dict[str, Any], base_url: str | None = None) -> dict[str, Any]:
    """Render a Markdown smoke-test verification checklist for all operations."""
    safe_base = _safe_base_url(base_url, spec)
    info = spec.get("info") or {}
    ops = _iter_operations(spec, safe_base)
    title = str(info.get("title", "API"))

    lines = [
        f"# {title} Smoke-Test Checklist",
        "",
        f"- **Base URL:** `{safe_base}` | **Operations:** `{len(ops)}`",
        "",
        "| Check | Method | Path | Auth | Required Params | Expected Status |",
        "| :---: | --- | --- | :---: | --- | --- |",
    ]
    for op in ops:
        auth = "Yes" if op["auth_required"] else "No"
        req_p = ", ".join(f"`{p}`" for p in op["required_params"]) or "-"
        codes = ", ".join(f"`{c}`" for c in op["expected_statuses"]) or "-"
        lines.append(f"| [ ] | `{op['method']}` | `{op['path']}` | {auth} | {req_p} | {codes} |")

    return {
        "operation_count": len(ops),
        "markdown": "\n".join(lines),
    }


def summarize_collection(spec: dict[str, Any]) -> dict[str, Any]:
    """Summarize folder count, HTTP method mix, auth coverage, and body ops."""
    safe_base = _safe_base_url(None, spec)
    ops = _iter_operations(spec, safe_base)
    method_counts = Counter(op["method"] for op in ops)
    folder_counts = Counter(op["folder"] for op in ops)
    auth_count = sum(1 for op in ops if op["auth_required"])
    body_count = sum(1 for op in ops if op["json_body"] is not None)

    return {
        "operation_count": len(ops),
        "folder_count": len(folder_counts),
        "authenticated_count": auth_count,
        "public_count": len(ops) - auth_count,
        "body_operation_count": body_count,
        "by_method": dict(method_counts),
        "by_folder": dict(folder_counts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "convert_to_collection":
        return convert_to_collection(spec=args.get("spec", {}), base_url=args.get("base_url"))
    if name == "build_smoke_checklist_markdown":
        return build_smoke_checklist_markdown(spec=args.get("spec", {}), base_url=args.get("base_url"))
    if name == "export_environment_vars":
        return export_environment_vars(
            spec=args.get("spec", {}),
            env_name=args.get("env_name", "sandbox"),
            base_url=args.get("base_url"),
        )
    if name == "summarize_collection":
        return summarize_collection(spec=args.get("spec", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="OpenAPI to Declarative Request Collection CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
