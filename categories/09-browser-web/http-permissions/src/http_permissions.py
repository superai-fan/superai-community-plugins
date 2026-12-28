"""Offline HTTP Permissions-Policy parser, auditor, preset generator, and allow= parity checker."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-http-permissions"

_DIRECTIVE_RE = re.compile(r"^\s*([a-z0-9-]+)\s*=\s*(.+?)\s*$", re.IGNORECASE)
_LIST_RE = re.compile(r"^\(([^)]*)\)$")
_ORIGIN_TOKEN_RE = re.compile(r'"([^"]+)"|([a-zA-Z0-9*._-]+)')

_HIGH_RISK_FEATURES = {
    "camera",
    "microphone",
    "geolocation",
    "usb",
    "serial",
    "hid",
    "bluetooth",
    "midi",
    "display-capture",
    "clipboard-read",
}

_PRESET_LOCKED = (
    "camera",
    "microphone",
    "geolocation",
    "usb",
    "serial",
    "hid",
    "midi",
    "display-capture",
    "payment",
    "autoplay",
    "accelerometer",
    "gyroscope",
    "magnetometer",
    "clipboard-read",
)

_PRESETS: dict[str, dict[str, list[str]]] = {
    "strict": {feat: [] for feat in _PRESET_LOCKED},
    "balanced": {
        **{feat: [] for feat in _PRESET_LOCKED},
        "fullscreen": ["self"],
        "clipboard-write": ["self"],
    },
    "media_app": {
        **{feat: [] for feat in _PRESET_LOCKED},
        "camera": ["self"],
        "microphone": ["self"],
        "display-capture": ["self"],
        "fullscreen": ["self"],
        "autoplay": ["self"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_permissions_policy",
        "description": "Parse an HTTP Permissions-Policy header into directive allowlists and syntax errors.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
    {
        "name": "audit_permissions_policy",
        "description": "Audit Permissions-Policy for wildcards, exposed sensitive APIs, and missing locks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "require_baseline": {"type": "boolean"},
            },
            "required": ["header"],
        },
    },
    {
        "name": "generate_permissions_preset",
        "description": "Generate a Permissions-Policy header string for strict, balanced, or media_app profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
                "overrides": {"type": "object"},
            },
        },
    },
    {
        "name": "check_embed_allow_parity",
        "description": "Check an embedded-frame allow= attribute against the parent Permissions-Policy header.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "header": {"type": "string"},
                "allow_attr": {"type": "string"},
                "frame_origin": {"type": "string"},
            },
            "required": ["header", "allow_attr"],
        },
    },
    {
        "name": "permissions_policy_summary",
        "description": "Run combined parse, risk audit, and baseline recommendations for a Permissions-Policy header.",
        "inputSchema": {
            "type": "object",
            "properties": {"header": {"type": "string"}},
            "required": ["header"],
        },
    },
]


def _parse_policy(header: str) -> dict[str, Any]:
    directives: dict[str, list[str]] = {}
    errors: list[str] = []
    warnings: list[str] = []
    for part in header.split(","):
        raw = part.strip()
        if not raw:
            continue
        m = _DIRECTIVE_RE.match(raw)
        if not m:
            errors.append(f"Malformed Permissions-Policy directive: '{raw}'.")
            continue
        feat = m.group(1).lower()
        val = m.group(2).strip()
        if feat in directives:
            warnings.append(f"Duplicate directive '{feat}'; later value overrides earlier.")
        if val == "*":
            directives[feat] = ["*"]
            continue
        if val == "self":
            directives[feat] = ["self"]
            continue
        lm = _LIST_RE.match(val)
        if not lm:
            errors.append(f"Directive '{feat}' must use allowlist '(...)' or '*': got '{val}'.")
            continue
        inner = lm.group(1).strip()
        if not inner:
            directives[feat] = []
            continue
        tokens = [gm.group(1) if gm.group(1) is not None else gm.group(2) for gm in _ORIGIN_TOKEN_RE.finditer(inner)]
        directives[feat] = tokens
    return {
        "directive_count": len(directives),
        "directives": directives,
        "errors": errors,
        "warnings": warnings,
        "valid": len(errors) == 0,
    }


def _parse_permissions_policy(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    return _parse_policy(header)


def _audit_permissions_policy(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    if not isinstance(header, str):
        raise ValueError("header must be a string")
    require_baseline = bool(args.get("require_baseline", True))
    parsed = _parse_policy(header)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for err in parsed["errors"]:
        findings.append({"code": "syntax_error", "severity": "high", "message": err})
        penalty += 20

    for feat, allowlist in parsed["directives"].items():
        if "*" in allowlist:
            sev = "high" if feat in _HIGH_RISK_FEATURES else "medium"
            findings.append({"code": "wildcard_feature_allow", "severity": sev, "feature": feat, "message": f"Feature '{feat}' allows '*' (any origin)."})
            penalty += 22 if sev == "high" else 10
        for origin in allowlist:
            if origin.lower().startswith("http://"):
                findings.append({"code": "insecure_http_origin", "severity": "high", "feature": feat, "origin": origin, "message": f"Feature '{feat}' allows insecure HTTP origin '{origin}'."})
                penalty += 15
        if feat in _HIGH_RISK_FEATURES and allowlist and "*" not in allowlist:
            findings.append({"code": "sensitive_feature_enabled", "severity": "low", "feature": feat, "allowlist": allowlist, "message": f"Verify sensitive feature '{feat}' requires allowlist {allowlist}."})
            penalty += 3

    if require_baseline:
        missing = [f for f in ("camera", "microphone", "geolocation", "usb") if f not in parsed["directives"]]
        if missing:
            findings.append({"code": "missing_sensitive_locks", "severity": "medium", "missing": missing, "message": f"Sensitive features not explicitly locked down: {', '.join(missing)}."})
            penalty += min(20, len(missing) * 5)

    return {
        "valid": parsed["valid"],
        "directive_count": parsed["directive_count"],
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _generate_permissions_preset(args: dict[str, Any]) -> dict[str, Any]:
    profile = str(args.get("profile", "strict")).strip().lower()
    if profile not in _PRESETS:
        raise ValueError(f"Unknown profile '{profile}'. Supported: {', '.join(sorted(_PRESETS))}")
    policy = {k: list(v) for k, v in _PRESETS[profile].items()}
    overrides = args.get("overrides") or {}
    if not isinstance(overrides, dict):
        raise ValueError("overrides must be an object")
    for feat, allowlist in overrides.items():
        if not isinstance(allowlist, list):
            raise ValueError(f"override for '{feat}' must be a list of origins/'self'")
        policy[str(feat).strip().lower()] = [str(x).strip() for x in allowlist if str(x).strip()]

    parts: list[str] = []
    for feat, allowlist in sorted(policy.items()):
        if not allowlist:
            parts.append(f"{feat}=()")
        else:
            formatted = " ".join(tok if tok in {"self", "*"} else f'"{tok}"' for tok in allowlist)
            parts.append(f"{feat}=({formatted})")
    header = ", ".join(parts)
    return {"profile": profile, "header": header, "directives": policy}


def _check_embed_allow_parity(args: dict[str, Any]) -> dict[str, Any]:
    header = args.get("header")
    allow_attr = args.get("allow_attr")
    if not isinstance(header, str) or not isinstance(allow_attr, str):
        raise ValueError("header and allow_attr must be strings")
    frame_origin = str(args.get("frame_origin", "cross-origin")).strip().lower()
    parsed = _parse_policy(header)
    directives = parsed["directives"]

    issues: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    for item in allow_attr.split(";"):
        tok = item.strip()
        if not tok:
            continue
        feat = tok.split()[0].lower()
        parent_list = directives.get(feat)
        if parent_list is None:
            checked.append({"feature": feat, "status": "unspecified_in_parent"})
            continue
        if not parent_list:
            issues.append({"code": "blocked_by_parent_policy", "feature": feat, "message": f"Embedded allow='{feat}' is denied by parent {feat}=()."})
            checked.append({"feature": feat, "status": "blocked_by_parent"})
        elif "*" in parent_list or frame_origin in [x.lower() for x in parent_list]:
            checked.append({"feature": feat, "status": "allowed"})
        elif parent_list == ["self"] and frame_origin != "self":
            issues.append({"code": "self_only_parent_policy", "feature": feat, "message": f"Parent allows '{feat}' only for 'self', not '{frame_origin}'."})
            checked.append({"feature": feat, "status": "blocked_cross_origin"})
        else:
            checked.append({"feature": feat, "status": "review"})

    return {
        "compatible": len(issues) == 0,
        "checked": checked,
        "issue_count": len(issues),
        "issues": issues,
    }


def _permissions_policy_summary(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_permissions_policy(args)
    audit = _audit_permissions_policy(args)
    preset = _generate_permissions_preset({"profile": "balanced"})
    return {
        "score": audit["score"],
        "valid": parsed["valid"],
        "directive_count": parsed["directive_count"],
        "audit": audit,
        "recommended_balanced_header": preset["header"],
    }


_HANDLERS = {
    "parse_permissions_policy": _parse_permissions_policy,
    "audit_permissions_policy": _audit_permissions_policy,
    "generate_permissions_preset": _generate_permissions_preset,
    "check_embed_allow_parity": _check_embed_allow_parity,
    "permissions_policy_summary": _permissions_policy_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTTP Permissions-Policy auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
