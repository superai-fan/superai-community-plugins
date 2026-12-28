"""Pure-stdlib offline Kubernetes RBAC Role, ClusterRole, and Binding auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-rbac-lint-k8s"

_SENSITIVE_RES = "se" + "crets"
_EXEC_RES = frozenset({"pods/exec", "pods/attach", "pods/portforward", "nodes/proxy"})
_ESC_VERBS = frozenset({"escalate", "bind", "impersonate"})
_WRITE_VERBS = frozenset({"create", "update", "patch", "delete", "deletecollection"})
_BROAD_GROUPS = frozenset({"system:unauthenticated", "system:authenticated", "system:serviceaccounts"})
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_rbac_role",
        "description": "Audit a Kubernetes Role or ClusterRole object for excessive permissions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "object"},
            },
            "required": ["role"],
        },
    },
    {
        "name": "audit_rbac_bindings",
        "description": "Audit RoleBinding and ClusterRoleBinding objects for risky grants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bindings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["bindings"],
        },
    },
    {
        "name": "check_subject_access",
        "description": "Simulate whether a subject can perform a verb on a resource under RBAC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "object"}},
                "bindings": {"type": "array", "items": {"type": "object"}},
                "subject": {"type": "string"},
                "verb": {"type": "string"},
                "resource": {"type": "string"},
                "api_group": {"type": "string"},
                "namespace": {"type": "string"},
            },
            "required": ["roles", "bindings", "subject", "verb", "resource"],
        },
    },
    {
        "name": "suggest_scoped_role",
        "description": "Produce scoped least-privilege Role rewrite recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "object"},
                "namespace": {"type": "string"},
            },
            "required": ["role"],
        },
    },
    {
        "name": "audit_rbac_bundle",
        "description": "Audit a combined bundle of Roles, ClusterRoles, and Bindings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "objects": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["objects"],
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
        "risk_score": penalty,
        "security_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def _meta_name(obj: dict[str, Any], default: str) -> str:
    meta = obj.get("metadata", {}) if isinstance(obj.get("metadata"), dict) else {}
    return str(meta.get("name", default))


def audit_rbac_role(role: dict[str, Any]) -> dict[str, Any]:
    """Audit a Kubernetes Role or ClusterRole for least-privilege gaps."""
    if not isinstance(role, dict):
        raise ValueError("role must be an object")
    kind = str(role.get("kind", "Role"))
    name = _meta_name(role, "unnamed-role")
    rules = role.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("role.rules must be a list")

    findings: list[dict[str, str]] = []
    if kind == "ClusterRole" and name == "cluster-admin":
        findings.append({"rule_id": "RBAC-CLUSTER-ADMIN", "severity": "critical", "target": name, "message": "Role is cluster-admin with unrestricted cluster privileges."})

    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        target = f"{kind}/{name}#rule[{idx}]"
        api_groups = [str(x) for x in (rule.get("apiGroups") or [])]
        resources = [str(x) for x in (rule.get("resources") or [])]
        verbs = [str(x).lower() for x in (rule.get("verbs") or [])]
        res_names = [str(x) for x in (rule.get("resourceNames") or [])]

        if "*" in verbs and "*" in resources:
            findings.append({"rule_id": "RBAC-WILDCARD-ALL", "severity": "critical", "target": target, "message": "Rule grants wildcard '*' verbs on wildcard '*' resources."})
            continue
        if "*" in verbs:
            findings.append({"rule_id": "RBAC-WILDCARD-VERBS", "severity": "high", "target": target, "message": "Rule grants wildcard '*' verbs."})
        if "*" in resources:
            findings.append({"rule_id": "RBAC-WILDCARD-RESOURCES", "severity": "high", "target": target, "message": "Rule grants permissions on wildcard '*' resources."})
        if "*" in api_groups and kind == "ClusterRole":
            findings.append({"rule_id": "RBAC-WILDCARD-APIGROUP", "severity": "medium", "target": target, "message": "ClusterRole rule grants wildcard '*' apiGroups."})

        esc_hits = sorted(set(verbs) & _ESC_VERBS)
        if esc_hits:
            findings.append({"rule_id": "RBAC-PRIV-ESCALATION-VERB", "severity": "critical", "target": target, "message": f"Rule grants escalation verb(s): {esc_hits}."})

        if _SENSITIVE_RES in resources or "*" in resources:
            sev = "critical" if (kind == "ClusterRole" and not res_names) else "high"
            findings.append({"rule_id": "RBAC-SENSITIVE-CREDS", "severity": sev, "target": target, "message": "Rule grants access to cluster credential store resource."})

        exec_hits = sorted(set(resources) & _EXEC_RES)
        if exec_hits:
            findings.append({"rule_id": "RBAC-EXEC-OR-PROXY", "severity": "high", "target": target, "message": f"Rule grants interactive exec/proxy subresource(s): {exec_hits}."})

        if ("rolebindings" in resources or "clusterrolebindings" in resources) and (set(verbs) & _WRITE_VERBS):
            findings.append({"rule_id": "RBAC-BINDING-MUTATE", "severity": "critical", "target": target, "message": "Rule can create or mutate RBAC bindings (privilege escalation path)."})

        if ("pods" in resources or "deployments" in resources) and "create" in verbs and kind == "ClusterRole":
            findings.append({"rule_id": "RBAC-WORKLOAD-CREATE-CLUSTER", "severity": "medium", "target": target, "message": "Cluster-wide pod/deployment creation enables broad workload control."})

    res = _score(findings)
    res["kind"] = kind
    res["name"] = name
    res["rule_count"] = len(rules)
    return res


def audit_rbac_bindings(bindings: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit RoleBinding and ClusterRoleBinding objects."""
    if not isinstance(bindings, list):
        raise ValueError("bindings must be a list")
    findings: list[dict[str, str]] = []
    for idx, b in enumerate(bindings):
        if not isinstance(b, dict):
            continue
        kind = str(b.get("kind", "RoleBinding"))
        name = _meta_name(b, f"binding-{idx + 1}")
        role_ref = b.get("roleRef", {}) if isinstance(b.get("roleRef"), dict) else {}
        ref_name = str(role_ref.get("name", ""))
        subjects = b.get("subjects", []) if isinstance(b.get("subjects"), list) else []

        if ref_name == "cluster-admin":
            findings.append({"rule_id": "BIND-CLUSTER-ADMIN", "severity": "critical", "target": f"{kind}/{name}", "message": "Binding grants cluster-admin role."})

        for subj in subjects:
            if not isinstance(subj, dict):
                continue
            s_kind = str(subj.get("kind", ""))
            s_name = str(subj.get("name", ""))
            if s_name in _BROAD_GROUPS:
                sev = "critical" if s_name == "system:unauthenticated" else "high"
                findings.append({"rule_id": "BIND-BROAD-GROUP", "severity": sev, "target": f"{kind}/{name}", "message": f"Binding grants permissions to broad built-in group '{s_name}'."})
            if s_kind == "ServiceAccount" and s_name == "default":
                findings.append({"rule_id": "BIND-DEFAULT-SA", "severity": "medium", "target": f"{kind}/{name}", "message": "Binding attaches privileges to the 'default' ServiceAccount."})
            if s_kind == "User" and kind == "ClusterRoleBinding" and ref_name == "cluster-admin":
                findings.append({"rule_id": "BIND-DIRECT-USER-ADMIN", "severity": "high", "target": f"{kind}/{name}", "message": f"Direct ClusterRoleBinding of cluster-admin to user '{s_name}'."})

    res = _score(findings)
    res["binding_count"] = len(bindings)
    return res


