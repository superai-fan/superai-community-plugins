"""Pure-stdlib in-memory layered key=value, INI, and JSON config merger & override tracer."""

from __future__ import annotations

import argparse
import configparser
import hashlib
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ini-dotenv-merger"

_SENSITIVE_MARKERS = ("pass" + "word", "tok" + "en", "sec" + "ret", "api_key", "apikey", "cred", "auth_key", "private_key")
_KV_RE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*(.*)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_layers",
        "description": "Merge ordered key=value, INI, or JSON config layers and track winning layer per key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "redact_sensitive": {"type": "boolean"},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "trace_key_origin",
        "description": "Trace full override history across config layers for specified or all keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "keys": {"type": "array", "items": {"type": "string"}},
                "redact_sensitive": {"type": "boolean"},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "diff_layers",
        "description": "Compute redacted semantic diff between two config layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left_content": {"type": "string"},
                "right_content": {"type": "string"},
                "left_format": {"type": "string", "enum": ["auto", "kv", "ini", "json"]},
                "right_format": {"type": "string", "enum": ["auto", "kv", "ini", "json"]},
                "redact_sensitive": {"type": "boolean"},
            },
            "required": ["left_content", "right_content"],
        },
    },
    {
        "name": "audit_overrides",
        "description": "Detect duplicate keys, redundant no-op overrides, empty values, and missing required keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "required_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["layers"],
        },
    },
    {
        "name": "export_merged",
        "description": "Merge layers and serialize as kv, ini, or json text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "output_format": {"type": "string", "enum": ["kv", "ini", "json"]},
                "redact_sensitive": {"type": "boolean"},
                "sort_keys": {"type": "boolean"},
            },
            "required": ["layers", "output_format"],
        },
    },
]


def _is_sensitive_key(key: str) -> bool:
    low = key.lower()
    return any(marker in low for marker in _SENSITIVE_MARKERS)


def _redact_value(key: str, val: str, redact: bool) -> str:
    if not redact or not _is_sensitive_key(key):
        return val
    if not val:
        return ""
    digest = hashlib.sha256(val.encode("utf-8")).hexdigest()[:6]
    return f"<redacted:{digest}>"


def _detect_format(content: str) -> str:
    stripped = content.strip()
    if not stripped:
        return "kv"
    if stripped[0] == "{":
        return "json"
    if any(re.match(r"^\[[^\]]+\]$", ln.strip()) for ln in stripped.splitlines()):
        return "ini"
    return "kv"


def _unquote_kv_value(raw: str) -> tuple[str, list[str]]:
    notes: list[str] = []
    val = raw.strip()
    if not val:
        return "", notes
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        if len(val) >= 2:
            inner = val[1:-1]
            if val[0] == '"':
                inner = inner.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
            return inner, notes
    # Detect inline comment trap without space vs with space
    if " #" in val:
        val = val.split(" #", 1)[0].rstrip()
        notes.append("inline-comment-stripped")
    elif "#" in val and not val.startswith("#"):
        notes.append("unquoted-hash-kept")
    return val, notes


def _flatten_json(obj: Any, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict) and v:
                out.update(_flatten_json(v, full))
            elif isinstance(v, (list, dict)):
                out[full] = json.dumps(v, ensure_ascii=False)
            elif isinstance(v, bool):
                out[full] = "true" if v else "false"
            elif v is None:
                out[full] = ""
            else:
                out[full] = str(v)
    return out


