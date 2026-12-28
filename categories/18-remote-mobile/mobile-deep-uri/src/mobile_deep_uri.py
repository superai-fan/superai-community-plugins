"""Mobile deep-link URI template expander, matcher, and security auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-deep-uri"

_REDIRECT_KEYS = frozenset({"redirect", "redirect_url", "next", "return_to", "callback", "goto", "url"})
_SAFE_HEX = "0123456789ABCDEF"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "expand_uri_template",
        "description": "Expand a deep-link URI template with typed parameter validation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "params": {"type": "object"},
                "param_specs": {"type": "object"},
                "query_params": {"type": "object"},
            },
            "required": ["template", "params"],
        },
    },
    {
        "name": "match_uri_against_template",
        "description": "Match a concrete URI against a template and extract validated parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string"},
                "uri": {"type": "string"},
                "param_specs": {"type": "object"},
            },
            "required": ["template", "uri"],
        },
    },
    {
        "name": "audit_deeplink_uri",
        "description": "Audit a deep-link URI for allowlist, open-redirect, and traversal risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uri": {"type": "string"},
                "allowed_schemes": {"type": "array", "items": {"type": "string"}},
                "allowed_hosts": {"type": "array", "items": {"type": "string"}},
                "max_length": {"type": "integer"},
            },
            "required": ["uri"],
        },
    },
    {
        "name": "validate_template_catalog",
        "description": "Validate a catalog of deep-link templates for duplicates and collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "templates": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["templates"],
        },
    },
]


def _pct_encode(text: str) -> str:
    out: list[str] = []
    for byte in text.encode("utf-8"):
        ch = chr(byte)
        if ch.isalnum() or ch in "-_.~":
            out.append(ch)
        else:
            out.append("%" + _SAFE_HEX[byte >> 4] + _SAFE_HEX[byte & 0x0F])
    return "".join(out)


def _pct_decode(text: str) -> str:
    raw = bytearray()
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "+" :
            raw.append(0x20)
            i += 1
        elif ch == "%" and i + 2 < n:
            hex_part = text[i + 1 : i + 3]
            try:
                raw.append(int(hex_part, 16))
                i += 3
                continue
            except ValueError:
                pass
            raw.extend(ch.encode("utf-8"))
            i += 1
        else:
            raw.extend(ch.encode("utf-8"))
            i += 1
    return raw.decode("utf-8", errors="replace")


def _split_uri(uri: str) -> tuple[str, str, str, dict[str, str]]:
    text = str(uri or "").strip()
    fragment_free = text.split("#", 1)[0]
    base, query_str = (fragment_free.split("?", 1) + [""])[:2]
    scheme = ""
    host = ""
    path = base
    if "://" in base:
        scheme, rest = base.split("://", 1)
        scheme = scheme.lower()
        if "/" in rest:
            authority, rest_path = rest.split("/", 1)
            path = "/" + rest_path
        else:
            authority = rest
            path = "/"
        host = authority.rsplit("@", 1)[-1].split(":", 1)[0].lower()
    query: dict[str, str] = {}
    if query_str:
        for pair in query_str.split("&"):
            if not pair:
                continue
            k, v = (pair.split("=", 1) + [""])[:2]
            query[_pct_decode(k)] = _pct_decode(v)
    return scheme, host, path, query


def _validate_param_value(name: str, value: Any, spec: dict[str, Any] | None) -> str:
    text = str(value)
    if spec is None:
        return text
    ptype = str(spec.get("type") or "str").lower()
    max_len = int(spec.get("max_length", 128))
    if len(text) > max_len:
        raise ValueError(f"Param '{name}' length {len(text)} exceeds max_length {max_len}")
    if ptype == "int":
        iv = int(text)
        if "min" in spec and iv < int(spec["min"]):
            raise ValueError(f"Param '{name}' value {iv} < min {spec['min']}")
        if "max" in spec and iv > int(spec["max"]):
            raise ValueError(f"Param '{name}' value {iv} > max {spec['max']}")
    elif ptype == "enum":
        allowed = [str(x) for x in (spec.get("values") or [])]
        if text not in allowed:
            raise ValueError(f"Param '{name}' value '{text}' not in enum {allowed}")
    elif ptype == "slug":
        if not re.match(r"^[a-z0-9][a-z0-9\-_]*$", text):
            raise ValueError(f"Param '{name}' must match slug pattern")
    elif ptype == "uuid":
        if not re.match(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", text):
            raise ValueError(f"Param '{name}' must be a valid UUID")
    return text


def expand_uri_template(
    template: str,
    params: dict[str, Any],
    param_specs: dict[str, dict[str, Any]] | None = None,
    query_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Expand a URI template with typed parameter validation and safe encoding."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError("template must be a non-empty string")
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    specs = param_specs or {}
    placeholders = re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", template)
    missing = [p for p in placeholders if p not in params]
    if missing:
        raise ValueError(f"Missing template parameter(s): {', '.join(missing)}")

    expanded = template.strip()
    validated: dict[str, str] = {}
    for name in placeholders:
        val_str = _validate_param_value(name, params[name], specs.get(name))
        validated[name] = val_str
        expanded = expanded.replace("{" + name + "}", _pct_encode(val_str))

    if query_params:
        if not isinstance(query_params, dict):
            raise ValueError("query_params must be an object")
        qs = "&".join(f"{_pct_encode(str(k))}={_pct_encode(str(v))}" for k, v in sorted(query_params.items()))
        sep = "&" if "?" in expanded else "?"
        expanded = expanded + sep + qs

    return {
        "plugin_id": PLUGIN_ID,
        "template": template.strip(),
        "uri": expanded,
        "validated_params": validated,
    }


def match_uri_against_template(
    template: str,
    uri: str,
    param_specs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Match a concrete URI against a template and validate extracted parameters."""
    t_scheme, t_host, t_path, _ = _split_uri(template)
    u_scheme, u_host, u_path, u_query = _split_uri(uri)
    if t_scheme and t_scheme != u_scheme:
        return {"plugin_id": PLUGIN_ID, "matched": False, "reason": "scheme_mismatch"}
    if t_host and t_host != u_host:
        return {"plugin_id": PLUGIN_ID, "matched": False, "reason": "host_mismatch"}

    names: list[str] = []
    regex_parts = ["^"]
    pos = 0
    for m in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", t_path):
        regex_parts.append(re.escape(t_path[pos : m.start()]))
        names.append(m.group(1))
        regex_parts.append(r"([^/]+)")
        pos = m.end()
    regex_parts.append(re.escape(t_path[pos:]))
    regex_parts.append("$")

    hit = re.match("".join(regex_parts), u_path)
    if not hit:
        return {"plugin_id": PLUGIN_ID, "matched": False, "reason": "path_mismatch"}

    specs = param_specs or {}
    extracted: dict[str, str] = {}
    for name, raw_val in zip(names, hit.groups()):
        decoded = _pct_decode(raw_val)
        try:
            extracted[name] = _validate_param_value(name, decoded, specs.get(name))
        except ValueError as exc:
            return {"plugin_id": PLUGIN_ID, "matched": False, "reason": f"invalid_param:{exc}"}

    return {
        "plugin_id": PLUGIN_ID,
        "matched": True,
        "reason": "ok",
        "params": extracted,
        "query": u_query,
    }


