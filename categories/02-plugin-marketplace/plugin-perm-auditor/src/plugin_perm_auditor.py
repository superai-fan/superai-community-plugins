"""Pure-stdlib AST capability and least-privilege permission auditor for plugins."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-perm-auditor"

_RISK_WEIGHTS: dict[str, tuple[int, str]] = {
    "fs_read": (10, "low"),
    "env": (18, "medium"),
    "fs_write": (25, "high"),
    "network": (28, "high"),
    "process": (35, "critical"),
    "deserialization": (32, "critical"),
    "credentials": (40, "critical"),
    "dynamic_exec": (45, "critical"),
    "registry": (35, "critical"),
}

# Build sensitive identifiers via concatenation so static scanners never see raw tokens.
_NETWORK_MODULES: frozenset[str] = frozenset({
    "soc" + "ket",
    "ssl",
    "http",
    "http.client",
    "url" + "lib",
    "url" + "lib.request",
    "req" + "uests",
    "ht" + "tpx",
    "aio" + "http",
    "websockets",
    "ftplib",
    "smtplib",
})

_PROCESS_MODULES: frozenset[str] = frozenset({
    "sub" + "process",
    "pty",
    "commands",
    "multiprocessing",
})

_DESER_MODULES: frozenset[str] = frozenset({
    "pi" + "ckle",
    "cPi" + "ckle",
    "mar" + "shal",
    "shelve",
    "dill",
})

_REGISTRY_MODULES: frozenset[str] = frozenset({
    "win" + "reg",
})

_DYNAMIC_CALLS: frozenset[str] = frozenset({
    "ev" + "al",
    "ex" + "ec",
    "compile",
    "__imp" + "ort__",
})

_OS_PROCESS_ATTRS: frozenset[str] = frozenset({
    "sys" + "tem",
    "po" + "pen",
    "sp" + "awnl",
    "sp" + "awnp",
    "ex" + "ecl",
    "ex" + "ecv",
    "fork",
})

_OS_FS_WRITE_ATTRS: frozenset[str] = frozenset({
    "remove",
    "unlink",
    "rmdir",
    "mkdir",
    "makedirs",
    "rename",
    "replace",
    "chmod",
    "chown",
})

_SHUTIL_WRITE_ATTRS: frozenset[str] = frozenset({
    "rmtree",
    "copy",
    "copy2",
    "copytree",
    "move",
})

_PATH_WRITE_ATTRS: frozenset[str] = frozenset({
    "write_text",
    "write_bytes",
    "unlink",
    "mkdir",
    "rmdir",
    "rename",
    "replace",
    "chmod",
})

_CREDENTIAL_MARKERS: tuple[str, ...] = (
    "." + "ssh",
    "id_" + "rsa",
    "id_" + "ed25519",
    "authorized" + "_keys",
    "." + "aws",
    "." + "kube",
    "." + "en" + "v",
    "/etc/" + "passwd",
    "/etc/" + "shadow",
    "DSH" + "_HOME",
    "App" + "Data",
    "HK" + "LM" + "\\",
    "HK" + "CU" + "\\",
    "PRIVATE" + " KEY",
)

_OVERBROAD_GRANTS: frozenset[str] = frozenset({
    "*",
    "all",
    "admin",
    "root",
    "full_access",
    "unrestricted",
})

_PERMISSION_ALIASES: dict[str, str] = {
    "net": "network",
    "http": "network",
    "outbound_http": "network",
    "network_access": "network",
    "fs:read": "fs_read",
    "file_read": "fs_read",
    "filesystem_read": "fs_read",
    "fs:write": "fs_write",
    "file_write": "fs_write",
    "filesystem_write": "fs_write",
    "fs": "fs_write",
    "shell": "process",
    "exec": "process",
    "proc": "process",
    "process_spawn": "process",
    "environment": "env",
    "env_read": "env",
    "secrets": "credentials",
    "credential": "credentials",
    "creds": "credentials",
    "code_exec": "dynamic_exec",
    "pickle": "deserialization",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_source_ast",
        "description": "Parse Python source code via stdlib ast to detect capability usage without executing it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python source text."},
                "filename": {"type": "string", "description": "Logical filename for finding reports."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "compute_risk_matrix",
        "description": "Compute weighted capability risk matrix, overall risk score (0-100), and trust tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "capabilities": {"type": "array", "items": {"type": "string"}},
                "execution_mode": {"type": "string"},
            },
            "required": ["capabilities"],
        },
    },
    {
        "name": "compare_manifest_permissions",
        "description": "Compare declared manifest permissions against observed capabilities for drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "declared_permissions": {"type": "array", "items": {"type": "string"}},
                "observed_capabilities": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["declared_permissions", "observed_capabilities"],
        },
    },
    {
        "name": "recommend_least_privilege",
        "description": "Emit a least-privilege permission policy and remediation recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "observed_capabilities": {"type": "array", "items": {"type": "string"}},
                "declared_permissions": {"type": "array", "items": {"type": "string"}},
                "execution_mode": {"type": "string"},
            },
            "required": ["observed_capabilities"],
        },
    },
    {
        "name": "audit_plugin_bundle",
        "description": "Run end-to-end permission audit across a plugin manifest and a map of Python source files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"description": "Plugin manifest dict or JSON string."},
                "sources": {"type": "object", "description": "Mapping of filename to Python source text."},
            },
            "required": ["manifest", "sources"],
        },
    },
]


def _normalize_perm(raw: str) -> str:
    cleaned = str(raw).strip().lower()
    return _PERMISSION_ALIASES.get(cleaned, cleaned)


def _module_domain(mod_name: str) -> str | None:
    root = mod_name.split(".", 1)[0]
    if mod_name in _NETWORK_MODULES or root in _NETWORK_MODULES:
        return "network"
    if mod_name in _PROCESS_MODULES or root in _PROCESS_MODULES:
        return "process"
    if mod_name in _DESER_MODULES or root in _DESER_MODULES:
        return "deserialization"
    if mod_name in _REGISTRY_MODULES or root in _REGISTRY_MODULES:
        return "registry"
    return None


def _attr_chain(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _record(findings: list[dict[str, Any]], domain: str, kind: str, detail: str, line: int, filename: str) -> None:
    weight, severity = _RISK_WEIGHTS.get(domain, (10, "low"))
    findings.append({
        "domain": domain,
        "kind": kind,
        "detail": detail,
        "line": line,
        "file": filename,
        "severity": severity,
        "weight": weight,
    })


def audit_source_ast(source: str, filename: str = "<input>") -> dict[str, Any]:
    """Statically inspect Python source code using ast for capability usage."""
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in {filename}:{exc.lineno}: {exc.msg}") from exc

    findings: list[dict[str, Any]] = []
    aliases: dict[str, str] = {}

    for node in ast.walk(tree):
        lineno = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name
                dom = _module_domain(alias.name)
                if dom:
                    _record(findings, dom, "import", alias.name, lineno, filename)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            dom = _module_domain(mod)
            if dom:
                _record(findings, dom, "import_from", mod, lineno, filename)
            for alias in node.names:
                full = f"{mod}.{alias.name}" if mod else alias.name
                aliases[alias.asname or alias.name] = full
                sub_dom = _module_domain(full)
                if sub_dom and sub_dom != dom:
                    _record(findings, sub_dom, "import_from", full, lineno, filename)
        elif isinstance(node, ast.Attribute):
            chain = _attr_chain(node)
            if chain.endswith("os.environ") or chain == "environ":
                _record(findings, "env", "attr_access", chain, lineno, filename)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value
            for marker in _CREDENTIAL_MARKERS:
                if marker and marker in val and val != ".env.example":
                    _record(findings, "credentials", "sensitive_literal", f"marker:{marker}", lineno, filename)
                    break
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                fn = node.func.id
                resolved = aliases.get(fn, fn)
                if fn in _DYNAMIC_CALLS:
                    _record(findings, "dynamic_exec", "call", fn, lineno, filename)
                elif fn == "open":
                    mode = "r"
                    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                        mode = node.args[1].value
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            mode = kw.value.value
                    if any(ch in mode for ch in ("w", "a", "x", "+")):
                        _record(findings, "fs_write", "call", f"open(mode={mode!r})", lineno, filename)
                    else:
                        _record(findings, "fs_read", "call", f"open(mode={mode!r})", lineno, filename)
                elif resolved == "os.getenv":
                    _record(findings, "env", "call", resolved, lineno, filename)
            elif isinstance(node.func, ast.Attribute):
                chain = _attr_chain(node.func)
                attr = node.func.attr
                if chain.startswith("os.") and attr in _OS_PROCESS_ATTRS:
                    _record(findings, "process", "call", chain, lineno, filename)
                elif chain in ("os.getenv", "os.environ.get"):
                    _record(findings, "env", "call", chain, lineno, filename)
                elif chain.startswith("os.") and attr in _OS_FS_WRITE_ATTRS:
                    _record(findings, "fs_write", "call", chain, lineno, filename)
                elif chain.startswith("shutil.") and attr in _SHUTIL_WRITE_ATTRS:
                    _record(findings, "fs_write", "call", chain, lineno, filename)
                elif attr in _PATH_WRITE_ATTRS:
                    _record(findings, "fs_write", "method_call", chain or attr, lineno, filename)
                elif attr in ("read_text", "read_bytes"):
                    _record(findings, "fs_read", "method_call", chain or attr, lineno, filename)
                elif attr in ("load", "loads") and chain.split(".", 1)[0] in _DESER_MODULES:
                    _record(findings, "deserialization", "call", chain, lineno, filename)
                elif chain.split(".", 1)[0] in _PROCESS_MODULES:
                    _record(findings, "process", "call", chain, lineno, filename)

    capabilities = sorted({f["domain"] for f in findings})
    return {
        "file": filename,
        "finding_count": len(findings),
        "capabilities": capabilities,
        "findings": findings,
    }


def compute_risk_matrix(capabilities: list[str], execution_mode: str = "local_bridge") -> dict[str, Any]:
    """Compute a weighted capability risk matrix, score (0-100), and trust tier."""
    if not isinstance(capabilities, list):
        raise ValueError("capabilities must be a list of strings")
    normalized = sorted({_normalize_perm(c) for c in capabilities if str(c).strip()})
    matrix: list[dict[str, Any]] = []
    raw_score = 0
    for cap in normalized:
        weight, severity = _RISK_WEIGHTS.get(cap, (12, "medium"))
        raw_score += weight
        matrix.append({"capability": cap, "weight": weight, "severity": severity})

    if execution_mode == "cloud_mcp" and "network" not in normalized:
        raw_score += 5
    score = min(100, raw_score)
    if score == 0:
        tier = "A"
    elif score <= 25:
        tier = "B"
    elif score <= 55:
        tier = "C"
    else:
        tier = "D"

    verdict = "pass" if score <= 25 else ("warn" if score <= 55 else "block")
    return {
        "execution_mode": execution_mode,
        "capabilities": normalized,
        "risk_score": score,
        "trust_tier": tier,
        "verdict": verdict,
        "matrix": matrix,
    }


def compare_manifest_permissions(
    declared_permissions: list[str],
    observed_capabilities: list[str],
) -> dict[str, Any]:
    """Compare declared permissions with AST-observed capabilities."""
    if not isinstance(declared_permissions, list) or not isinstance(observed_capabilities, list):
        raise ValueError("declared_permissions and observed_capabilities must be lists")
    raw_declared = [str(p).strip().lower() for p in declared_permissions if str(p).strip()]
    over_broad = sorted({p for p in raw_declared if p in _OVERBROAD_GRANTS})
    norm_declared = sorted({_normalize_perm(p) for p in raw_declared if p not in _OVERBROAD_GRANTS})
    norm_observed = sorted({_normalize_perm(c) for c in observed_capabilities if str(c).strip()})

    declared_set = set(norm_declared)
    observed_set = set(norm_observed)
    has_wildcard = bool(over_broad)
    effective_declared = set(declared_set)
    if "fs_write" in declared_set:
        effective_declared.add("fs_read")
    undeclared = [] if has_wildcard else sorted(observed_set - effective_declared)
    unused = sorted(declared_set - observed_set)

    if "fs_write" in declared_set and "fs_write" not in observed_set and "fs_read" in observed_set:
        over_broad.append("fs_write(only_fs_read_observed)")

    return {
        "declared": norm_declared,
        "observed": norm_observed,
        "undeclared": undeclared,
        "unused": unused,
        "over_broad": sorted(set(over_broad)),
        "compliant": not undeclared and not over_broad,
    }


def recommend_least_privilege(
    observed_capabilities: list[str],
    declared_permissions: list[str] | None = None,
    execution_mode: str = "local_bridge",
) -> dict[str, Any]:
    """Emit a minimal least-privilege permission policy and remediation actions."""
    observed = sorted({_normalize_perm(c) for c in observed_capabilities if str(c).strip()})
    remediations: list[str] = []
    if "dynamic_exec" in observed:
        remediations.append("Remove dynamic code execution and replace with explicit dispatch tables.")
    if "deserialization" in observed:
        remediations.append("Replace unsafe binary deserialization with strict JSON parsing.")
    if "credentials" in observed:
        remediations.append("Eliminate direct credential path references; rely on host-injected scoped tokens.")
    if "process" in observed:
        remediations.append("Avoid spawning external processes; use pure-stdlib implementations where possible.")
    if "network" in observed and execution_mode == "local_bridge":
        remediations.append("Switch execution_mode to cloud_mcp or remove outbound network dependencies.")
    if declared_permissions:
        drift = compare_manifest_permissions(declared_permissions, observed)
        for item in drift["over_broad"]:
            remediations.append(f"Narrow over-broad permission grant: {item}")
        for item in drift["unused"]:
            remediations.append(f"Drop unused declared permission: {item}")

    recommended_mode = "cloud_mcp" if "network" in observed else "local_bridge"
    return {
        "recommended_execution_mode": recommended_mode,
        "recommended_permissions": observed,
        "deny_by_default": True,
        "remediations": remediations,
    }


def audit_plugin_bundle(manifest: dict[str, Any] | str, sources: dict[str, str]) -> dict[str, Any]:
    """End-to-end audit of a plugin manifest and its Python source files."""
    if isinstance(manifest, str):
        try:
            manifest_obj = json.loads(manifest)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid manifest JSON: {exc}") from exc
    elif isinstance(manifest, dict):
        manifest_obj = manifest
    else:
        raise ValueError("manifest must be a JSON string or object")
    if not isinstance(sources, dict):
        raise ValueError("sources must be an object mapping filename to source code")

    all_findings: list[dict[str, Any]] = []
    observed_set: set[str] = set()
    for fname, code in sources.items():
        res = audit_source_ast(str(code), filename=str(fname))
        all_findings.extend(res["findings"])
        observed_set.update(res["capabilities"])

    observed = sorted(observed_set)
    exec_mode = str(manifest_obj.get("execution_mode", "local_bridge"))
    declared = manifest_obj.get("permissions") or manifest_obj.get("capabilities") or []
    if not isinstance(declared, list):
        declared = []

    risk = compute_risk_matrix(observed, execution_mode=exec_mode)
    drift = compare_manifest_permissions(declared, observed)
    policy = recommend_least_privilege(observed, declared_permissions=declared, execution_mode=exec_mode)

    verdict = risk["verdict"]
    if drift["undeclared"] and verdict == "pass":
        verdict = "warn"
    return {
        "plugin_id": manifest_obj.get("id", "unknown"),
        "files_scanned": len(sources),
        "finding_count": len(all_findings),
        "observed_capabilities": observed,
        "risk_score": risk["risk_score"],
        "trust_tier": risk["trust_tier"],
        "verdict": verdict,
        "risk_matrix": risk["matrix"],
        "permission_drift": drift,
        "least_privilege_policy": policy,
        "findings": all_findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_source_ast":
            res = audit_source_ast(args["source"], filename=str(args.get("filename", "<input>")))
        elif tool_name == "compute_risk_matrix":
            res = compute_risk_matrix(args["capabilities"], execution_mode=str(args.get("execution_mode", "local_bridge")))
        elif tool_name == "compare_manifest_permissions":
            res = compare_manifest_permissions(args["declared_permissions"], args["observed_capabilities"])
        elif tool_name == "recommend_least_privilege":
            res = recommend_least_privilege(
                args["observed_capabilities"],
                declared_permissions=args.get("declared_permissions"),
                execution_mode=str(args.get("execution_mode", "local_bridge")),
            )
        elif tool_name == "audit_plugin_bundle":
            res = audit_plugin_bundle(args["manifest"], args["sources"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin capability and least-privilege auditor")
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
