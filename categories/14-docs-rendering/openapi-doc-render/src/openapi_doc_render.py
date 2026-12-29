"""OpenAPI Spec & SDK Doc Renderer (OpenAPI 接口文档与示例渲染器).

Pure Python 3.12 standard-library plugin providing:
- OpenAPI 3.0 / 3.1 structural and semantic validation
- Markdown and zero-CDN self-contained HTML documentation rendering
- Transport-agnostic Python and TypeScript client snippet generation
- Breaking vs non-breaking OpenAPI specification diff analysis
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-openapi-doc-render"

_HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
_VALID_PARAM_LOCATIONS = {"path", "query", "header", "cookie"}
_DEFAULT_BASE_URL = "https://api.example.com"

_METHOD_COLORS = {
    "get": "#1d4ed8",
    "post": "#15803d",
    "put": "#b45309",
    "patch": "#7c3aed",
    "delete": "#b91c1c",
    "head": "#475569",
    "options": "#475569",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_openapi_spec",
        "description": "Validate an OpenAPI 3.x spec dict for structure, refs, path params, and responses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "OpenAPI 3.x JSON specification object."},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "render_api_docs",
        "description": "Render an OpenAPI 3.x spec into Markdown or zero-CDN self-contained HTML docs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "OpenAPI 3.x JSON specification object."},
                "format": {"type": "string", "enum": ["markdown", "html"], "default": "markdown"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "generate_sdk_snippets",
        "description": "Generate Python and TypeScript call-spec snippets for OpenAPI operations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "OpenAPI 3.x JSON specification object."},
                "language": {"type": "string", "enum": ["python", "typescript", "both"], "default": "both"},
                "path_filter": {"type": "string", "description": "Optional exact path to filter."},
                "method_filter": {"type": "string", "description": "Optional HTTP method to filter."},
                "base_url": {"type": "string", "default": _DEFAULT_BASE_URL},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "diff_openapi_specs",
        "description": "Compare two OpenAPI 3.x specs and report breaking and non-breaking changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"type": "object", "description": "Baseline OpenAPI 3.x spec."},
                "new_spec": {"type": "object", "description": "Updated OpenAPI 3.x spec."},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
]


def _resolve_ref(spec: dict[str, Any], ref: str) -> Any | None:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    node: Any = spec
    for part in ref[2:].split("/"):
        unescaped = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and unescaped in node:
            node = node[unescaped]
        else:
            return None
    return node


def _deref_schema(spec: dict[str, Any], schema: Any, seen: set[str] | None = None) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    visited = set() if seen is None else set(seen)
    ref = schema.get("$ref")
    if isinstance(ref, str):
        if ref in visited:
            return {"type": "object", "description": f"Circular ref {ref}"}
        target = _resolve_ref(spec, ref)
        if isinstance(target, dict):
            visited.add(ref)
            merged = _deref_schema(spec, target, visited)
            return merged
    return schema


def _safe_base_url(raw_url: str | None, spec: dict[str, Any]) -> str:
    candidate = (raw_url or "").strip()
    if not candidate:
        servers = spec.get("servers") or []
        if isinstance(servers, list) and servers and isinstance(servers[0], dict):
            candidate = str(servers[0].get("url", "")).strip()
    if not candidate or not candidate.startswith(("https://", "http://", "/")):
        return _DEFAULT_BASE_URL
    return candidate.rstrip("/")


def _collect_refs(node: Any, path_prefix: str = "$") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            found.append((path_prefix, node["$ref"]))
        for k, v in node.items():
            found.extend(_collect_refs(v, f"{path_prefix}.{k}"))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            found.extend(_collect_refs(item, f"{path_prefix}[{idx}]"))
    return found


def validate_openapi_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate OpenAPI 3.x specification structure, refs, params, and responses."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    version = str(spec.get("openapi", "")).strip()
    if not version:
        errors.append({"location": "$.openapi", "message": "Missing required 'openapi' version field."})
    elif not version.startswith("3."):
        errors.append({"location": "$.openapi", "message": f"Unsupported OpenAPI version '{version}' (expected 3.x)."})

    info = spec.get("info")
    if not isinstance(info, dict):
        errors.append({"location": "$.info", "message": "Missing required 'info' object."})
    else:
        if not str(info.get("title", "")).strip():
            errors.append({"location": "$.info.title", "message": "Missing required 'info.title'."})
        if not str(info.get("version", "")).strip():
            errors.append({"location": "$.info.version", "message": "Missing required 'info.version'."})

    paths = spec.get("paths")
    if not isinstance(paths, dict) or not paths:
        errors.append({"location": "$.paths", "message": "Spec must define at least one path in 'paths'."})
        paths = {}

    seen_op_ids: set[str] = set()
    operation_count = 0
    security_schemes = ((spec.get("components") or {}).get("securitySchemes") or {})

    for route, path_item in paths.items():
        if not isinstance(path_item, dict):
            errors.append({"location": f"$.paths.{route}", "message": "Path item must be an object."})
            continue
        if not str(route).startswith("/"):
            errors.append({"location": f"$.paths.{route}", "message": "Path must start with '/'."})

        template_params = set(re.findall(r"\{([^}]+)\}", str(route)))
        path_level_params = path_item.get("parameters") or []

        for method, op in path_item.items():
            ml = str(method).lower()
            if ml not in _HTTP_METHODS:
                continue
            operation_count += 1
            if not isinstance(op, dict):
                errors.append({"location": f"$.paths.{route}.{ml}", "message": "Operation must be an object."})
                continue

            op_loc = f"$.paths.{route}.{ml}"
            op_id = op.get("operationId")
            if op_id:
                op_id_str = str(op_id)
                if op_id_str in seen_op_ids:
                    errors.append({"location": f"{op_loc}.operationId", "message": f"Duplicate operationId '{op_id_str}'."})
                seen_op_ids.add(op_id_str)
            else:
                warnings.append({"location": f"{op_loc}.operationId", "message": "Missing recommended operationId."})

            if not op.get("summary") and not op.get("description"):
                warnings.append({"location": op_loc, "message": "Operation lacks summary or description."})

            declared_path_params: set[str] = set()
            combined_params = list(path_level_params) + list(op.get("parameters") or [])
            for p_idx, raw_param in enumerate(combined_params):
                param = raw_param
                if isinstance(raw_param, dict) and isinstance(raw_param.get("$ref"), str):
                    resolved = _resolve_ref(spec, raw_param["$ref"])
                    param = resolved if isinstance(resolved, dict) else {}
                if not isinstance(param, dict):
                    continue
                p_name = str(param.get("name", "")).strip()
                p_in = str(param.get("in", "")).strip().lower()
                if not p_name or p_in not in _VALID_PARAM_LOCATIONS:
                    errors.append({"location": f"{op_loc}.parameters[{p_idx}]", "message": "Parameter requires valid 'name' and 'in'."})
                if p_in == "path":
                    declared_path_params.add(p_name)
                    if not param.get("required"):
                        errors.append({"location": f"{op_loc}.parameters[{p_idx}]", "message": f"Path parameter '{p_name}' must set required=true."})

            for missing_tp in sorted(template_params - declared_path_params):
                errors.append({"location": op_loc, "message": f"Path template param '{{{missing_tp}}}' is not declared."})

            responses = op.get("responses")
            if not isinstance(responses, dict) or not responses:
                errors.append({"location": f"{op_loc}.responses", "message": "Operation must define at least one response."})

            for sec_req in op.get("security") or []:
                if isinstance(sec_req, dict):
                    for scheme_name in sec_req:
                        if scheme_name not in security_schemes:
                            warnings.append(
                                {
                                    "location": f"{op_loc}.security",
                                    "message": f"Security scheme '{scheme_name}' not defined in components.securitySchemes.",
                                }
                            )

    for loc, ref in _collect_refs(spec):
        if ref.startswith("#/") and _resolve_ref(spec, ref) is None:
            errors.append({"location": loc, "message": f"Unresolved local reference '{ref}'."})

    return {
        "valid": len(errors) == 0,
        "openapi_version": version,
        "path_count": len(paths),
        "operation_count": operation_count,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _build_example_from_schema(spec: dict[str, Any], schema: Any, depth: int = 0) -> Any:
    if depth > 4:
        return {}
    s = _deref_schema(spec, schema)
    if "example" in s:
        return s["example"]
    if "enum" in s and isinstance(s["enum"], list) and s["enum"]:
        return s["enum"][0]
    t = s.get("type")
    if t == "string":
        fmt = s.get("format", "")
        if fmt == "date-time":
            return "2026-12-26T10:00:00Z"
        if fmt == "date":
            return "2026-12-26"
        if fmt == "uuid":
            return "00000000-0000-4000-8000-000000000001"
        if fmt == "email":
            return "user@example.com"
        return "string"
    if t == "integer":
        return 0
    if t == "number":
        return 0.0
    if t == "boolean":
        return True
    if t == "array":
        return [_build_example_from_schema(spec, s.get("items", {}), depth + 1)]
    if t == "object" or "properties" in s:
        props = s.get("properties") or {}
        return {k: _build_example_from_schema(spec, v, depth + 1) for k, v in props.items()}
    return {}


def _extract_operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for route, path_item in (spec.get("paths") or {}).items():
        if not isinstance(path_item, dict):
            continue
        shared_params = path_item.get("parameters") or []
        for method in _HTTP_METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            params: list[dict[str, Any]] = []
            for raw_p in list(shared_params) + list(op.get("parameters") or []):
                p = _deref_schema(spec, raw_p)
                if p.get("name"):
                    params.append(p)
            tags = op.get("tags") or ["General"]
            ops.append(
                {
                    "path": str(route),
                    "method": method,
                    "operation_id": str(op.get("operationId") or f"{method}_{re.sub(r'[^a-zA-Z0-9]+', '_', str(route)).strip('_') or 'root'}"),
                    "summary": str(op.get("summary", "")).strip(),
                    "description": str(op.get("description", "")).strip(),
                    "tags": [str(t) for t in tags],
                    "parameters": params,
                    "request_body": op.get("requestBody"),
                    "responses": op.get("responses") or {},
                }
            )
    return ops


def _render_markdown_docs(spec: dict[str, Any], ops: list[dict[str, Any]]) -> str:
    info = spec.get("info") or {}
    title = str(info.get("title", "API Documentation"))
    version = str(info.get("version", "1.0.0"))
    desc = str(info.get("description", "")).strip()
    base_url = _safe_base_url(None, spec)

    lines = [f"# {title} (v{version})", ""]
    if desc:
        lines.extend([desc, ""])
    lines.extend([f"**Base URL:** `{base_url}`", ""])

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for op in ops:
        grouped[op["tags"][0]].append(op)

    for tag, tag_ops in grouped.items():
        lines.extend([f"## {tag}", ""])
        for op in tag_ops:
            lines.append(f"### `{op['method'].upper()} {op['path']}`")
            if op["summary"]:
                lines.append(f"**{op['summary']}**")
            if op["description"]:
                lines.append("")
                lines.append(op["description"])
            lines.append("")
            if op["parameters"]:
                lines.append("| Name | In | Type | Required | Description |")
                lines.append("| --- | --- | --- | --- | --- |")
                for p in op["parameters"]:
                    p_schema = _deref_schema(spec, p.get("schema"))
                    p_type = str(p_schema.get("type", "string"))
                    req = "Yes" if p.get("required") else "No"
                    p_desc = str(p.get("description", "")).replace("|", "\\|")
                    lines.append(f"| `{p.get('name', '')}` | `{p.get('in', '')}` | `{p_type}` | {req} | {p_desc} |")
                lines.append("")
            if isinstance(op["request_body"], dict):
                content = op["request_body"].get("content") or {}
                json_media = content.get("application/json") or {}
                if isinstance(json_media, dict) and json_media.get("schema"):
                    example_payload = _build_example_from_schema(spec, json_media["schema"])
                    lines.append("Body example (`application/json`):")
                    lines.append("```json")
                    lines.append(json.dumps(example_payload, ensure_ascii=False, indent=2))
                    lines.append("```")
                    lines.append("")
            if op["responses"]:
                lines.append("Responses:")
                for code, resp in op["responses"].items():
                    r_desc = str((resp or {}).get("description", ""))
                    lines.append(f"- `{code}`: {r_desc}")
                lines.append("")
    return "\n".join(lines).strip()


def _render_html_docs(spec: dict[str, Any], ops: list[dict[str, Any]]) -> str:
    info = spec.get("info") or {}
    title = html.escape(str(info.get("title", "API Documentation")))
    version = html.escape(str(info.get("version", "1.0.0")))
    desc = html.escape(str(info.get("description", "")).strip())
    base_url = html.escape(_safe_base_url(None, spec))

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for op in ops:
        grouped[op["tags"][0]].append(op)

    nav_items: list[str] = []
    sections: list[str] = []
    for tag, tag_ops in grouped.items():
        tag_esc = html.escape(tag)
        nav_items.append(f'<div class="nav-tag">{tag_esc}</div>')
        op_cards: list[str] = []
        for op in tag_ops:
            anchor = html.escape(re.sub(r"[^a-zA-Z0-9_-]+", "-", f"{op['method']}-{op['path']}").strip("-"))
            color = _METHOD_COLORS.get(op["method"], "#334155")
            method_up = op["method"].upper()
            nav_items.append(
                f'<a class="nav-link" href="#{anchor}"><span class="m-pill" style="background:{color}">{method_up}</span> '
                f'{html.escape(op["path"])}</a>'
            )
            params_html = ""
            if op["parameters"]:
                rows = []
                for p in op["parameters"]:
                    p_schema = _deref_schema(spec, p.get("schema"))
                    rows.append(
                        f"<tr><td><code>{html.escape(str(p.get('name', '')))}</code></td>"
                        f"<td>{html.escape(str(p.get('in', '')))}</td>"
                        f"<td><code>{html.escape(str(p_schema.get('type', 'string')))}</code></td>"
                        f"<td>{'Yes' if p.get('required') else 'No'}</td>"
                        f"<td>{html.escape(str(p.get('description', '')))}</td></tr>"
                    )
                params_html = (
                    "<h4>Parameters</h4><table><thead><tr><th>Name</th><th>In</th><th>Type</th><th>Required</th><th>Description</th></tr></thead>"
                    f"<tbody>{''.join(rows)}</tbody></table>"
                )
            body_html = ""
            if isinstance(op["request_body"], dict):
                json_media = (op["request_body"].get("content") or {}).get("application/json") or {}
                if isinstance(json_media, dict) and json_media.get("schema"):
                    ex = json.dumps(_build_example_from_schema(spec, json_media["schema"]), ensure_ascii=False, indent=2)
                    body_html = f"<h4>Body Example (application/json)</h4><pre>{html.escape(ex)}</pre>"
            resp_rows = "".join(
                f"<li><code>{html.escape(str(code))}</code> {html.escape(str((r or {}).get('description', '')))}</li>"
                for code, r in op["responses"].items()
            )
            resp_html = f"<h4>Responses</h4><ul class=\"resp-list\">{resp_rows}</ul>" if resp_rows else ""
            op_cards.append(
                f'<article class="op-card" id="{anchor}">'
                f'<div class="op-head"><span class="m-badge" style="background:{color}">{method_up}</span> '
                f'<code class="op-path">{html.escape(op["path"])}</code></div>'
                f'<p class="op-summary">{html.escape(op["summary"] or op["description"])}</p>'
                f"{params_html}{body_html}{resp_html}</article>"
            )
        sections.append(f'<section class="tag-group"><h2>{tag_esc}</h2>{"".join(op_cards)}</section>')

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; font-family: "Segoe UI", "PingFang SC", sans-serif; color: #0f172a; background: #f8fafc; display: flex; }
    aside { width: 290px; background: #0f172a; color: #e2e8f0; min-height: 100vh; padding: 20px; position: sticky; top: 0; max-height: 100vh; overflow-y: auto; }
    aside h1 { font-size: 1.15rem; margin: 0 0 6px 0; color: #ffffff; }
    .ver { font-size: 0.85rem; color: #94a3b8; margin-bottom: 16px; }
    .nav-tag { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em; color: #94a3b8; margin: 14px 0 6px; }
    .nav-link { display: block; color: #e2e8f0; text-decoration: none; font-size: 0.86rem; padding: 4px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .m-pill, .m-badge { color: #ffffff; border-radius: 4px; font-weight: 700; font-size: 0.72rem; padding: 2px 6px; display: inline-block; }
    main { flex: 1; padding: 28px 36px; max-width: 980px; }
    .base-url { background: #e2e8f0; padding: 8px 12px; border-radius: 6px; display: inline-block; margin-bottom: 18px; }
    .op-card { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 18px 20px; margin-bottom: 18px; }
    .op-head { display: flex; align-items: center; gap: 10px; }
    .op-path { font-size: 1.05rem; font-weight: 600; }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; margin-top: 8px; }
    th, td { border: 1px solid #cbd5e1; padding: 6px 10px; text-align: left; }
    th { background: #f1f5f9; }
    pre { background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 0.85rem; }
    """
    return (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{title} v{version}</title>'
        f"<style>{css}</style></head><body>"
        f'<aside><h1>{title}</h1><div class="ver">Version {version}</div>{"".join(nav_items)}</aside>'
        f"<main><h2>{title}</h2><p>{desc}</p>"
        f'<div class="base-url">Base URL: <code>{base_url}</code></div>'
        f'{"".join(sections)}</main></body></html>'
    )


