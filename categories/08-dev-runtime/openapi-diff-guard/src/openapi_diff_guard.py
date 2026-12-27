"""Pure-stdlib OpenAPI 3.x specification validator and breaking-change detector."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-openapi-diff-guard"

_HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
_MUTATING_METHODS = {"post", "put", "patch", "delete"}
_PATH_PARAM_RE = re.compile(r"\{([A-Za-z0-9_.-]+)\}")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_spec",
        "description": "Validate an OpenAPI 3.x specification (object or JSON string) offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"description": "OpenAPI 3.x object or JSON string."},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "diff_specs",
        "description": "Diff two OpenAPI 3.x specs and detect breaking, non-breaking, and deprecation changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {"description": "Baseline OpenAPI 3.x spec."},
                "new_spec": {"description": "Candidate OpenAPI 3.x spec."},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "classify_semver",
        "description": "Classify SemVer bump impact (major/minor/patch/none) between two OpenAPI specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {},
                "new_spec": {},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "generate_changelog",
        "description": "Generate a Markdown changelog summarizing API changes between two OpenAPI specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_spec": {},
                "new_spec": {},
                "title": {"type": "string"},
            },
            "required": ["old_spec", "new_spec"],
        },
    },
    {
        "name": "audit_security_coverage",
        "description": "Audit server URL schemes and security declarations across OpenAPI operations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {},
            },
            "required": ["spec"],
        },
    },
]


def _load_spec(spec: Any, label: str = "spec") -> dict[str, Any]:
    if isinstance(spec, str):
        try:
            loaded = json.loads(spec)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {label}: {exc}") from exc
        spec = loaded
    if not isinstance(spec, dict):
        raise ValueError(f"{label} must be a JSON object or OpenAPI dict")
    return spec


def _resolve_ref(doc: dict[str, Any], obj: Any, seen: set[str] | None = None) -> Any:
    if not isinstance(obj, dict) or "$ref" not in obj:
        return obj
    ref = str(obj["$ref"])
    if not ref.startswith("#/"):
        return obj
    visited = set() if seen is None else set(seen)
    if ref in visited:
        return obj
    visited.add(ref)
    cur: Any = doc
    for part in ref[2:].split("/"):
        unescaped = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and unescaped in cur:
            cur = cur[unescaped]
        else:
            return None
    return _resolve_ref(doc, cur, visited)


def _walk_refs(obj: Any, found: list[str]) -> None:
    if isinstance(obj, dict):
        if "$ref" in obj and isinstance(obj["$ref"], str):
            found.append(obj["$ref"])
        for val in obj.values():
            _walk_refs(val, found)
    elif isinstance(obj, list):
        for item in obj:
            _walk_refs(item, found)


def validate_spec(spec: Any) -> dict[str, Any]:
    """Validate OpenAPI 3.x document structure, refs, operationIds, and path parameters."""
    doc = _load_spec(spec)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    oa_ver = str(doc.get("openapi", ""))
    if not oa_ver.startswith(("3.0.", "3.1.")):
        errors.append({"code": "OA001", "path": "openapi", "message": f"Unsupported or missing openapi version '{oa_ver}'"})

    info = doc.get("info")
    if not isinstance(info, dict):
        errors.append({"code": "OA002", "path": "info", "message": "Missing required 'info' object"})
    else:
        if not info.get("title"):
            errors.append({"code": "OA003", "path": "info.title", "message": "Missing info.title"})
        if not info.get("version"):
            errors.append({"code": "OA004", "path": "info.version", "message": "Missing info.version"})

    paths = doc.get("paths")
    if not isinstance(paths, dict):
        errors.append({"code": "OA005", "path": "paths", "message": "Missing required 'paths' object"})
        paths = {}

    seen_op_ids: dict[str, str] = {}
    op_count = 0
    for path_key, path_item in paths.items():
        if not isinstance(path_key, str) or not path_key.startswith("/"):
            errors.append({"code": "OA006", "path": f"paths.{path_key}", "message": "Path key must start with '/'"})
        if not isinstance(path_item, dict):
            continue
        tmpl_params = set(_PATH_PARAM_RE.findall(str(path_key)))
        shared_params = path_item.get("parameters", []) if isinstance(path_item.get("parameters"), list) else []
        for method, op in path_item.items():
            m = method.lower()
            if m not in _HTTP_METHODS or not isinstance(op, dict):
                continue
            op_count += 1
            loc = f"paths.{path_key}.{m}"
            op_id = op.get("operationId")
            if op_id:
                if op_id in seen_op_ids:
                    errors.append({"code": "OA007", "path": loc, "message": f"Duplicate operationId '{op_id}' (also at {seen_op_ids[op_id]})"})
                else:
                    seen_op_ids[str(op_id)] = loc
            else:
                warnings.append({"code": "OA101", "path": loc, "message": "Operation lacks an operationId"})

            responses = op.get("responses")
            if not isinstance(responses, dict) or not responses:
                errors.append({"code": "OA008", "path": loc, "message": "Operation must define at least one response"})

            op_params = op.get("parameters", []) if isinstance(op.get("parameters"), list) else []
            declared_path_params: set[str] = set()
            for raw_p in shared_params + op_params:
                p = _resolve_ref(doc, raw_p)
                if isinstance(p, dict) and p.get("in") == "path" and p.get("name"):
                    declared_path_params.add(str(p["name"]))
                    if p.get("required") is not True:
                        errors.append({"code": "OA009", "path": loc, "message": f"Path parameter '{p['name']}' must set required: true"})
            missing_params = tmpl_params - declared_path_params
            if missing_params:
                errors.append({"code": "OA010", "path": loc, "message": f"Undeclared path template parameters: {sorted(missing_params)}"})

    refs: list[str] = []
    _walk_refs(doc, refs)
    unresolved = [r for r in sorted(set(refs)) if r.startswith("#/") and _resolve_ref(doc, {"$ref": r}) is None]
    for r in unresolved:
        errors.append({"code": "OA011", "path": r, "message": f"Unresolved local $ref '{r}'"})

    return {
        "valid": len(errors) == 0,
        "openapi_version": oa_ver,
        "path_count": len(paths),
        "operation_count": op_count,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _extract_params(doc: dict[str, Any], path_item: dict[str, Any], op: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for source in (path_item.get("parameters", []), op.get("parameters", [])):
        if not isinstance(source, list):
            continue
        for raw in source:
            p = _resolve_ref(doc, raw)
            if isinstance(p, dict) and p.get("name") and p.get("in"):
                result[(str(p["in"]), str(p["name"]))] = p
    return result


def _diff_schema(
    old_doc: dict[str, Any],
    new_doc: dict[str, Any],
    old_s: Any,
    new_s: Any,
    ctx: str,
    direction: str,
    changes: list[dict[str, Any]],
) -> None:
    os_ = _resolve_ref(old_doc, old_s) or {}
    ns_ = _resolve_ref(new_doc, new_s) or {}
    if not isinstance(os_, dict) or not isinstance(ns_, dict):
        return

    old_type = os_.get("type")
    new_type = ns_.get("type")
    if old_type and new_type and old_type != new_type:
        # integer -> number is widening on request; otherwise treat mismatch as breaking.
        is_safe_req_widen = direction == "request" and old_type == "integer" and new_type == "number"
        if not is_safe_req_widen:
            changes.append({"kind": "breaking", "code": "type_changed", "location": ctx, "detail": f"Type changed {old_type!r} -> {new_type!r}"})

    old_enum = os_.get("enum")
    new_enum = ns_.get("enum")
    if isinstance(old_enum, list) and isinstance(new_enum, list):
        removed = [v for v in old_enum if v not in new_enum]
        added = [v for v in new_enum if v not in old_enum]
        if removed and direction == "request":
            changes.append({"kind": "breaking", "code": "enum_removed", "location": ctx, "detail": f"Removed enum values: {removed}"})
        if added and direction == "response":
            changes.append({"kind": "breaking", "code": "response_enum_added", "location": ctx, "detail": f"Added enum values in response: {added}"})
        elif added:
            changes.append({"kind": "non_breaking", "code": "enum_added", "location": ctx, "detail": f"Added enum values: {added}"})

    if direction == "request":
        if "maxLength" in ns_ and ("maxLength" not in os_ or ns_["maxLength"] < os_["maxLength"]):
            changes.append({"kind": "breaking", "code": "constraint_tightened", "location": ctx, "detail": f"maxLength tightened to {ns_['maxLength']}"})
        if "minimum" in ns_ and ("minimum" not in os_ or ns_["minimum"] > os_["minimum"]):
            changes.append({"kind": "breaking", "code": "constraint_tightened", "location": ctx, "detail": f"minimum raised to {ns_['minimum']}"})
        if "maximum" in ns_ and ("maximum" not in os_ or ns_["maximum"] < os_["maximum"]):
            changes.append({"kind": "breaking", "code": "constraint_tightened", "location": ctx, "detail": f"maximum lowered to {ns_['maximum']}"})

    old_props = os_.get("properties") if isinstance(os_.get("properties"), dict) else {}
    new_props = ns_.get("properties") if isinstance(ns_.get("properties"), dict) else {}
    old_req = set(os_.get("required") or []) if isinstance(os_.get("required"), list) else set()
    new_req = set(ns_.get("required") or []) if isinstance(ns_.get("required"), list) else set()

    if direction == "request":
        newly_req = sorted(new_req - old_req)
        if newly_req:
            changes.append({"kind": "breaking", "code": "required_field_added", "location": ctx, "detail": f"Newly required request fields: {newly_req}"})
    for prop in sorted(set(old_props) - set(new_props)):
        changes.append({
            "kind": "breaking",
            "code": f"{direction}_property_removed",
            "location": f"{ctx}.{prop}",
            "detail": f"Removed {direction} property '{prop}'",
        })
    for prop in sorted(set(new_props) - set(old_props)):
        kind = "breaking" if (direction == "request" and prop in new_req) else "non_breaking"
        changes.append({
            "kind": kind,
            "code": f"{direction}_property_added",
            "location": f"{ctx}.{prop}",
            "detail": f"Added {direction} property '{prop}'",
        })
    for prop in sorted(set(old_props) & set(new_props)):
        _diff_schema(old_doc, new_doc, old_props[prop], new_props[prop], f"{ctx}.{prop}", direction, changes)

    if old_type == "array" and new_type == "array" and os_.get("items") and ns_.get("items"):
        _diff_schema(old_doc, new_doc, os_["items"], ns_["items"], f"{ctx}[]", direction, changes)


def diff_specs(old_spec: Any, new_spec: Any) -> dict[str, Any]:
    """Compare two OpenAPI 3.x specifications and categorize changes."""
    old_doc = _load_spec(old_spec, "old_spec")
    new_doc = _load_spec(new_spec, "new_spec")
    old_paths = old_doc.get("paths") if isinstance(old_doc.get("paths"), dict) else {}
    new_paths = new_doc.get("paths") if isinstance(new_doc.get("paths"), dict) else {}
    changes: list[dict[str, Any]] = []

    old_ops: dict[tuple[str, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    new_ops: dict[tuple[str, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    for pk, pi in old_paths.items():
        if isinstance(pi, dict):
            for m, op in pi.items():
                if m.lower() in _HTTP_METHODS and isinstance(op, dict):
                    old_ops[(pk, m.upper())] = (pi, op)
    for pk, pi in new_paths.items():
        if isinstance(pi, dict):
            for m, op in pi.items():
                if m.lower() in _HTTP_METHODS and isinstance(op, dict):
                    new_ops[(pk, m.upper())] = (pi, op)

    for key in sorted(set(old_ops) - set(new_ops)):
        changes.append({"kind": "breaking", "code": "operation_removed", "location": f"{key[1]} {key[0]}", "detail": "Endpoint operation removed"})
    for key in sorted(set(new_ops) - set(old_ops)):
        changes.append({"kind": "non_breaking", "code": "operation_added", "location": f"{key[1]} {key[0]}", "detail": "New endpoint operation added"})

    for key in sorted(set(old_ops) & set(new_ops)):
        loc = f"{key[1]} {key[0]}"
        o_pi, o_op = old_ops[key]
        n_pi, n_op = new_ops[key]

        if not o_op.get("deprecated") and n_op.get("deprecated"):
            changes.append({"kind": "deprecated", "code": "operation_deprecated", "location": loc, "detail": "Operation marked deprecated"})

        # Parameters
        o_params = _extract_params(old_doc, o_pi, o_op)
        n_params = _extract_params(new_doc, n_pi, n_op)
        for pkey in sorted(set(o_params) - set(n_params)):
            changes.append({"kind": "breaking", "code": "param_removed", "location": loc, "detail": f"Removed {pkey[0]} param '{pkey[1]}'"})
        for pkey in sorted(set(n_params) - set(o_params)):
            req = bool(n_params[pkey].get("required"))
            changes.append({
                "kind": "breaking" if req else "non_breaking",
                "code": "param_added",
                "location": loc,
                "detail": f"Added {'required ' if req else 'optional '}{pkey[0]} param '{pkey[1]}'",
            })
        for pkey in sorted(set(o_params) & set(n_params)):
            op_, np_ = o_params[pkey], n_params[pkey]
            if not op_.get("required") and np_.get("required"):
                changes.append({"kind": "breaking", "code": "param_made_required", "location": loc, "detail": f"{pkey[0]} param '{pkey[1]}' became required"})
            _diff_schema(old_doc, new_doc, op_.get("schema"), np_.get("schema"), f"{loc}:param({pkey[1]})", "request", changes)

        # Request body
        o_rb = _resolve_ref(old_doc, o_op.get("requestBody")) or {}
        n_rb = _resolve_ref(new_doc, n_op.get("requestBody")) or {}
        if not o_rb.get("required") and n_rb.get("required"):
            changes.append({"kind": "breaking", "code": "request_body_required", "location": loc, "detail": "requestBody became required"})
        o_content = o_rb.get("content") if isinstance(o_rb.get("content"), dict) else {}
        n_content = n_rb.get("content") if isinstance(n_rb.get("content"), dict) else {}
        for mt in sorted(set(o_content) - set(n_content)):
            changes.append({"kind": "breaking", "code": "request_media_removed", "location": loc, "detail": f"Removed request media type '{mt}'"})
        for mt in sorted(set(o_content) & set(n_content)):
            _diff_schema(old_doc, new_doc, o_content[mt].get("schema"), n_content[mt].get("schema"), f"{loc}:req[{mt}]", "request", changes)

        # Responses
        o_res = o_op.get("responses") if isinstance(o_op.get("responses"), dict) else {}
        n_res = n_op.get("responses") if isinstance(n_op.get("responses"), dict) else {}
        for code in sorted(set(o_res) - set(n_res)):
            changes.append({"kind": "breaking", "code": "response_code_removed", "location": loc, "detail": f"Removed response status code '{code}'"})
        for code in sorted(set(n_res) - set(o_res)):
            changes.append({"kind": "non_breaking", "code": "response_code_added", "location": loc, "detail": f"Added response status code '{code}'"})
        for code in sorted(set(o_res) & set(n_res)):
            or_ = _resolve_ref(old_doc, o_res[code]) or {}
            nr_ = _resolve_ref(new_doc, n_res[code]) or {}
            orc = or_.get("content") if isinstance(or_.get("content"), dict) else {}
            nrc = nr_.get("content") if isinstance(nr_.get("content"), dict) else {}
            for mt in sorted(set(orc) - set(nrc)):
                changes.append({"kind": "breaking", "code": "response_media_removed", "location": f"{loc}:res[{code}]", "detail": f"Removed response media type '{mt}'"})
            for mt in sorted(set(orc) & set(nrc)):
                _diff_schema(old_doc, new_doc, orc[mt].get("schema"), nrc[mt].get("schema"), f"{loc}:res[{code}][{mt}]", "response", changes)

    breaking = [c for c in changes if c["kind"] == "breaking"]
    non_breaking = [c for c in changes if c["kind"] == "non_breaking"]
    deprecated = [c for c in changes if c["kind"] == "deprecated"]
    impact = "major" if breaking else ("minor" if (non_breaking or deprecated) else "none")

    return {
        "semver_impact": impact,
        "breaking_count": len(breaking),
        "non_breaking_count": len(non_breaking),
        "deprecation_count": len(deprecated),
        "breaking": breaking,
        "non_breaking": non_breaking,
        "deprecated": deprecated,
    }


def classify_semver(old_spec: Any, new_spec: Any) -> dict[str, Any]:
    """Recommend a SemVer bump with risk score based on OpenAPI diff."""
    diff = diff_specs(old_spec, new_spec)
    risk = min(100, diff["breaking_count"] * 25 + diff["deprecation_count"] * 5)
    rationale = (
        f"{diff['breaking_count']} breaking change(s) require a major bump."
        if diff["breaking_count"]
        else (
            f"{diff['non_breaking_count']} additive change(s) and {diff['deprecation_count']} deprecation(s) suggest a minor bump."
            if diff["semver_impact"] == "minor"
            else "No contract changes detected."
        )
    )
    return {
        "recommended_bump": diff["semver_impact"],
        "risk_score": risk,
        "breaking_count": diff["breaking_count"],
        "non_breaking_count": diff["non_breaking_count"],
        "deprecation_count": diff["deprecation_count"],
        "rationale": rationale,
    }


def generate_changelog(old_spec: Any, new_spec: Any, title: str = "API Changelog") -> dict[str, Any]:
    """Render a structured Markdown changelog from an OpenAPI diff."""
    diff = diff_specs(old_spec, new_spec)
    lines = [f"# {title}", "", f"- **SemVer Impact**: `{diff['semver_impact']}`", ""]
    if diff["breaking"]:
        lines.append("## Breaking Changes")
        for c in diff["breaking"]:
            lines.append(f"- `{c['location']}` ({c['code']}): {c['detail']}")
        lines.append("")
    if diff["deprecated"]:
        lines.append("## Deprecations")
        for c in diff["deprecated"]:
            lines.append(f"- `{c['location']}` ({c['code']}): {c['detail']}")
        lines.append("")
    if diff["non_breaking"]:
        lines.append("## Additions & Non-Breaking Changes")
        for c in diff["non_breaking"]:
            lines.append(f"- `{c['location']}` ({c['code']}): {c['detail']}")
        lines.append("")
    if not (diff["breaking"] or diff["deprecated"] or diff["non_breaking"]):
        lines.append("No API contract changes detected.")
    return {"semver_impact": diff["semver_impact"], "markdown": "\n".join(lines).strip() + "\n"}


def audit_security_coverage(spec: Any) -> dict[str, Any]:
    """Audit OpenAPI server URL schemes and operation-level security definitions."""
    doc = _load_spec(spec)
    global_sec = doc.get("security") if isinstance(doc.get("security"), list) else []
    schemes = ((doc.get("components") or {}).get("securitySchemes") or {}) if isinstance(doc.get("components"), dict) else {}
    findings: list[dict[str, str]] = []

    for srv in doc.get("servers", []) if isinstance(doc.get("servers"), list) else []:
        if isinstance(srv, dict):
            url = str(srv.get("url", ""))
            if url.lower().startswith("http://"):
                findings.append({"severity": "high", "location": "servers", "message": f"Plain HTTP server URL detected: {url}"})

    paths = doc.get("paths") if isinstance(doc.get("paths"), dict) else {}
    unprotected_mutating: list[str] = []
    for pk, pi in paths.items():
        if not isinstance(pi, dict):
            continue
        for method, op in pi.items():
            m = method.lower()
            if m not in _HTTP_METHODS or not isinstance(op, dict):
                continue
            eff_sec = op.get("security") if isinstance(op.get("security"), list) else global_sec
            loc = f"{m.upper()} {pk}"
            if m in _MUTATING_METHODS and not eff_sec:
                unprotected_mutating.append(loc)
                findings.append({"severity": "high", "location": loc, "message": "Mutating endpoint lacks security requirement"})
            for req in eff_sec:
                if isinstance(req, dict):
                    for scheme_name in req:
                        if scheme_name not in schemes:
                            findings.append({"severity": "medium", "location": loc, "message": f"Undefined security scheme '{scheme_name}'"})

    return {
        "scheme_count": len(schemes),
        "unprotected_mutating_count": len(unprotected_mutating),
        "unprotected_mutating": unprotected_mutating,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_spec":
            result = validate_spec(payload["spec"])
        elif name == "diff_specs":
            result = diff_specs(payload["old_spec"], payload["new_spec"])
        elif name == "classify_semver":
            result = classify_semver(payload["old_spec"], payload["new_spec"])
        elif name == "generate_changelog":
            result = generate_changelog(payload["old_spec"], payload["new_spec"], title=str(payload.get("title", "API Changelog")))
        elif name == "audit_security_coverage":
            result = audit_security_coverage(payload["spec"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline OpenAPI 3.x validator and diff guard")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