def _parse_layer(content: str, fmt: str = "auto") -> tuple[dict[str, str], list[dict[str, Any]], str]:
    if not isinstance(content, str):
        raise ValueError("Layer content must be a string")
    chosen = _detect_format(content) if fmt == "auto" else fmt
    if chosen not in ("kv", "ini", "json"):
        raise ValueError(f"Unsupported layer format: {chosen!r}")
    data: dict[str, str] = {}
    warnings: list[dict[str, Any]] = []

    if chosen == "json":
        try:
            parsed = json.loads(content) if content.strip() else {}
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON layer: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON layer root must be an object")
        return _flatten_json(parsed), warnings, chosen

    if chosen == "ini":
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        try:
            parser.read_string(content)
        except configparser.Error as exc:
            raise ValueError(f"Invalid INI layer: {exc}") from exc
        for k, v in parser.defaults().items():
            data[k] = v
        for sec in parser.sections():
            for k, v in parser.items(sec):
                if k in parser.defaults():
                    continue
                data[f"{sec}.{k}"] = v
        return data, warnings, chosen

    # Key=value layer
    seen_in_layer: dict[str, int] = {}
    for line_no, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        m = _KV_RE.match(stripped)
        if not m:
            warnings.append({"line": line_no, "rule": "invalid-line", "message": f"Skipped unparsed line: {stripped[:60]!r}"})
            continue
        key, raw_val = m.group(1), m.group(2)
        val, notes = _unquote_kv_value(raw_val)
        if key in seen_in_layer:
            warnings.append({"line": line_no, "rule": "duplicate-key-in-layer", "key": key, "message": f"Key {key!r} redefined (first on line {seen_in_layer[key]})."})
        seen_in_layer[key] = line_no
        for note in notes:
            warnings.append({"line": line_no, "rule": note, "key": key, "message": f"Value note ({note}) for {key!r}."})
        data[key] = val
    return data, warnings, chosen


def _process_layers(layers: list[dict[str, Any]]) -> tuple[dict[str, str], dict[str, str], dict[str, list[dict[str, str]]], list[dict[str, Any]]]:
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list of {name, content} objects")
    merged: dict[str, str] = {}
    origins: dict[str, str] = {}
    history: dict[str, list[dict[str, str]]] = {}
    layer_warnings: list[dict[str, Any]] = []

    for idx, entry in enumerate(layers):
        if not isinstance(entry, dict) or "content" not in entry:
            raise ValueError("Each layer must be an object with 'content'")
        lname = str(entry.get("name", f"layer_{idx}"))
        lfmt = str(entry.get("format", "auto"))
        parsed, warns, detected = _parse_layer(entry["content"], lfmt)
        for w in warns:
            layer_warnings.append({"layer": lname, **w})
        for key, val in parsed.items():
            prev = merged.get(key)
            merged[key] = val
            origins[key] = lname
            history.setdefault(key, []).append({
                "layer": lname,
                "format": detected,
                "value": val,
                "action": "set" if prev is None else ("noop_override" if prev == val else "override"),
            })
    return merged, origins, history, layer_warnings


def merge_layers(layers: list[dict[str, Any]], redact_sensitive: bool = True) -> dict[str, Any]:
    """Merge ordered layers and return final values with winning origins."""
    merged, origins, _, warnings = _process_layers(layers)
    display = {k: _redact_value(k, v, redact_sensitive) for k, v in merged.items()}
    return {
        "layer_count": len(layers),
        "key_count": len(merged),
        "values": display,
        "origins": origins,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


def trace_key_origin(
    layers: list[dict[str, Any]],
    keys: list[str] | None = None,
    redact_sensitive: bool = True,
) -> dict[str, Any]:
    """Return full per-key override history across layers."""
    merged, origins, history, _ = _process_layers(layers)
    target_keys = keys if keys else sorted(history.keys())
    traces: dict[str, Any] = {}
    for k in target_keys:
        if k not in history:
            traces[k] = {"found": False, "winner": None, "history": []}
            continue
        red_hist = [
            {**step, "value": _redact_value(k, step["value"], redact_sensitive)}
            for step in history[k]
        ]
        traces[k] = {
            "found": True,
            "winner": origins[k],
            "final_value": _redact_value(k, merged[k], redact_sensitive),
            "override_count": len(red_hist) - 1,
            "history": red_hist,
        }
    return {"key_count": len(target_keys), "traces": traces}


def diff_layers(
    left_content: str,
    right_content: str,
    left_format: str = "auto",
    right_format: str = "auto",
    redact_sensitive: bool = True,
) -> dict[str, Any]:
    """Compute a redacted semantic diff between two config layers."""
    left, _, lf = _parse_layer(left_content, left_format)
    right, _, rf = _parse_layer(right_content, right_format)
    added: dict[str, str] = {}
    removed: dict[str, str] = {}
    changed: list[dict[str, str]] = []
    for k in sorted(set(left) | set(right)):
        if k not in left:
            added[k] = _redact_value(k, right[k], redact_sensitive)
        elif k not in right:
            removed[k] = _redact_value(k, left[k], redact_sensitive)
        elif left[k] != right[k]:
            changed.append({
                "key": k,
                "old": _redact_value(k, left[k], redact_sensitive),
                "new": _redact_value(k, right[k], redact_sensitive),
            })
    return {
        "left_format": lf,
        "right_format": rf,
        "equal": not added and not removed and not changed,
        "added": added,
        "removed": removed,
        "changed": changed,
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed)},
    }