def render_api_docs(spec: dict[str, Any], fmt: str = "markdown") -> dict[str, Any]:
    """Render OpenAPI spec as Markdown or zero-CDN HTML documentation."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    if fmt not in ("markdown", "html"):
        raise ValueError(f"Unsupported output format: {fmt}")
    ops = _extract_operations(spec)
    content = _render_markdown_docs(spec, ops) if fmt == "markdown" else _render_html_docs(spec, ops)
    return {
        "format": fmt,
        "operation_count": len(ops),
        "bytes": len(content.encode("utf-8")),
        "content": content,
    }


def _to_snake_case(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_")
    cleaned = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", cleaned).lower()
    return cleaned or "call_endpoint"


def _to_camel_case(name: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", name) if p]
    if not parts:
        return "callEndpoint"
    return parts[0][0].lower() + parts[0][1:] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def _ts_type_from_schema(spec: dict[str, Any], schema: Any) -> str:
    s = _deref_schema(spec, schema)
    t = s.get("type")
    if t in ("integer", "number"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "array":
        return f"Array<{_ts_type_from_schema(spec, s.get('items', {}))}>"
    if t == "object" or "properties" in s:
        return "Record<string, unknown>"
    return "string"


def generate_sdk_snippets(
    spec: dict[str, Any],
    language: str = "both",
    path_filter: str | None = None,
    method_filter: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Generate transport-agnostic Python and TypeScript client snippets."""
    if language not in ("python", "typescript", "both"):
        raise ValueError(f"Unsupported language: {language}")
    safe_base = _safe_base_url(base_url, spec)
    ops = _extract_operations(spec)
    mf = method_filter.lower().strip() if method_filter else None
    snippets: list[dict[str, Any]] = []

    for op in ops:
        if path_filter and op["path"] != path_filter:
            continue
        if mf and op["method"] != mf:
            continue

        query_params = [p for p in op["parameters"] if p.get("in") == "query"]
        path_params = [p for p in op["parameters"] if p.get("in") == "path"]
        body_example = None
        if isinstance(op["request_body"], dict):
            json_media = (op["request_body"].get("content") or {}).get("application/json") or {}
            if isinstance(json_media, dict) and json_media.get("schema"):
                body_example = _build_example_from_schema(spec, json_media["schema"])

        entry: dict[str, Any] = {
            "operation_id": op["operation_id"],
            "method": op["method"].upper(),
            "path": op["path"],
        }

        if language in ("python", "both"):
            fn_name = _to_snake_case(op["operation_id"])
            sample_path = op["path"]
            for pp in path_params:
                pname = str(pp["name"])
                sample_path = sample_path.replace("{" + pname + "}", f"{{{_to_snake_case(pname)}}}")
            args_sig = [f"{_to_snake_case(str(pp['name']))}: str" for pp in path_params]
            if query_params:
                args_sig.append("query: dict[str, str] | None = None")
            if body_example is not None:
                args_sig.append("payload: dict[str, object] | None = None")
            args_sig.append("transport=None")
            py_lines = [
                f"def {fn_name}({', '.join(args_sig)}) -> dict[str, object]:",
                f'    endpoint = f"{safe_base}{sample_path}"',
                "    call_spec = {",
                f'        "method": "{op["method"].upper()}",',
                '        "url": endpoint,',
                '        "headers": {"Accept": "application/json", "Content-Type": "application/json"},',
                '        "query": query or {},' if query_params else '        "query": {},',
                '        "body": payload,' if body_example is not None else '        "body": None,',
                "    }",
                "    return transport(call_spec) if transport else call_spec",
            ]
            entry["python"] = "\n".join(py_lines)

        if language in ("typescript", "both"):
            fn_ts = _to_camel_case(op["operation_id"])
            ts_path = op["path"]
            ts_args = [f"{_to_camel_case(str(pp['name']))}: string" for pp in path_params]
            for pp in path_params:
                ts_path = ts_path.replace("{" + str(pp["name"]) + "}", "${encodeURIComponent(" + _to_camel_case(str(pp["name"])) + ")}")
            if query_params:
                q_fields = "; ".join(
                    f"{p['name']}{'?' if not p.get('required') else ''}: {_ts_type_from_schema(spec, p.get('schema'))}"
                    for p in query_params
                )
                ts_args.append(f"query?: {{ {q_fields} }}")
            if body_example is not None:
                ts_args.append("payload?: Record<string, unknown>")
            ts_args.append("send?: (spec: CallSpec) => Promise<unknown>")
            ts_lines = [
                "interface CallSpec { method: string; url: string; headers: Record<string, string>; query?: unknown; body?: unknown }",
                f"export function {fn_ts}({', '.join(ts_args)}) {{",
                f'  const url = `{safe_base}{ts_path}`;',
                "  const spec: CallSpec = {",
                f'    method: "{op["method"].upper()}",',
                "    url,",
                '    headers: { Accept: "application/json", "Content-Type": "application/json" },',
                "    query: query ?? {}," if query_params else "    query: {},",
                "    body: payload," if body_example is not None else "    body: undefined,",
                "  };",
                "  return send ? send(spec) : Promise.resolve(spec);",
                "}",
            ]
            entry["typescript"] = "\n".join(ts_lines)

        snippets.append(entry)

    return {
        "base_url": safe_base,
        "language": language,
        "count": len(snippets),
        "snippets": snippets,
    }


