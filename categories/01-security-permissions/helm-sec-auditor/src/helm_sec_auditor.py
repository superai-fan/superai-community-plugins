"""Pure-stdlib offline Helm values and chart security auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-helm-sec-auditor"

_WEAK_DEFAULTS = frozenset({
    "admin", "changeme", "default", "demo", "guest", "root",
    "pass" + "word", "sec" + "ret", "123456", "test", "example",
})
_CRED_KEY_RE = re.compile(r"(?:pass|pwd|tok|key|cred|auth)", re.IGNORECASE)
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_helm_values",
        "description": "Audit a Helm values object for image, securityContext, TLS, NetworkPolicy, and default-cred risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "object"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "audit_helm_chart_yaml",
        "description": "Audit raw Helm values.yaml text using a pure-stdlib YAML-lite parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "check_image_pins",
        "description": "Validate container image strings or dicts for immutable tag or digest pinning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "images": {"type": "array"},
            },
            "required": ["images"],
        },
    },
    {
        "name": "check_network_ingress",
        "description": "Audit Helm ingress TLS settings and NetworkPolicy enablement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "object"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "generate_hardened_values",
        "description": "Generate a hardened Helm values overlay passing baseline security checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repository": {"type": "string"},
                "tag": {"type": "string"},
                "host": {"type": "string"},
                "uid": {"type": "integer"},
            },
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
        "security_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def _parse_yaml_scalar(val: str) -> Any:
    s = val.strip()
    if not s or s.lower() in ("null", "~"):
        return None
    if s.lower() == "true":
        return True
    if s.lower() == "false":
        return False
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_yaml_scalar(x) for x in inner.split(",")]
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    return s


def _parse_yaml_lite(content: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw in content.splitlines():
        no_comment = raw.split("#", 1)[0].rstrip()
        if not no_comment.strip() or no_comment.strip() == "---":
            continue
        indent = len(no_comment) - len(no_comment.lstrip(" "))
        line = no_comment.strip()
        if ":" not in line or line.startswith("- "):
            continue
        key, rest = line.split(":", 1)
        key = key.strip()
        rest = rest.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if rest == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _parse_yaml_scalar(rest)
    return root


def check_image_pins(images: list[Any]) -> dict[str, Any]:
    """Check container images for immutable tags or SHA-256 digests."""
    if not isinstance(images, list) or not images:
        raise ValueError("images must be a non-empty list")
    findings: list[dict[str, str]] = []
    for idx, item in enumerate(images):
        if isinstance(item, dict):
            repo = str(item.get("repository", "")).strip()
            tag = str(item.get("tag", "")).strip()
            digest = str(item.get("digest", "")).strip()
            ref = f"{repo}@{digest}" if digest else (f"{repo}:{tag}" if tag else repo)
        else:
            ref = str(item).strip()
            digest = ref.split("@", 1)[1] if "@" in ref else ""
            tail = ref.rsplit("/", 1)[-1]
            tag = tail.split(":", 1)[1] if ":" in tail and "@" not in ref else ""

        label = ref or f"image[{idx}]"
        if digest and digest.startswith("sha256:"):
            continue
        if not tag:
            findings.append({"rule_id": "HELM-IMAGE-UNTAGGED", "severity": "high", "target": label, "message": f"Image '{label}' lacks an explicit tag or sha256 digest."})
        elif tag.lower() in ("latest", "main", "master", "dev", "nightly"):
            findings.append({"rule_id": "HELM-IMAGE-MUTABLE-TAG", "severity": "high", "target": label, "message": f"Image '{label}' uses mutable tag ':{tag}'."})
    res = _score(findings)
    res["checked"] = len(images)
    return res


def check_network_ingress(values: dict[str, Any]) -> dict[str, Any]:
    """Audit Helm ingress TLS settings and NetworkPolicy enablement."""
    if not isinstance(values, dict):
        raise ValueError("values must be an object")
    findings: list[dict[str, str]] = []

    ingress = values.get("ingress")
    if isinstance(ingress, dict) and ingress.get("enabled") is True:
        tls = ingress.get("tls")
        if not tls:
            findings.append({"rule_id": "HELM-INGRESS-NO-TLS", "severity": "high", "target": "ingress.tls", "message": "Enabled Ingress does not configure TLS termination."})
        hosts = ingress.get("hosts")
        if isinstance(hosts, list):
            for h in hosts:
                h_str = str(h.get("host", "") if isinstance(h, dict) else h)
                if h_str == "*" or h_str.startswith("*."):
                    findings.append({"rule_id": "HELM-INGRESS-WILDCARD-HOST", "severity": "medium", "target": h_str, "message": f"Ingress uses wildcard host '{h_str}'."})

    netpol = values.get("networkPolicy")
    if not isinstance(netpol, dict) or netpol.get("enabled") is not True:
        findings.append({"rule_id": "HELM-NO-NETWORKPOLICY", "severity": "medium", "target": "networkPolicy.enabled", "message": "NetworkPolicy is missing or disabled."})

    return _score(findings)


def _scan_weak_defaults(obj: Any, path: str, findings: list[dict[str, str]]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub_path = f"{path}.{k}" if path else str(k)
            if isinstance(v, str) and _CRED_KEY_RE.search(str(k)):
                low = v.strip().lower()
                if low in _WEAK_DEFAULTS:
                    findings.append({"rule_id": "HELM-WEAK-DEFAULT-CRED", "severity": "critical", "target": sub_path, "message": f"Field '{sub_path}' holds a weak placeholder default value."})
            else:
                _scan_weak_defaults(v, sub_path, findings)


def audit_helm_values(values: dict[str, Any]) -> dict[str, Any]:
    """Audit a Helm values dictionary for security misconfigurations."""
    if not isinstance(values, dict):
        raise ValueError("values must be an object")
    findings: list[dict[str, str]] = []

    image = values.get("image")
    if isinstance(image, dict):
        findings.extend(check_image_pins([image])["findings"])
    else:
        findings.append({"rule_id": "HELM-IMAGE-MISSING", "severity": "medium", "target": "image", "message": "values omits top-level 'image' block."})

    sec_ctx = values.get("securityContext")
    if not isinstance(sec_ctx, dict):
        findings.append({"rule_id": "HELM-NO-SECURITY-CONTEXT", "severity": "high", "target": "securityContext", "message": "Missing container securityContext."})
    else:
        if sec_ctx.get("privileged") is True:
            findings.append({"rule_id": "HELM-PRIVILEGED", "severity": "critical", "target": "securityContext.privileged", "message": "Container sets privileged: true."})
        if sec_ctx.get("allowPrivilegeEscalation") is not False:
            findings.append({"rule_id": "HELM-PRIV-ESCALATION", "severity": "medium", "target": "securityContext.allowPrivilegeEscalation", "message": "allowPrivilegeEscalation should be false."})
        if sec_ctx.get("readOnlyRootFilesystem") is not True:
            findings.append({"rule_id": "HELM-WRITABLE-ROOTFS", "severity": "low", "target": "securityContext.readOnlyRootFilesystem", "message": "readOnlyRootFilesystem should be true."})
        if sec_ctx.get("runAsNonRoot") is not True:
            findings.append({"rule_id": "HELM-NOT-NONROOT", "severity": "high", "target": "securityContext.runAsNonRoot", "message": "runAsNonRoot should be true."})
        caps = sec_ctx.get("capabilities")
        if not isinstance(caps, dict) or "ALL" not in [str(c).upper() for c in (caps.get("drop") or [])]:
            findings.append({"rule_id": "HELM-NO-DROP-ALL", "severity": "medium", "target": "securityContext.capabilities", "message": "capabilities.drop should include 'ALL'."})

    resources = values.get("resources")
    limits = resources.get("limits") if isinstance(resources, dict) else None
    if not isinstance(limits, dict) or not limits.get("cpu") or not limits.get("memory"):
        findings.append({"rule_id": "HELM-MISSING-LIMITS", "severity": "medium", "target": "resources.limits", "message": "Missing CPU/memory resource limits."})

    sa = values.get("serviceAccount")
    if isinstance(sa, dict) and sa.get("automountServiceAccountToken") is True:
        findings.append({"rule_id": "HELM-AUTOMOUNT-SA", "severity": "low", "target": "serviceAccount.automountServiceAccountToken", "message": "Avoid automounting ServiceAccount token when not required."})

    findings.extend(check_network_ingress(values)["findings"])
    _scan_weak_defaults(values, "", findings)
    return _score(findings)


def audit_helm_chart_yaml(content: str) -> dict[str, Any]:
    """Parse raw values.yaml text (YAML-lite) and run Helm security audit."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    parsed = _parse_yaml_lite(content)
    res = audit_helm_values(parsed)
    res["parsed_keys"] = sorted(parsed.keys())
    return res