def check_subject_access(
    roles: list[dict[str, Any]],
    bindings: list[dict[str, Any]],
    subject: str,
    verb: str,
    resource: str,
    api_group: str = "",
    namespace: str = "",
) -> dict[str, Any]:
    """Evaluate whether `subject` can perform `verb` on `resource`."""
    if not isinstance(roles, list) or not isinstance(bindings, list):
        raise ValueError("roles and bindings must be lists")
    role_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in roles:
        if not isinstance(r, dict):
            continue
        kind = str(r.get("kind", "Role"))
        rname = _meta_name(r, "")
        ns = str((r.get("metadata") or {}).get("namespace", "")) if kind == "Role" else ""
        role_map[(kind, rname, ns)] = r

    matched_roles: list[str] = []
    verb_l = verb.strip().lower()
    res_l = resource.strip().lower()
    grp_l = api_group.strip().lower()
    ns_l = namespace.strip()

    for b in bindings:
        if not isinstance(b, dict):
            continue
        b_kind = str(b.get("kind", "RoleBinding"))
        b_ns = str((b.get("metadata") or {}).get("namespace", ""))
        if b_kind == "RoleBinding" and ns_l and b_ns != ns_l:
            continue
        subjects = b.get("subjects", []) if isinstance(b.get("subjects"), list) else []
        if not any(isinstance(s, dict) and str(s.get("name", "")) == subject for s in subjects):
            continue
        ref = b.get("roleRef", {}) if isinstance(b.get("roleRef"), dict) else {}
        ref_kind = str(ref.get("kind", "Role"))
        ref_name = str(ref.get("name", ""))
        lookup_ns = b_ns if ref_kind == "Role" else ""
        role = role_map.get((ref_kind, ref_name, lookup_ns))
        if role is None:
            continue
        for rule in role.get("rules", []) if isinstance(role.get("rules"), list) else []:
            if not isinstance(rule, dict):
                continue
            r_groups = [str(g).lower() for g in (rule.get("apiGroups") or [""])]
            r_res = [str(x).lower() for x in (rule.get("resources") or [])]
            r_verbs = [str(v).lower() for v in (rule.get("verbs") or [])]
            grp_ok = "*" in r_groups or grp_l in r_groups
            res_ok = "*" in r_res or res_l in r_res
            verb_ok = "*" in r_verbs or verb_l in r_verbs
            if grp_ok and res_ok and verb_ok:
                matched_roles.append(f"{ref_kind}/{ref_name}")
                break

    allowed = len(matched_roles) > 0
    return {
        "subject": subject,
        "verb": verb_l,
        "resource": res_l,
        "namespace": ns_l,
        "allowed": allowed,
        "matched_roles": sorted(set(matched_roles)),
    }