def _op_map(spec: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for op in _extract_operations(spec):
        result[(op["path"], op["method"])] = op
    return result


def diff_openapi_specs(old_spec: dict[str, Any], new_spec: dict[str, Any]) -> dict[str, Any]:
    """Compare two OpenAPI 3.x specs for breaking and non-breaking changes."""
    if not isinstance(old_spec, dict) or not isinstance(new_spec, dict):
        raise ValueError("old_spec and new_spec must be dicts")

    breaking: list[dict[str, str]] = []
    non_breaking: list[dict[str, str]] = []

    old_ops = _op_map(old_spec)
    new_ops = _op_map(new_spec)

    for key in sorted(old_ops):
        path, method = key
        if key not in new_ops:
            breaking.append({"type": "OPERATION_REMOVED", "target": f"{method.upper()} {path}", "detail": "Operation was removed."})
            continue
        old_op = old_ops[key]
        new_op = new_ops[key]

        old_params = {(p["name"], p.get("in", "")): p for p in old_op["parameters"]}
        new_params = {(p["name"], p.get("in", "")): p for p in new_op["parameters"]}

        for pkey, op_param in old_params.items():
            if pkey not in new_params:
                breaking.append({"type": "PARAM_REMOVED", "target": f"{method.upper()} {path}", "detail": f"Parameter '{pkey[0]}' ({pkey[1]}) removed."})
                continue
            np_param = new_params[pkey]
            if not op_param.get("required") and np_param.get("required"):
                breaking.append({"type": "PARAM_MADE_REQUIRED", "target": f"{method.upper()} {path}", "detail": f"Parameter '{pkey[0]}' became required."})
            old_t = _deref_schema(old_spec, op_param.get("schema")).get("type")
            new_t = _deref_schema(new_spec, np_param.get("schema")).get("type")
            if old_t and new_t and old_t != new_t:
                breaking.append({"type": "PARAM_TYPE_CHANGED", "target": f"{method.upper()} {path}", "detail": f"Parameter '{pkey[0]}' type changed {old_t} -> {new_t}."})

        for pkey, np_param in new_params.items():
            if pkey not in old_params:
                if np_param.get("required"):
                    breaking.append({"type": "REQUIRED_PARAM_ADDED", "target": f"{method.upper()} {path}", "detail": f"New required parameter '{pkey[0]}' ({pkey[1]}) added."})
                else:
                    non_breaking.append({"type": "OPTIONAL_PARAM_ADDED", "target": f"{method.upper()} {path}", "detail": f"New optional parameter '{pkey[0]}' ({pkey[1]}) added."})

        old_resp = set(old_op["responses"].keys())
        new_resp = set(new_op["responses"].keys())
        for code in sorted(old_resp - new_resp):
            breaking.append({"type": "RESPONSE_REMOVED", "target": f"{method.upper()} {path}", "detail": f"Response status '{code}' removed."})
        for code in sorted(new_resp - old_resp):
            non_breaking.append({"type": "RESPONSE_ADDED", "target": f"{method.upper()} {path}", "detail": f"Response status '{code}' added."})

        old_body = _deref_schema(old_spec, (((old_op["request_body"] or {}).get("content") or {}).get("application/json") or {}).get("schema"))
        new_body = _deref_schema(new_spec, (((new_op["request_body"] or {}).get("content") or {}).get("application/json") or {}).get("schema"))
        old_req_fields = set(old_body.get("required") or [])
        new_req_fields = set(new_body.get("required") or [])
        for field in sorted(new_req_fields - old_req_fields):
            breaking.append({"type": "REQUIRED_BODY_FIELD_ADDED", "target": f"{method.upper()} {path}", "detail": f"Body field '{field}' is now required."})

    for key in sorted(new_ops):
        if key not in old_ops:
            non_breaking.append({"type": "OPERATION_ADDED", "target": f"{key[1].upper()} {key[0]}", "detail": "New operation added."})

    old_schemas = ((old_spec.get("components") or {}).get("schemas") or {})
    new_schemas = ((new_spec.get("components") or {}).get("schemas") or {})
    for sname, sdef in old_schemas.items():
        if sname not in new_schemas:
            breaking.append({"type": "SCHEMA_REMOVED", "target": f"components.schemas.{sname}", "detail": "Schema removed."})
            continue
        old_props = set((sdef or {}).get("properties", {}).keys())
        new_props = set((new_schemas[sname] or {}).get("properties", {}).keys())
        for prop in sorted(old_props - new_props):
            breaking.append({"type": "SCHEMA_PROP_REMOVED", "target": f"components.schemas.{sname}", "detail": f"Property '{prop}' removed."})

    return {
        "has_breaking_changes": len(breaking) > 0,
        "breaking_count": len(breaking),
        "non_breaking_count": len(non_breaking),
        "breaking_changes": breaking,
        "non_breaking_changes": non_breaking,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_openapi_spec":
        return validate_openapi_spec(spec=args.get("spec", {}))
    if name == "render_api_docs":
        return render_api_docs(spec=args.get("spec", {}), fmt=args.get("format", "markdown"))
    if name == "generate_sdk_snippets":
        return generate_sdk_snippets(
            spec=args.get("spec", {}),
            language=args.get("language", "both"),
            path_filter=args.get("path_filter"),
            method_filter=args.get("method_filter"),
            base_url=args.get("base_url"),
        )
    if name == "diff_openapi_specs":
        return diff_openapi_specs(old_spec=args.get("old_spec", {}), new_spec=args.get("new_spec", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="OpenAPI Spec & SDK Doc Renderer CLI")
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