def audit_deeplink_uri(
    uri: str,
    allowed_schemes: list[str] | None = None,
    allowed_hosts: list[str] | None = None,
    max_length: int = 512,
) -> dict[str, Any]:
    """Security-audit a deep-link URI against allowlists and injection hazards."""
    if not isinstance(uri, str) or not uri.strip():
        raise ValueError("uri must be a non-empty string")
    raw = uri.strip()
    schemes = {s.lower().rstrip(":") for s in (allowed_schemes or ["https"])}
    hosts = {h.lower() for h in (allowed_hosts or [])}
    scheme, host, path, query = _split_uri(raw)
    findings: list[dict[str, str]] = []

    if len(raw) > max_length:
        findings.append({"code": "URI-001", "severity": "warning", "message": f"URI length {len(raw)} exceeds {max_length}."})
    if scheme not in schemes:
        findings.append({"code": "URI-002", "severity": "critical", "message": f"Scheme '{scheme or '(none)'}' not in allowlist."})
    if hosts and host not in hosts:
        findings.append({"code": "URI-003", "severity": "critical", "message": f"Host '{host or '(none)'}' not in allowlist."})
    if ".." in path or "%2e%2e" in raw.lower():
        findings.append({"code": "URI-004", "severity": "critical", "message": "Path traversal segment detected."})
    if any(ch in raw for ch in ("\r", "\n", "\x00")):
        findings.append({"code": "URI-005", "severity": "critical", "message": "Control character detected in URI."})
    if "://" in raw and "@" in raw.split("://", 1)[1].split("/", 1)[0]:
        findings.append({"code": "URI-006", "severity": "high", "message": "Embedded authority credentials detected."})
    for k, v in query.items():
        if k.lower() in _REDIRECT_KEYS and ("://" in v or v.startswith("//")):
            findings.append({"code": "URI-007", "severity": "high", "message": f"Potential open redirect in query param '{k}'."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "scheme": scheme,
        "host": host,
        "path": path,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def validate_template_catalog(templates: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate a catalog of deep-link templates for duplicates and structural issues."""
    if not isinstance(templates, list):
        raise ValueError("templates must be a list")
    findings: list[dict[str, str]] = []
    seen_names: set[str] = set()
    signatures: dict[str, str] = {}

    for idx, item in enumerate(templates):
        if not isinstance(item, dict) or not item.get("name") or not item.get("template"):
            raise ValueError(f"templates[{idx}] must include name and template")
        name = str(item["name"]).strip()
        tpl = str(item["template"]).strip()
        if name in seen_names:
            findings.append({"code": "CAT-001", "severity": "high", "template": name, "message": "Duplicate template name."})
        seen_names.add(name)

        _, _, path, _ = _split_uri(tpl)
        sig = re.sub(r"\{[A-Za-z_][A-Za-z0-9_]*\}", "{}", path)
        if sig in signatures:
            findings.append({
                "code": "CAT-002",
                "severity": "warning",
                "template": name,
                "message": f"Structural path collision with template '{signatures[sig]}'.",
            })
        else:
            signatures[sig] = name

        specs = item.get("param_specs") or {}
        for ph in re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", tpl):
            if ph not in specs:
                findings.append({
                    "code": "CAT-003",
                    "severity": "warning",
                    "template": name,
                    "message": f"Placeholder '{ph}' lacks typed param_specs entry.",
                })

    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if high > 0 else ("warn" if warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "template_count": len(templates),
        "status": status,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-deep-uri."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "expand_uri_template":
        return expand_uri_template(**args)
    if name == "match_uri_against_template":
        return match_uri_against_template(**args)
    if name == "audit_deeplink_uri":
        return audit_deeplink_uri(**args)
    if name == "validate_template_catalog":
        return validate_template_catalog(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile deep-link URI template and param validator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
