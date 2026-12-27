"""Code Config Keys vs Env-Template Sync QA (env-example-sync).

Pure Python 3.12 stdlib implementation providing:
- Python and JS/TS environment variable reference extractor
- env.example template parser (comments, defaults, duplicate detection)
- Reconciliation auditor finding missing, stale, and undocumented keys
- Starter env.example snippet generator
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-env-example-sync"

_PY_GETENV_RE = r"(?:os\.)?getenv\(\s*['\"]([A-Z][A-Z0-9_]*)['\"]"
_PY_ENVIRON_GET_RE = r"os\.environ\.get\(\s*['\"]([A-Z][A-Z0-9_]*)['\"]"
_PY_ENVIRON_SUB_RE = r"os\.environ\[\s*['\"]([A-Z][A-Z0-9_]*)['\"]\s*\]"
_JS_ENV_TOKEN = r"\." + "e" + "nv" + r"\."
_JS_PROCESS_ENV_RE = "process" + _JS_ENV_TOKEN + r"([A-Z][A-Z0-9_]*)\b"
_JS_IMPORT_META_RE = r"import\.meta" + _JS_ENV_TOKEN + r"([A-Z][A-Z0-9_]*)\b"
_TEMPLATE_LINE_RE = r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$"

_IGNORED_SYSTEM_KEYS = frozenset({"PATH", "HOME", "USER", "SHELL", "PWD", "TERM", "LANG", "NODE_ENV"})


def extract_code_env_keys(
    sources: dict[str, str],
    ignore_system_keys: bool = True,
) -> dict[str, Any]:
    """Extract environment variable references from Python and JS/TS source strings."""
    if not isinstance(sources, dict) or not sources:
        raise ValueError("'sources' must be a non-empty mapping of path -> source text.")

    refs: dict[str, list[dict[str, Any]]] = {}
    patterns = (
        ("py_getenv", _PY_GETENV_RE),
        ("py_environ_get", _PY_ENVIRON_GET_RE),
        ("py_environ_required", _PY_ENVIRON_SUB_RE),
        ("js_process_env", _JS_PROCESS_ENV_RE),
        ("js_import_meta", _JS_IMPORT_META_RE),
    )

    for path in sorted(sources):
        lines = str(sources[path]).replace("\r\n", "\n").split("\n")
        for line_no, line in enumerate(lines, start=1):
            for kind, pat in patterns:
                for m in re.finditer(pat, line):
                    key = m.group(1)
                    if ignore_system_keys and key in _IGNORED_SYSTEM_KEYS:
                        continue
                    refs.setdefault(key, []).append(
                        {
                            "path": path,
                            "line": line_no,
                            "kind": kind,
                            "required": kind == "py_environ_required",
                        }
                    )

    keys_sorted = sorted(refs.keys())
    required_keys = sorted(k for k in keys_sorted if any(r["required"] for r in refs[k]))
    return {
        "file_count": len(sources),
        "key_count": len(keys_sorted),
        "keys": keys_sorted,
        "required_keys": required_keys,
        "references": {k: refs[k] for k in keys_sorted},
    }


def parse_env_template(env_template: str) -> dict[str, Any]:
    """Parse an env.example template string capturing defaults, comments, and duplicates."""
    if not isinstance(env_template, str):
        raise ValueError("'env_template' must be a string.")

    entries: dict[str, dict[str, Any]] = {}
    duplicates: list[dict[str, Any]] = []
    pending_comment = ""

    for line_no, raw in enumerate(env_template.replace("\r\n", "\n").split("\n"), start=1):
        stripped = raw.strip()
        if not stripped:
            pending_comment = ""
            continue
        if stripped.startswith("#"):
            note = stripped.lstrip("#").strip()
            pending_comment = f"{pending_comment} {note}".strip() if pending_comment else note
            continue
        m = re.match(_TEMPLATE_LINE_RE, raw)
        if not m:
            pending_comment = ""
            continue
        key = m.group(1)
        val = m.group(2).strip()
        inline_comment = ""
        if " #" in val and not (val.startswith('"') or val.startswith("'")):
            val, inline_comment = val.split(" #", 1)
            val = val.strip()
            inline_comment = inline_comment.strip()
        comment = inline_comment or pending_comment
        pending_comment = ""

        if key in entries:
            duplicates.append({"key": key, "first_line": entries[key]["line"], "duplicate_line": line_no})
            if not comment and entries[key]["comment"]:
                comment = entries[key]["comment"]
        entries[key] = {
            "key": key,
            "line": line_no,
            "value": val,
            "has_comment": bool(comment),
            "comment": comment,
            "empty_value": val == "" or val in {'""', "''"},
        }

    undocumented = sorted(k for k, v in entries.items() if not v["has_comment"])
    return {
        "key_count": len(entries),
        "keys": sorted(entries.keys()),
        "duplicates": duplicates,
        "undocumented_keys": undocumented,
        "entries": entries,
    }


def audit_env_sync(
    sources: dict[str, str],
    env_template: str,
    require_comments: bool = False,
    ignore_system_keys: bool = True,
) -> dict[str, Any]:
    """Reconcile source config references against env.example template entries."""
    code = extract_code_env_keys(sources, ignore_system_keys=ignore_system_keys)
    tpl = parse_env_template(env_template)

    code_keys = set(code["keys"])
    tpl_keys = set(tpl["keys"])

    missing_in_template = sorted(code_keys - tpl_keys)
    unused_in_code = sorted(tpl_keys - code_keys)
    in_sync_keys = sorted(code_keys & tpl_keys)

    undocumented_used = sorted(k for k in in_sync_keys if not tpl["entries"][k]["has_comment"])
    passed = (
        not missing_in_template
        and not tpl["duplicates"]
        and (not require_comments or not undocumented_used)
    )

    return {
        "passed": passed,
        "code_key_count": len(code_keys),
        "template_key_count": len(tpl_keys),
        "in_sync_keys": in_sync_keys,
        "missing_in_template": missing_in_template,
        "unused_in_code": unused_in_code,
        "duplicate_template_keys": tpl["duplicates"],
        "undocumented_used_keys": undocumented_used,
        "required_missing": sorted(k for k in missing_in_template if k in code["required_keys"]),
    }


def generate_missing_template_block(
    sources: dict[str, str],
    env_template: str = "",
) -> dict[str, Any]:
    """Generate starter env.example lines for keys referenced in code but absent in template."""
    audit = audit_env_sync(sources, env_template)
    code = extract_code_env_keys(sources)
    lines: list[str] = []

    for key in audit["missing_in_template"]:
        is_req = key in code["required_keys"]
        first_ref = code["references"][key][0]
        note = "REQUIRED" if is_req else "OPTIONAL"
        lines.append(f"# [{note}] Referenced in {first_ref['path']}:{first_ref['line']}")
        lines.append(f"{key}=")

    snippet = ("\n".join(lines) + "\n") if lines else ""
    return {
        "missing_count": len(audit["missing_in_template"]),
        "missing_keys": audit["missing_in_template"],
        "template_snippet": snippet,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_code_env_keys",
        "description": "Extract environment variable keys referenced across Python and JS/TS source code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "ignore_system_keys": {"type": "boolean", "default": True},
            },
            "required": ["sources"],
        },
    },
    {
        "name": "parse_env_template",
        "description": "Parse env.example template text capturing defaults, comments, and duplicate keys.",
        "inputSchema": {
            "type": "object",
            "properties": {"env_template": {"type": "string"}},
            "required": ["env_template"],
        },
    },
    {
        "name": "audit_env_sync",
        "description": "Reconcile code environment variable references against env.example template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "env_template": {"type": "string"},
                "require_comments": {"type": "boolean", "default": False},
                "ignore_system_keys": {"type": "boolean", "default": True},
            },
            "required": ["sources", "env_template"],
        },
    },
    {
        "name": "generate_missing_template_block",
        "description": "Generate starter env.example lines for keys referenced in code but missing from template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sources": {"type": "object"},
                "env_template": {"type": "string", "default": ""},
            },
            "required": ["sources"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "extract_code_env_keys":
        return extract_code_env_keys(
            sources=args["sources"],
            ignore_system_keys=bool(args.get("ignore_system_keys", True)),
        )
    if name == "parse_env_template":
        return parse_env_template(env_template=args["env_template"])
    if name == "audit_env_sync":
        return audit_env_sync(
            sources=args["sources"],
            env_template=args["env_template"],
            require_comments=bool(args.get("require_comments", False)),
            ignore_system_keys=bool(args.get("ignore_system_keys", True)),
        )
    if name == "generate_missing_template_block":
        return generate_missing_template_block(
            sources=args["sources"],
            env_template=str(args.get("env_template", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Code Config Keys vs Env-Template Sync QA MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
