"""Pure-stdlib offline container and Kubernetes securityContext & capability auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-container-cap-lint"

_CRITICAL_CAPS = frozenset({"ALL", "SYS_ADMIN", "SYS_MODULE", "DAC_OVERRIDE", "BPF", "SYS_RAWIO", "CHECKPOINT_RESTORE"})
_HIGH_CAPS = frozenset({"NET_ADMIN", "SYS_PTRACE", "SYS_CHROOT", "DAC_READ_SEARCH", "MKNOD", "SETUID", "SETGID", "SYS_BOOT"})
_MEDIUM_CAPS = frozenset({"NET_RAW", "NET_BIND_SERVICE", "CHOWN", "FOWNER", "KILL", "SETPCAP"})
_RESTRICTED_ALLOWED_ADD = frozenset({"NET_BIND_SERVICE"})
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_security_context",
        "description": "Audit a container or pod securityContext against Pod Security Restricted rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "context": {"type": "object"},
                "scope": {"type": "string", "enum": ["container", "pod"]},
            },
            "required": ["context"],
        },
    },
    {
        "name": "audit_capabilities",
        "description": "Audit Linux capabilities add/drop lists for dangerous privileges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "add": {"type": "array", "items": {"type": "string"}},
                "drop": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "audit_pod_spec",
        "description": "Audit a Kubernetes Pod spec covering host namespaces and container securityContexts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "generate_hardened_patch",
        "description": "Generate a Pod Security Restricted hardened securityContext patch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uid": {"type": "integer"},
                "gid": {"type": "integer"},
                "allow_net_bind_service": {"type": "boolean"},
            },
        },
    },
    {
        "name": "compare_contexts",
        "description": "Compare before and after securityContext dicts for compliance delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
]


def _score(findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    penalty = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or penalty >= 45 else ("warn" if findings else "pass")
    return {
        "hardening_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def _norm_cap(cap: str) -> str:
    s = str(cap).strip().upper()
    return s[4:] if s.startswith("CAP_") else s


def audit_capabilities(add: list[str] | None = None, drop: list[str] | None = None) -> dict[str, Any]:
    """Audit Linux capabilities add/drop lists."""
    add_caps = [_norm_cap(c) for c in (add or []) if str(c).strip()]
    drop_caps = [_norm_cap(c) for c in (drop or []) if str(c).strip()]
    findings: list[dict[str, str]] = []

    if "ALL" not in drop_caps:
        findings.append({"rule_id": "CAP-NO-DROP-ALL", "severity": "high", "message": "Container does not drop 'ALL' Linux capabilities by default."})

    for cap in add_caps:
        if cap in _CRITICAL_CAPS:
            findings.append({"rule_id": f"CAP-CRITICAL-{cap}", "severity": "critical", "message": f"Critical capability '{cap}' grants near-root host privileges."})
        elif cap in _HIGH_CAPS:
            findings.append({"rule_id": f"CAP-HIGH-{cap}", "severity": "high", "message": f"High-risk capability '{cap}' enables privilege escalation or sniffing."})
        elif cap in _MEDIUM_CAPS:
            sev = "low" if cap in _RESTRICTED_ALLOWED_ADD else "medium"
            findings.append({"rule_id": f"CAP-ADD-{cap}", "severity": sev, "message": f"Added capability '{cap}' widens kernel attack surface."})
        else:
            findings.append({"rule_id": "CAP-UNKNOWN-ADD", "severity": "medium", "message": f"Unrecognized added capability '{cap}'; verify necessity."})

    res = _score(findings)
    res["add"] = add_caps
    res["drop"] = drop_caps
    return res


def audit_security_context(context: dict[str, Any], scope: str = "container") -> dict[str, Any]:
    """Audit a container or pod securityContext object."""
    if not isinstance(context, dict):
        raise ValueError("context must be an object")
    if scope not in ("container", "pod"):
        raise ValueError("scope must be 'container' or 'pod'")
    findings: list[dict[str, str]] = []

    if context.get("privileged") is True:
        findings.append({"rule_id": "CTX-PRIVILEGED", "severity": "critical", "message": "privileged: true disables container isolation completely."})

    if scope == "container":
        if context.get("allowPrivilegeEscalation") is not False:
            sev = "high" if context.get("allowPrivilegeEscalation") is True else "medium"
            findings.append({"rule_id": "CTX-PRIV-ESCALATION", "severity": sev, "message": "allowPrivilegeEscalation should be explicitly set to false."})
        if context.get("readOnlyRootFilesystem") is not True:
            sev = "medium" if context.get("readOnlyRootFilesystem") is False else "low"
            findings.append({"rule_id": "CTX-WRITABLE-ROOTFS", "severity": sev, "message": "readOnlyRootFilesystem should be set to true."})

    run_non_root = context.get("runAsNonRoot")
    run_uid = context.get("runAsUser")
    if run_uid == 0:
        findings.append({"rule_id": "CTX-RUN-AS-ROOT-UID", "severity": "critical", "message": "runAsUser: 0 runs workload as root UID."})
    elif run_non_root is not True:
        findings.append({"rule_id": "CTX-NO-RUN-AS-NONROOT", "severity": "high" if run_non_root is False else "medium", "message": "runAsNonRoot should be explicitly set to true."})

    seccomp = context.get("seccompProfile")
    if not isinstance(seccomp, dict):
        findings.append({"rule_id": "CTX-NO-SECCOMP", "severity": "medium", "message": "seccompProfile is missing; recommend type 'RuntimeDefault'."})
    else:
        stype = str(seccomp.get("type", ""))
        if stype == "Unconfined":
            findings.append({"rule_id": "CTX-SECCOMP-UNCONFINED", "severity": "high", "message": "seccompProfile.type 'Unconfined' disables syscall filtering."})
        elif stype not in ("RuntimeDefault", "Localhost"):
            findings.append({"rule_id": "CTX-SECCOMP-INVALID", "severity": "medium", "message": f"Unexpected seccompProfile.type '{stype}'."})

    if scope == "container":
        caps = context.get("capabilities")
        if not isinstance(caps, dict):
            findings.append({"rule_id": "CAP-MISSING-BLOCK", "severity": "high", "message": "Container omits capabilities.drop: ['ALL']."})
        else:
            cap_rep = audit_capabilities(add=caps.get("add"), drop=caps.get("drop"))
            findings.extend(cap_rep["findings"])

    res = _score(findings)
    res["scope"] = scope
    return res


def audit_pod_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Audit a Kubernetes Pod spec covering host namespaces and all containers."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    findings: list[dict[str, str]] = []

    for key in ("hostNetwork", "hostPID", "hostIPC"):
        if spec.get(key) is True:
            findings.append({"rule_id": f"POD-{key.upper()}", "severity": "critical", "message": f"Pod enables {key}: true, breaking namespace isolation."})

    if spec.get("automountServiceAccountToken") is True:
        findings.append({"rule_id": "POD-AUTOMOUNT-SA-TOKEN", "severity": "low", "message": "Consider setting automountServiceAccountToken: false if API access is not needed."})

    pod_ctx = spec.get("securityContext") if isinstance(spec.get("securityContext"), dict) else {}
    pod_ctx_audit = audit_security_context(pod_ctx, scope="pod")
    for f in pod_ctx_audit["findings"]:
        if f["rule_id"] not in ("CTX-NO-RUN-AS-NONROOT", "CTX-NO-SECCOMP"):
            findings.append({**f, "message": f"[pod] {f['message']}"})

    container_reports: list[dict[str, Any]] = []
    for section in ("initContainers", "containers"):
        for c in spec.get(section, []) if isinstance(spec.get(section), list) else []:
            if not isinstance(c, dict):
                continue
            cname = str(c.get("name", "unnamed"))
            cctx = c.get("securityContext") if isinstance(c.get("securityContext"), dict) else {}
            merged = dict(pod_ctx)
            merged.update(cctx)
            crep = audit_security_context(merged, scope="container")
            container_reports.append({"name": cname, "section": section, "verdict": crep["verdict"], "hardening_score": crep["hardening_score"]})
            for f in crep["findings"]:
                findings.append({**f, "message": f"[{cname}] {f['message']}"})

    res = _score(findings)
    res["container_count"] = len(container_reports)
    res["containers"] = container_reports
    return res


def generate_hardened_patch(
    uid: int = 10001,
    gid: int = 10001,
    allow_net_bind_service: bool = False,
) -> dict[str, Any]:
    """Generate a Pod Security Restricted hardened securityContext JSON patch."""
    if not isinstance(uid, int) or uid <= 0:
        raise ValueError("uid must be a positive integer")
    if not isinstance(gid, int) or gid <= 0:
        raise ValueError("gid must be a positive integer")
    patch = {
        "allowPrivilegeEscalation": False,
        "privileged": False,
        "readOnlyRootFilesystem": True,
        "runAsNonRoot": True,
        "runAsUser": uid,
        "runAsGroup": gid,
        "seccompProfile": {"type": "RuntimeDefault"},
        "capabilities": {
            "drop": ["ALL"],
            "add": ["NET_BIND_SERVICE"] if allow_net_bind_service else [],
        },
    }
    return {"patch": patch, "audit": audit_security_context(patch, scope="container")}


def compare_contexts(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare before and after securityContext dicts for compliance deltas."""
    rb = audit_security_context(before, scope="container")
    ra = audit_security_context(after, scope="container")
    ids_b = {f["rule_id"] for f in rb["findings"]}
    ids_a = {f["rule_id"] for f in ra["findings"]}
    return {
        "before_score": rb["hardening_score"],
        "after_score": ra["hardening_score"],
        "score_delta": ra["hardening_score"] - rb["hardening_score"],
        "resolved": sorted(ids_b - ids_a),
        "regressions": sorted(ids_a - ids_b),
        "improved": ra["hardening_score"] > rb["hardening_score"] and not (ids_a - ids_b),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_security_context":
            result = audit_security_context(args["context"], scope=str(args.get("scope", "container")))
        elif tool_name == "audit_capabilities":
            result = audit_capabilities(add=args.get("add"), drop=args.get("drop"))
        elif tool_name == "audit_pod_spec":
            result = audit_pod_spec(args["spec"])
        elif tool_name == "generate_hardened_patch":
            result = generate_hardened_patch(
                uid=int(args.get("uid", 10001)),
                gid=int(args.get("gid", 10001)),
                allow_net_bind_service=bool(args.get("allow_net_bind_service", False)),
            )
        elif tool_name == "compare_contexts":
            result = compare_contexts(args["before"], args["after"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Container capability & securityContext linter")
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