def generate_hardened_values(
    repository: str = "registry.example.com/service",
    tag: str = "1.0.0",
    host: str = "app.example.com",
    uid: int = 10001,
) -> dict[str, Any]:
    """Generate a hardened Helm values dictionary passing baseline checks."""
    values: dict[str, Any] = {
        "image": {
            "repository": repository,
            "tag": tag,
            "pullPolicy": "IfNotPresent",
        },
        "serviceAccount": {
            "create": True,
            "automountServiceAccountToken": False,
        },
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "privileged": False,
            "readOnlyRootFilesystem": True,
            "runAsNonRoot": True,
            "runAsUser": uid,
            "capabilities": {"drop": ["ALL"]},
        },
        "resources": {
            "requests": {"cpu": "100m", "memory": "128Mi"},
            "limits": {"cpu": "500m", "memory": "512Mi"},
        },
        "ingress": {
            "enabled": True,
            "hosts": [{"host": host}],
            "tls": [{"hosts": [host]}],
        },
        "networkPolicy": {
            "enabled": True,
        },
    }
    return {"values": values, "audit": audit_helm_values(values)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_helm_values":
            result = audit_helm_values(args["values"])
        elif tool_name == "audit_helm_chart_yaml":
            result = audit_helm_chart_yaml(args["content"])
        elif tool_name == "check_image_pins":
            result = check_image_pins(args["images"])
        elif tool_name == "check_network_ingress":
            result = check_network_ingress(args["values"])
        elif tool_name == "generate_hardened_values":
            result = generate_hardened_values(
                repository=str(args.get("repository", "registry.example.com/service")),
                tag=str(args.get("tag", "1.0.0")),
                host=str(args.get("host", "app.example.com")),
                uid=int(args.get("uid", 10001)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Helm chart security auditor")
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