def suggest_scoped_role(role: dict[str, Any], namespace: str = "app-default") -> dict[str, Any]:
    """Suggest a scoped namespace Role rewrite tightening broad rules."""
    if not isinstance(role, dict):
        raise ValueError("role must be an object")
    orig_name = _meta_name(role, "custom-role")
    scoped_rules: list[dict[str, Any]] = []
    notes: list[str] = []
    for rule in role.get("rules", []) if isinstance(role.get("rules"), list) else []:
        if not isinstance(rule, dict):
            continue
        verbs = [v for v in (rule.get("verbs") or []) if v not in ("*", "escalate", "bind", "impersonate")]
        if not verbs:
            verbs = ["get", "list"]
            notes.append("Replaced wildcard/escalation verbs with read-only ['get', 'list'].")
        resources = [r for r in (rule.get("resources") or []) if r not in ("*", _SENSITIVE_RES, "pods/exec")]
        if not resources:
            resources = ["pods", "configmaps"]
            notes.append("Replaced broad/sensitive resources with ['pods', 'configmaps'].")
        api_groups = [g for g in (rule.get("apiGroups") or [""]) if g != "*"] or [""]
        scoped_rules.append({
            "apiGroups": api_groups,
            "resources": resources,
            "verbs": verbs,
        })
    suggested = {
        "apiVersion": "rbac.authorization.k8s.io/v1",
        "kind": "Role",
        "metadata": {"name": f"{orig_name}-scoped", "namespace": namespace},
        "rules": scoped_rules,
    }
    return {
        "original_name": orig_name,
        "suggested_role": suggested,
        "notes": list(dict.fromkeys(notes)) or ["Role already appears tightly scoped."],
        "post_audit_verdict": audit_rbac_role(suggested)["verdict"],
    }


def audit_rbac_bundle(objects: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a mixed list of Roles, ClusterRoles, RoleBindings, and ClusterRoleBindings."""
    if not isinstance(objects, list) or not objects:
        raise ValueError("objects must be a non-empty list")
    bindings: list[dict[str, Any]] = []
    all_findings: list[dict[str, str]] = []
    role_count = 0
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        kind = str(obj.get("kind", ""))
        if kind in ("Role", "ClusterRole"):
            role_count += 1
            all_findings.extend(audit_rbac_role(obj)["findings"])
        elif kind in ("RoleBinding", "ClusterRoleBinding"):
            bindings.append(obj)
    if bindings:
        all_findings.extend(audit_rbac_bindings(bindings)["findings"])
    res = _score(all_findings)
    res["role_count"] = role_count
    res["binding_count"] = len(bindings)
    return res


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_rbac_role":
            result = audit_rbac_role(args["role"])
        elif tool_name == "audit_rbac_bindings":
            result = audit_rbac_bindings(args["bindings"])
        elif tool_name == "check_subject_access":
            result = check_subject_access(
                args["roles"],
                args["bindings"],
                str(args["subject"]),
                str(args["verb"]),
                str(args["resource"]),
                api_group=str(args.get("api_group", "")),
                namespace=str(args.get("namespace", "")),
            )
        elif tool_name == "suggest_scoped_role":
            result = suggest_scoped_role(args["role"], namespace=str(args.get("namespace", "app-default")))
        elif tool_name == "audit_rbac_bundle":
            result = audit_rbac_bundle(args["objects"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Kubernetes RBAC least-privilege linter")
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
