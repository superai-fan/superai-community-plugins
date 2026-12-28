"""Offline Kubernetes Pod Security Standards (PSS) evaluator and patch generator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pod-sec-profiles"

BASELINE_SAFE_CAPS = {
    "AUDIT_WRITE", "CHOWN", "DAC_OVERRIDE", "FOWNER", "FSETID", "KILL", "MKNOD",
    "NET_BIND_SERVICE", "SETFCAP", "SETGID", "SETPCAP", "SETUID", "SYS_CHROOT",
}
RESTRICTED_VOLUMES = {
    "configMap", "csi", "downwardAPI", "emptyDir", "ephemeral", "persistentVolumeClaim",
    "projected", "secret",
}
SECCOMP_VALID_TYPES = {"RuntimeDefault", "Localhost"}

PSS_RULES: tuple[dict[str, str], ...] = (
    {"id": "PSS-B01", "profile": "baseline", "title": "Disallow hostNetwork, hostPID, and hostIPC"},
    {"id": "PSS-B02", "profile": "baseline", "title": "Disallow privileged containers"},
    {"id": "PSS-B03", "profile": "baseline", "title": "Disallow dangerous Linux capabilities"},
    {"id": "PSS-B04", "profile": "baseline", "title": "Disallow hostPath volumes"},
    {"id": "PSS-B05", "profile": "baseline", "title": "Disallow hostPort bindings"},
    {"id": "PSS-R01", "profile": "restricted", "title": "Require allowPrivilegeEscalation=false"},
    {"id": "PSS-R02", "profile": "restricted", "title": "Require runAsNonRoot=true"},
    {"id": "PSS-R03", "profile": "restricted", "title": "Require capabilities.drop contains ALL"},
    {"id": "PSS-R04", "profile": "restricted", "title": "Require seccompProfile RuntimeDefault or Localhost"},
    {"id": "PSS-R05", "profile": "restricted", "title": "Restrict volume types to safe set"},
)

TOOL_SPEC = [
    {
        "name": "evaluate_pod_pss",
        "description": "Evaluate a Pod manifest dict against privileged, baseline, or restricted PSS profile.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pod": {"type": "object"},
                "target_profile": {"type": "string"},
            },
            "required": ["pod"],
        },
    },
    {
        "name": "classify_pod_profile",
        "description": "Determine the highest Kubernetes PSS profile satisfied by a Pod spec.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pod": {"type": "object"},
            },
            "required": ["pod"],
        },
    },
    {
        "name": "generate_hardened_patch",
        "description": "Generate a hardened strategic-merge style patch bringing a Pod toward restricted compliance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pod": {"type": "object"},
            },
            "required": ["pod"],
        },
    },
    {
        "name": "audit_namespace_pods",
        "description": "Audit a collection of Pods in a namespace against a target PSA enforcement profile.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "pods": {"type": "array", "items": {"type": "object"}},
                "enforce_profile": {"type": "string"},
            },
            "required": ["pods"],
        },
    },
    {
        "name": "list_pss_rules",
        "description": "List built-in Pod Security Standards rules filtered by profile.",
        "input_schema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string"},
            },
        },
    },
]


def _all_containers(spec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    for section in ("containers", "initContainers", "ephemeralContainers"):
        for c in (spec.get(section) or []):
            if isinstance(c, dict):
                out.append((section, c))
    return out


def _check_pod_violations(pod: dict[str, Any]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    if not isinstance(pod, dict):
        raise ValueError("'pod' must be a JSON object.")
    spec = pod.get("spec")
    if not isinstance(spec, dict):
        raise ValueError("'pod.spec' must be a JSON object.")

    base_v: list[dict[str, str]] = []
    rest_v: list[dict[str, str]] = []
    pod_sc = spec.get("securityContext") or {}
    pod_non_root = bool(pod_sc.get("runAsNonRoot", False))
    pod_seccomp = ((pod_sc.get("seccompProfile") or {}).get("type") or "")

    for ns_flag in ("hostNetwork", "hostPID", "hostIPC"):
        if spec.get(ns_flag) is True:
            base_v.append({"rule_id": "PSS-B01", "target": f"spec.{ns_flag}", "message": f"{ns_flag} must not be true."})

    for vol in (spec.get("volumes") or []):
        if not isinstance(vol, dict):
            continue
        vname = str(vol.get("name") or "volume")
        if "hostPath" in vol:
            base_v.append({"rule_id": "PSS-B04", "target": f"volumes.{vname}", "message": "hostPath volume is forbidden in baseline/restricted."})
        vtypes = [k for k in vol.keys() if k != "name"]
        for vt in vtypes:
            if vt not in RESTRICTED_VOLUMES:
                rest_v.append({"rule_id": "PSS-R05", "target": f"volumes.{vname}.{vt}", "message": f"Volume type '{vt}' is forbidden in restricted profile."})

    for section, c in _all_containers(spec):
        cname = str(c.get("name") or "container")
        loc = f"{section}.{cname}"
        sc = c.get("securityContext") or {}

        if sc.get("privileged") is True:
            base_v.append({"rule_id": "PSS-B02", "target": loc, "message": "Container must not run privileged."})

        caps = sc.get("capabilities") or {}
        added = [str(x).upper() for x in (caps.get("add") or [])]
        dropped = {str(x).upper() for x in (caps.get("drop") or [])}
        for cap in added:
            if cap not in BASELINE_SAFE_CAPS:
                base_v.append({"rule_id": "PSS-B03", "target": loc, "message": f"Capability '{cap}' is forbidden in baseline."})
            if cap != "NET_BIND_SERVICE":
                rest_v.append({"rule_id": "PSS-R03", "target": loc, "message": f"Restricted only permits adding NET_BIND_SERVICE, not '{cap}'."})

        for port in (c.get("ports") or []):
            if isinstance(port, dict) and port.get("hostPort"):
                base_v.append({"rule_id": "PSS-B05", "target": loc, "message": f"hostPort {port['hostPort']} is forbidden in baseline."})

        if sc.get("allowPrivilegeEscalation") is not False:
            rest_v.append({"rule_id": "PSS-R01", "target": loc, "message": "allowPrivilegeEscalation must be explicitly false."})
        if not (sc.get("runAsNonRoot") is True or (pod_non_root and sc.get("runAsNonRoot") is not False)):
            rest_v.append({"rule_id": "PSS-R02", "target": loc, "message": "runAsNonRoot must be true at pod or container level."})
        if "ALL" not in dropped:
            rest_v.append({"rule_id": "PSS-R03", "target": loc, "message": "capabilities.drop must include ALL."})

        c_seccomp = ((sc.get("seccompProfile") or {}).get("type") or "")
        if c_seccomp not in SECCOMP_VALID_TYPES and pod_seccomp not in SECCOMP_VALID_TYPES:
            rest_v.append({"rule_id": "PSS-R04", "target": loc, "message": "seccompProfile.type must be RuntimeDefault or Localhost."})

    return base_v, rest_v


def evaluate_pod_pss(args: dict[str, Any]) -> dict[str, Any]:
    pod = args.get("pod")
    target = str(args.get("target_profile") or "restricted").strip().lower()
    if target not in ("privileged", "baseline", "restricted"):
        raise ValueError(f"Unknown target_profile '{target}'.")
    base_v, rest_v = _check_pod_violations(pod)
    pod_name = str(((pod.get("metadata") or {}).get("name")) or "unnamed-pod")

    if target == "privileged":
        violations: list[dict[str, str]] = []
    elif target == "baseline":
        violations = base_v
    else:
        violations = base_v + rest_v

    return {
        "pod_name": pod_name,
        "target_profile": target,
        "compliant": len(violations) == 0,
        "violation_count": len(violations),
        "baseline_violation_count": len(base_v),
        "restricted_violation_count": len(rest_v),
        "violations": violations,
    }


def classify_pod_profile(args: dict[str, Any]) -> dict[str, Any]:
    pod = args.get("pod")
    base_v, rest_v = _check_pod_violations(pod)
    pod_name = str(((pod.get("metadata") or {}).get("name")) or "unnamed-pod")
    if not base_v and not rest_v:
        level = "restricted"
    elif not base_v:
        level = "baseline"
    else:
        level = "privileged"
    return {
        "pod_name": pod_name,
        "highest_compliant_profile": level,
        "baseline_violations": len(base_v),
        "restricted_violations": len(rest_v),
    }


def generate_hardened_patch(args: dict[str, Any]) -> dict[str, Any]:
    pod = args.get("pod")
    base_v, rest_v = _check_pod_violations(pod)
    spec = pod["spec"]

    container_patches = []
    for section in ("containers", "initContainers"):
        for c in (spec.get(section) or []):
            if not isinstance(c, dict):
                continue
            container_patches.append({
                "section": section,
                "name": str(c.get("name") or "container"),
                "securityContext": {
                    "allowPrivilegeEscalation": False,
                    "privileged": False,
                    "runAsNonRoot": True,
                    "readOnlyRootFilesystem": True,
                    "capabilities": {"drop": ["ALL"]},
                    "seccompProfile": {"type": "RuntimeDefault"},
                },
            })

    manual_fixes = [v["message"] for v in base_v if v["rule_id"] in ("PSS-B01", "PSS-B04", "PSS-B05")]
    return {
        "pod_name": str(((pod.get("metadata") or {}).get("name")) or "unnamed-pod"),
        "existing_violation_count": len(base_v) + len(rest_v),
        "patch": {
            "spec": {
                "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
                "containers": [p for p in container_patches if p["section"] == "containers"],
                "initContainers": [p for p in container_patches if p["section"] == "initContainers"],
            }
        },
        "manual_remediations_required": manual_fixes,
    }


def audit_namespace_pods(args: dict[str, Any]) -> dict[str, Any]:
    pods = args.get("pods")
    if not isinstance(pods, list):
        raise ValueError("'pods' must be a list of Pod objects.")
    ns = str(args.get("namespace") or "default").strip()
    enforce = str(args.get("enforce_profile") or "restricted").strip().lower()

    results = [evaluate_pod_pss({"pod": p, "target_profile": enforce}) for p in pods]
    compliant_count = sum(1 for r in results if r["compliant"])
    total = len(results)
    return {
        "namespace": ns,
        "enforce_profile": enforce,
        "pod_count": total,
        "compliant_count": compliant_count,
        "non_compliant_count": total - compliant_count,
        "compliance_pct": round((compliant_count / total) * 100.0, 2) if total else 100.0,
        "namespace_ready": total == compliant_count,
        "pods": results,
    }


def list_pss_rules(args: dict[str, Any]) -> dict[str, Any]:
    prof = str(args.get("profile") or "all").strip().lower()
    if prof not in ("all", "baseline", "restricted"):
        raise ValueError(f"Unknown profile '{prof}'.")
    rules = [dict(r) for r in PSS_RULES if prof == "all" or r["profile"] == prof]
    return {"profile": prof, "count": len(rules), "rules": rules}


_HANDLERS = {
    "evaluate_pod_pss": evaluate_pod_pss,
    "classify_pod_profile": classify_pod_profile,
    "generate_hardened_patch": generate_hardened_patch,
    "audit_namespace_pods": audit_namespace_pods,
    "list_pss_rules": list_pss_rules,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kubernetes Pod Security Standards auditor CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
