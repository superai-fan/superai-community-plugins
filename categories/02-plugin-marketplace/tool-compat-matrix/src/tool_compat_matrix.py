"""Pure-stdlib cross-host plugin compatibility matrix evaluator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-compat-matrix"

KNOWN_HOSTS: tuple[str, ...] = ("superai", "mcp", "dsh", "skill_md")
KNOWN_MODES: tuple[str, ...] = ("local_bridge", "cloud_mcp", "hybrid", "skill_md")

_HOST_RULES: dict[str, dict[str, Any]] = {
    "superai": {
        "allowed_modes": {"local_bridge", "cloud_mcp", "hybrid", "skill_md"},
        "required_fields": ("id", "execution_mode", "compat"),
        "forbidden_capabilities": set(),
        "recommended_artifacts": ("superai-plugin.json", "src/__init__.py", "README.md", "LICENSE"),
    },
    "mcp": {
        "allowed_modes": {"local_bridge", "cloud_mcp", "hybrid", "skill_md"},
        "required_fields": ("id", "execution_mode"),
        "forbidden_capabilities": set(),
        "recommended_artifacts": ("TOOL_SPEC", "inputSchema", "handle_tool"),
    },
    "dsh": {
        "allowed_modes": {"local_bridge", "cloud_mcp", "hybrid", "skill_md"},
        "required_fields": ("id", "execution_mode", "compat"),
        "forbidden_capabilities": {"unrestricted_shell"},
        "recommended_artifacts": ("main(--list-tools/--tool/--args)", "handle_tool"),
    },
    "skill_md": {
        "allowed_modes": {"skill_md", "hybrid"},
        "required_fields": ("id", "execution_mode"),
        "forbidden_capabilities": {"native_binary"},
        "recommended_artifacts": ("SKILL.md", "YAML frontmatter", "workflow section"),
    },
}

_MODE_CAPABILITY_EXPECTATIONS: dict[str, dict[str, set[str]]] = {
    "local_bridge": {"discouraged": {"outbound_http", "public_webhook"}, "expected": set()},
    "cloud_mcp": {"discouraged": {"raw_local_fs", "desktop_gui"}, "expected": set()},
    "hybrid": {"discouraged": set(), "expected": set()},
    "skill_md": {"discouraged": {"native_binary", "persistent_daemon"}, "expected": set()},
}

_STDLIB_INTRODUCED: dict[str, tuple[int, int]] = {
    "zoneinfo": (3, 9),
    "graphlib": (3, 9),
    "tomllib": (3, 11),
    "exception_group": (3, 11),
    "taskgroup": (3, 11),
    "type_statement": (3, 12),
    "override_decorator": (3, 12),
    "itertools_batched": (3, 12),
    "pathlib_walk": (3, 12),
}

_PY_SPEC_RE = re.compile(r"^(>=|<=|!=|==|>|<)\s*(\d+)\.(\d+)(?:\.(\d+))?$")
_PY_VER_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_compat_declaration",
        "description": "Validate a plugin manifest's compat targets, execution_mode, and declared capabilities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "capabilities": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "evaluate_compat_matrix",
        "description": "Evaluate one or more plugin manifests against target host profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "array", "items": {"type": "object"}},
                "target_hosts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["manifests"],
        },
    },
    {
        "name": "detect_mode_mismatches",
        "description": "Detect mismatches between execution_mode, compat targets, and runtime capabilities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "capabilities": {"type": "array", "items": {"type": "string"}},
                "artifacts": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "generate_migration_checklist",
        "description": "Generate an actionable migration checklist to support a target host or execution mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "target_host": {"type": "string", "enum": list(KNOWN_HOSTS)},
                "target_mode": {"type": "string", "enum": list(KNOWN_MODES)},
            },
            "required": ["manifest", "target_host"],
        },
    },
    {
        "name": "check_python_runtime_matrix",
        "description": "Check python_requires and stdlib feature requirements against candidate Python versions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "python_requires": {"type": "string"},
                "stdlib_features": {"type": "array", "items": {"type": "string"}},
                "candidates": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def validate_compat_declaration(
    manifest: dict[str, Any],
    capabilities: list[str] | None = None,
) -> dict[str, Any]:
    """Validate host compatibility declarations in a plugin manifest."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    errors: list[str] = []
    warnings: list[str] = []

    compat = manifest.get("compat")
    if not isinstance(compat, list) or not compat:
        errors.append("compat must be a non-empty list of host identifiers")
        compat_list: list[str] = []
    else:
        compat_list = [str(h).strip() for h in compat]
        if len(set(compat_list)) != len(compat_list):
            warnings.append("compat contains duplicate entries")
        unknown = [h for h in compat_list if h not in KNOWN_HOSTS]
        if unknown:
            errors.append(f"Unknown compat host(s): {', '.join(unknown)}")

    mode = str(manifest.get("execution_mode", "")).strip()
    if mode not in KNOWN_MODES:
        errors.append(f"Invalid execution_mode: {mode!r}")

    if "skill_md" in compat_list and mode not in _HOST_RULES["skill_md"]["allowed_modes"]:
        errors.append(f"Host 'skill_md' requires execution_mode in {sorted(_HOST_RULES['skill_md']['allowed_modes'])}, got {mode!r}")
    if mode == "skill_md" and "skill_md" not in compat_list:
        warnings.append("execution_mode is 'skill_md' but 'skill_md' is omitted from compat")

    caps = {str(c).strip().lower() for c in (capabilities or manifest.get("capabilities") or [])}
    for host in compat_list:
        rule = _HOST_RULES.get(host)
        if not rule:
            continue
        for req_key in rule["required_fields"]:
            if req_key not in manifest or manifest[req_key] in (None, "", []):
                errors.append(f"Missing required field '{req_key}' for host '{host}'")
        forbid = sorted(caps & rule["forbidden_capabilities"])
        if forbid:
            errors.append(f"Host '{host}' forbids capabilities: {', '.join(forbid)}")

    return {
        "plugin_id": manifest.get("id", "unknown"),
        "valid": len(errors) == 0,
        "compat": compat_list,
        "execution_mode": mode,
        "errors": errors,
        "warnings": warnings,
    }