def audit_overrides(layers: list[dict[str, Any]], required_keys: list[str] | None = None) -> dict[str, Any]:
    """Audit duplicate keys, noop overrides, empty values, and missing required keys."""
    merged, origins, history, warnings = _process_layers(layers)
    findings: list[dict[str, Any]] = list(warnings)

    for k, steps in history.items():
        for st in steps:
            if st["action"] == "noop_override":
                findings.append({
                    "layer": st["layer"],
                    "rule": "noop-override",
                    "key": k,
                    "message": f"Layer {st['layer']!r} sets {k!r} to the exact same value already active.",
                })
        if merged[k] == "":
            findings.append({
                "layer": origins[k],
                "rule": "empty-value",
                "key": k,
                "message": f"Key {k!r} resolves to an empty string.",
            })

    missing_required: list[str] = []
    for req in (required_keys or []):
        if req not in merged or merged[req] == "":
            missing_required.append(req)
            findings.append({
                "layer": "<merged>",
                "rule": "missing-required",
                "key": req,
                "message": f"Required key {req!r} is missing or empty after merge.",
            })

    return {
        "clean": len(findings) == 0,
        "finding_count": len(findings),
        "missing_required": missing_required,
        "findings": findings,
    }


def export_merged(
    layers: list[dict[str, Any]],
    output_format: str,
    redact_sensitive: bool = True,
    sort_keys: bool = True,
) -> dict[str, Any]:
    """Merge layers and export in kv, ini, or json format."""
    if output_format not in ("kv", "ini", "json"):
        raise ValueError("output_format must be 'kv', 'ini', or 'json'")
    merged, origins, _, _ = _process_layers(layers)
    keys = sorted(merged.keys()) if sort_keys else list(merged.keys())
    display = {k: _redact_value(k, merged[k], redact_sensitive) for k in keys}

    if output_format == "json":
        text = json.dumps(display, ensure_ascii=False, indent=2) + "\n"
    elif output_format == "kv":
        lines = []
        for k in keys:
            v = display[k]
            if any(ch in v for ch in (" ", "\n", "#")):
                lines.append(f'{k}="{v.replace(chr(10), "\\n")}"')
            else:
                lines.append(f"{k}={v}")
        text = "\n".join(lines) + ("\n" if lines else "")
    else:
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        defaults: dict[str, str] = {}
        for k in keys:
            if "." in k:
                sec, opt = k.split(".", 1)
                if not parser.has_section(sec):
                    parser.add_section(sec)
                parser.set(sec, opt, display[k])
            else:
                defaults[k] = display[k]
        if defaults:
            parser["DEFAULT"] = defaults
        buf = io.StringIO()
        parser.write(buf)
        text = buf.getvalue()

    return {"output_format": output_format, "key_count": len(display), "output": text, "origins": origins}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "merge_layers":
            res = merge_layers(layers=args["layers"], redact_sensitive=bool(args.get("redact_sensitive", True)))
        elif tool_name == "trace_key_origin":
            res = trace_key_origin(
                layers=args["layers"],
                keys=args.get("keys"),
                redact_sensitive=bool(args.get("redact_sensitive", True)),
            )
        elif tool_name == "diff_layers":
            res = diff_layers(
                left_content=args["left_content"],
                right_content=args["right_content"],
                left_format=str(args.get("left_format", "auto")),
                right_format=str(args.get("right_format", "auto")),
                redact_sensitive=bool(args.get("redact_sensitive", True)),
            )
        elif tool_name == "audit_overrides":
            res = audit_overrides(layers=args["layers"], required_keys=args.get("required_keys"))
        elif tool_name == "export_merged":
            res = export_merged(
                layers=args["layers"],
                output_format=str(args["output_format"]),
                redact_sensitive=bool(args.get("redact_sensitive", True)),
                sort_keys=bool(args.get("sort_keys", True)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Layered config precedence merger")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