def _evaluate_single_host(manifest: dict[str, Any], host: str) -> dict[str, Any]:
    if host not in _HOST_RULES:
        return {"host": host, "status": "unsupported", "blockers": [f"Unknown host '{host}'"], "notes": []}
    rule = _HOST_RULES[host]
    blockers: list[str] = []
    notes: list[str] = []
    compat = list(manifest.get("compat") or [])
    mode = str(manifest.get("execution_mode", "")).strip()
    caps = {str(c).strip().lower() for c in (manifest.get("capabilities") or [])}

    for field in rule["required_fields"]:
        if not manifest.get(field):
            blockers.append(f"missing_field:{field}")
    if mode not in rule["allowed_modes"]:
        blockers.append(f"mode_incompatible:{mode}")
    forbid = sorted(caps & rule["forbidden_capabilities"])
    if forbid:
        blockers.append(f"forbidden_capabilities:{','.join(forbid)}")
    if host not in compat:
        notes.append(f"not_declared_in_compat:{host}")

    if blockers:
        status = "unsupported"
    elif notes:
        status = "partial"
    else:
        status = "supported"
    return {"host": host, "status": status, "blockers": blockers, "notes": notes}


def evaluate_compat_matrix(
    manifests: list[dict[str, Any]],
    target_hosts: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate a list of plugin manifests across target hosts."""
    if not isinstance(manifests, list):
        raise ValueError("manifests must be a list of objects")
    hosts = list(target_hosts) if target_hosts else list(KNOWN_HOSTS)
    rows: list[dict[str, Any]] = []
    summary = {h: {"supported": 0, "partial": 0, "unsupported": 0} for h in hosts}

    for manifest in manifests:
        if not isinstance(manifest, dict):
            raise ValueError("Each manifest entry must be an object")
        pid = str(manifest.get("id", "unknown"))
        host_results: dict[str, dict[str, Any]] = {}
        for host in hosts:
            cell = _evaluate_single_host(manifest, host)
            host_results[host] = cell
            summary[host][cell["status"]] += 1
        rows.append({
            "plugin_id": pid,
            "execution_mode": manifest.get("execution_mode", ""),
            "hosts": host_results,
        })

    return {
        "total_plugins": len(manifests),
        "target_hosts": hosts,
        "summary": summary,
        "matrix": rows,
    }


def detect_mode_mismatches(
    manifest: dict[str, Any],
    capabilities: list[str] | None = None,
    artifacts: list[str] | None = None,
) -> dict[str, Any]:
    """Detect protocol/mode/capability mismatches for a single plugin."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    mode = str(manifest.get("execution_mode", "")).strip()
    compat = list(manifest.get("compat") or [])
    caps = {str(c).strip().lower() for c in (capabilities or manifest.get("capabilities") or [])}
    present = {str(a).strip() for a in (artifacts or [])}
    mismatches: list[dict[str, str]] = []

    if mode not in KNOWN_MODES:
        mismatches.append({"kind": "invalid_mode", "severity": "error", "detail": f"Unknown mode: {mode}"})
    else:
        discouraged = sorted(caps & _MODE_CAPABILITY_EXPECTATIONS[mode]["discouraged"])
        for cap in discouraged:
            mismatches.append({
                "kind": "mode_capability_mismatch",
                "severity": "warning",
                "detail": f"Capability '{cap}' is discouraged under execution_mode '{mode}'",
            })

    if "skill_md" in compat and present and "SKILL.md" not in present:
        mismatches.append({
            "kind": "missing_artifact",
            "severity": "error",
            "detail": "compat includes 'skill_md' but SKILL.md artifact is missing",
        })
    if mode == "skill_md" and present and "SKILL.md" not in present:
        mismatches.append({
            "kind": "missing_artifact",
            "severity": "error",
            "detail": "execution_mode is 'skill_md' but SKILL.md artifact is missing",
        })
    if "mcp" in compat and present and "src/__init__.py" not in present:
        mismatches.append({
            "kind": "missing_artifact",
            "severity": "warning",
            "detail": "compat includes 'mcp' without src/__init__.py entry point",
        })
    if mode == "local_bridge" and "outbound_http" in caps:
        mismatches.append({
            "kind": "isolation_violation",
            "severity": "error",
            "detail": "local_bridge plugins should stay offline; move to cloud_mcp or hybrid",
        })

    error_count = sum(1 for m in mismatches if m["severity"] == "error")
    return {
        "plugin_id": manifest.get("id", "unknown"),
        "execution_mode": mode,
        "compatible": error_count == 0,
        "error_count": error_count,
        "warning_count": len(mismatches) - error_count,
        "mismatches": mismatches,
    }


def generate_migration_checklist(
    manifest: dict[str, Any],
    target_host: str,
    target_mode: str | None = None,
) -> dict[str, Any]:
    """Generate a concrete checklist to migrate a plugin to a target host or mode."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    if target_host not in _HOST_RULES:
        raise ValueError(f"Unsupported target_host: {target_host!r}")
    rule = _HOST_RULES[target_host]
    cur_mode = str(manifest.get("execution_mode", "")).strip()
    desired_mode = target_mode or (cur_mode if cur_mode in rule["allowed_modes"] else sorted(rule["allowed_modes"])[0])
    if desired_mode not in KNOWN_MODES:
        raise ValueError(f"Unsupported target_mode: {desired_mode!r}")

    steps: list[dict[str, str]] = []
    if desired_mode != cur_mode:
        steps.append({
            "id": "update_mode",
            "priority": "high",
            "action": f"Change execution_mode from '{cur_mode or 'unset'}' to '{desired_mode}'.",
        })
    compat = list(manifest.get("compat") or [])
    if target_host not in compat:
        steps.append({
            "id": "update_compat",
            "priority": "high",
            "action": f"Add '{target_host}' to superai-plugin.json compat array.",
        })
    for field in rule["required_fields"]:
        if not manifest.get(field):
            steps.append({
                "id": f"add_field_{field}",
                "priority": "high",
                "action": f"Populate required manifest field '{field}'.",
            })
    for artifact in rule["recommended_artifacts"]:
        steps.append({
            "id": f"verify_{artifact.split('(')[0].replace('/', '_').replace('.', '_').lower()}",
            "priority": "medium",
            "action": f"Verify presence and validity of {artifact}.",
        })
    if target_host == "dsh":
        steps.append({
            "id": "dsh_cli_check",
            "priority": "medium",
            "action": "Confirm CLI handles --list-tools and --tool <name> --args '<json>' returning JSON envelope.",
        })
    if target_host == "skill_md":
        steps.append({
            "id": "skill_frontmatter",
            "priority": "high",
            "action": "Ensure SKILL.md contains valid YAML frontmatter, workflow steps, and usage examples.",
        })

    return {
        "plugin_id": manifest.get("id", "unknown"),
        "target_host": target_host,
        "target_mode": desired_mode,
        "step_count": len(steps),
        "steps": steps,
    }


def _parse_py_ver(text: str) -> tuple[int, int, int]:
    match = _PY_VER_RE.match(text.strip())
    if not match:
        raise ValueError(f"Invalid Python version: {text!r}")
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def _matches_py_spec(ver: tuple[int, int, int], spec_expr: str) -> bool:
    if not spec_expr or spec_expr.strip() == "*":
        return True
    for part in spec_expr.split(","):
        token = part.strip()
        if not token:
            continue
        match = _PY_SPEC_RE.match(token)
        if not match:
            raise ValueError(f"Invalid python_requires specifier: {token!r}")
        op = match.group(1)
        target = (int(match.group(2)), int(match.group(3)), int(match.group(4) or 0))
        if op == ">=" and ver < target:
            return False
        if op == ">" and ver <= target:
            return False
        if op == "<=" and ver > target:
            return False
        if op == "<" and ver >= target:
            return False
        if op == "==" and ver != target:
            return False
        if op == "!=" and ver == target:
            return False
    return True


def check_python_runtime_matrix(
    python_requires: str = ">=3.11",
    stdlib_features: list[str] | None = None,
    candidates: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate Python version compatibility across candidate runtimes."""
    cand_list = list(candidates) if candidates else ["3.9", "3.10", "3.11", "3.12", "3.13"]
    features = [str(f).strip().lower() for f in (stdlib_features or []) if str(f).strip()]

    min_feature_ver = (3, 0)
    feature_requirements: dict[str, str] = {}
    for feat in features:
        req = _STDLIB_INTRODUCED.get(feat)
        if req:
            feature_requirements[feat] = f"{req[0]}.{req[1]}"
            if req > min_feature_ver:
                min_feature_ver = req
        else:
            feature_requirements[feat] = "unknown"

    matrix: list[dict[str, Any]] = []
    compatible_versions: list[str] = []
    for raw in cand_list:
        ver = _parse_py_ver(str(raw))
        spec_ok = _matches_py_spec(ver, python_requires)
        missing_features = [
            f for f in features
            if f in _STDLIB_INTRODUCED and ver[:2] < _STDLIB_INTRODUCED[f]
        ]
        ok = spec_ok and not missing_features
        if ok:
            compatible_versions.append(str(raw))
        matrix.append({
            "python": str(raw),
            "compatible": ok,
            "matches_spec": spec_ok,
            "missing_features": missing_features,
        })

    return {
        "python_requires": python_requires,
        "feature_requirements": feature_requirements,
        "minimum_feature_version": f"{min_feature_ver[0]}.{min_feature_ver[1]}",
        "compatible_versions": compatible_versions,
        "matrix": matrix,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_compat_declaration":
            res = validate_compat_declaration(args["manifest"], capabilities=args.get("capabilities"))
        elif tool_name == "evaluate_compat_matrix":
            res = evaluate_compat_matrix(args["manifests"], target_hosts=args.get("target_hosts"))
        elif tool_name == "detect_mode_mismatches":
            res = detect_mode_mismatches(
                args["manifest"],
                capabilities=args.get("capabilities"),
                artifacts=args.get("artifacts"),
            )
        elif tool_name == "generate_migration_checklist":
            res = generate_migration_checklist(
                args["manifest"],
                str(args["target_host"]),
                target_mode=args.get("target_mode"),
            )
        elif tool_name == "check_python_runtime_matrix":
            res = check_python_runtime_matrix(
                python_requires=str(args.get("python_requires", ">=3.11")),
                stdlib_features=args.get("stdlib_features"),
                candidates=args.get("candidates"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Cross-host plugin compatibility matrix evaluator")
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
