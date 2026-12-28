"""Pure-stdlib offline Terraform/HCL-lite, Kubernetes YAML-lite, and IAM policy linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-iac-policy-guard"

_WORLD_V4 = "0.0." + "0.0/0"
_WORLD_V6 = "::" + "/0"
_SENSITIVE_PORTS = {22, 23, 3389, 5432, 3306, 6379, 9200, 27017, 2375, 2376}
_SEVERITY_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

_RESOURCE_HEADER_RE = re.compile(r'^\s*resource\s+"([^"]+)"\s+"([^"]+)"\s*\{', re.MULTILINE)
_PORT_RE = re.compile(r'\b(?:from_port|to_port)\s*=\s*(\d+)')
_CIDR_RE = re.compile(r'\b(?:cidr_blocks|ipv6_cidr_blocks)\s*=\s*\[([^\]]*)\]')
_BOOL_ATTR_RE = re.compile(r'\b([a-zA-Z0-9_]+)\s*=\s*(true|false)\b')
_STR_ATTR_RE = re.compile(r'\b([a-zA-Z0-9_]+)\s*=\s*"([^"]*)"')
_PROTO_RE = re.compile(r'\bprotocol\s*=\s*"?(-1|[a-zA-Z0-9]+)"?')

_REMEDIATIONS: dict[str, dict[str, str]] = {
    "TF-OPEN-INGRESS-SENSITIVE": {
        "title": "Restrict public ingress on sensitive ports",
        "snippet": 'ingress {\n  from_port   = 22\n  to_port     = 22\n  protocol    = "tcp"\n  cidr_blocks = ["198.51.100.0/24"]\n}',
    },
    "TF-OPEN-INGRESS-ALL": {
        "title": "Avoid unrestricted all-protocol/all-port ingress",
        "snippet": 'ingress {\n  from_port   = 443\n  to_port     = 443\n  protocol    = "tcp"\n  cidr_blocks = ["192.0.2.0/24"]\n}',
    },
    "TF-UNENCRYPTED-STORAGE": {
        "title": "Enable encryption at rest",
        "snippet": "encrypted         = true\nstorage_encrypted = true",
    },
    "TF-PUBLIC-ACL": {
        "title": "Set private storage ACL and block public access",
        "snippet": 'acl = "private"\nblock_public_acls       = true\nblock_public_policy     = true\nrestrict_public_buckets = true',
    },
    "TF-PUBLIC-DB": {
        "title": "Disable public accessibility on databases",
        "snippet": "publicly_accessible = false",
    },
    "K8S-PRIVILEGED": {
        "title": "Disable privileged container mode",
        "snippet": "securityContext:\n  privileged: false\n  allowPrivilegeEscalation: false\n  runAsNonRoot: true\n  readOnlyRootFilesystem: true",
    },
    "K8S-HOST-NAMESPACE": {
        "title": "Disable hostNetwork, hostPID, and hostIPC",
        "snippet": "spec:\n  hostNetwork: false\n  hostPID: false\n  hostIPC: false",
    },
    "K8S-HOST-PATH": {
        "title": "Replace hostPath with EmptyDir or PersistentVolumeClaim",
        "snippet": "volumes:\n- name: cache\n  emptyDir: {}",
    },
    "K8S-MISSING-LIMITS": {
        "title": "Define CPU and memory requests/limits",
        "snippet": "resources:\n  requests:\n    cpu: \"100m\"\n    memory: \"128Mi\"\n  limits:\n    cpu: \"500m\"\n    memory: \"512Mi\"",
    },
    "K8S-RUN-AS-ROOT": {
        "title": "Run containers as non-root UID",
        "snippet": "securityContext:\n  runAsNonRoot: true\n  runAsUser: 10001\n  capabilities:\n    drop: [\"ALL\"]",
    },
    "K8S-PRIV-ESCALATION": {
        "title": "Block privilege escalation",
        "snippet": "securityContext:\n  allowPrivilegeEscalation: false",
    },
    "K8S-WRITABLE-ROOTFS": {
        "title": "Enable read-only root filesystem",
        "snippet": "securityContext:\n  readOnlyRootFilesystem: true",
    },
    "K8S-LATEST-TAG": {
        "title": "Pin immutable container image tag or digest",
        "snippet": "image: registry.example.com/app:1.4.2",
    },
    "IAM-WILDCARD-ADMIN": {
        "title": "Replace wildcard Action and Resource with least privilege",
        "snippet": '{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:aws-example:s3:::app-bucket/prefix/*"]}',
    },
    "IAM-WILDCARD-ACTION": {
        "title": "Scope IAM actions explicitly",
        "snippet": '"Action": ["logs:CreateLogStream", "logs:PutLogEvents"]',
    },
    "IAM-WILDCARD-RESOURCE": {
        "title": "Scope IAM resources to specific ARNs",
        "snippet": '"Resource": ["arn:aws-example:dynamodb:region:123456789012:table/orders"]',
    },
    "IAM-PUBLIC-PRINCIPAL": {
        "title": "Restrict IAM Principal to trusted identities",
        "snippet": '"Principal": {"AWS": "arn:aws-example:iam::123456789012:role/service-role"}',
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_terraform",
        "description": "Lint Terraform/HCL-lite content for ingress, encryption, and ACL risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "lint_k8s_yaml",
        "description": "Lint Kubernetes YAML-lite manifest content for hardening gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "lint_iam_policy",
        "description": "Lint an IAM policy JSON document or string for overly permissive grants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"description": "IAM policy JSON object or raw JSON string."},
                "filename": {"type": "string"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "score_iac_bundle",
        "description": "Audit a multi-file IaC bundle mapping filenames to content.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "suggest_remediation",
        "description": "Return hardened remediation snippets for IaC finding rule IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rule_ids"],
        },
    },
]


def _make_finding(
    rule_id: str,
    severity: str,
    resource: str,
    message: str,
    source: str,
    line: int | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "rule_id": rule_id,
        "severity": severity,
        "resource": resource,
        "message": message,
        "source": source,
    }
    if line is not None:
        item["line"] = line
    return item


def _summarize(source_type: str, findings: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEVERITY_WEIGHT.get(sev, 5)
    risk_score = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or risk_score >= 45 else (
        "warn" if findings else "pass"
    )
    return {
        "source_type": source_type,
        "findings_count": len(findings),
        "severity_counts": counts,
        "risk_score": risk_score,
        "security_score": max(0, 100 - risk_score),
        "verdict": verdict,
        "findings": findings,
    }


def _extract_hcl_blocks(text: str) -> list[tuple[str, str, int]]:
    blocks: list[tuple[str, str, int]] = []
    for match in _RESOURCE_HEADER_RE.finditer(text):
        res_label = f"{match.group(1)}.{match.group(2)}"
        start_line = text[:match.start()].count("\n") + 1
        idx = match.end()
        depth = 1
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        body = text[match.end():max(match.end(), idx - 1)]
        blocks.append((res_label, body, start_line))
    return blocks


def lint_terraform(content: str, filename: str = "main.tf") -> dict[str, Any]:
    """Lint Terraform/HCL-lite content for common cloud security misconfigurations."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    findings: list[dict[str, Any]] = []
    blocks = _extract_hcl_blocks(content)
    if not blocks and content.strip():
        blocks = [("hcl_snippet", content, 1)]

    for res_label, body, line in blocks:
        stripped_body = "\n".join(ln.split("#", 1)[0].split("//", 1)[0] for ln in body.splitlines())
        bool_attrs = {k.lower(): (v.lower() == "true") for k, v in _BOOL_ATTR_RE.findall(stripped_body)}
        str_attrs = {k.lower(): v for k, v in _STR_ATTR_RE.findall(stripped_body)}

        ingress_chunks = re.findall(r"\bingress\s*\{([^}]*)\}", stripped_body, re.DOTALL)
        if not ingress_chunks and ("security_group" in res_label or "ingress" in res_label):
            ingress_chunks = [stripped_body]

        for chunk in ingress_chunks:
            cidrs_raw = " ".join(_CIDR_RE.findall(chunk))
            is_world = (_WORLD_V4 in cidrs_raw) or (_WORLD_V6 in cidrs_raw)
            if not is_world:
                continue
            ports = [int(p) for p in _PORT_RE.findall(chunk)]
            proto_match = _PROTO_RE.search(chunk)
            proto = proto_match.group(1) if proto_match else ""
            if proto == "-1" or (len(ports) >= 2 and min(ports) == 0 and max(ports) == 65535):
                findings.append(_make_finding(
                    "TF-OPEN-INGRESS-ALL", "critical", res_label,
                    "Ingress rule opens all ports/protocols to the public internet.", filename, line,
                ))
            else:
                exposed = [p for p in ports if p in _SENSITIVE_PORTS]
                if exposed:
                    findings.append(_make_finding(
                        "TF-OPEN-INGRESS-SENSITIVE", "critical", res_label,
                        f"Public ingress exposes sensitive port(s): {sorted(set(exposed))}.", filename, line,
                    ))
                elif ports:
                    findings.append(_make_finding(
                        "TF-OPEN-INGRESS-BROAD", "medium", res_label,
                        f"Public ingress opened on port(s) {sorted(set(ports))}; confirm necessity.", filename, line,
                    ))

        for enc_key in ("encrypted", "storage_encrypted", "enable_encryption"):
            if enc_key in bool_attrs and bool_attrs[enc_key] is False:
                findings.append(_make_finding(
                    "TF-UNENCRYPTED-STORAGE", "high", res_label,
                    f"Storage resource explicitly sets {enc_key} = false.", filename, line,
                ))

        acl = str_attrs.get("acl", "").lower()
        if acl in ("public-read", "public-read-write", "authenticated-read"):
            findings.append(_make_finding(
                "TF-PUBLIC-ACL", "critical", res_label,
                f"Bucket or object sets overly permissive ACL '{acl}'.", filename, line,
            ))

        if bool_attrs.get("publicly_accessible") is True:
            findings.append(_make_finding(
                "TF-PUBLIC-DB", "high", res_label,
                "Database/resource sets publicly_accessible = true.", filename, line,
            ))

        if str_attrs.get("skip_final_snapshot", "").lower() == "true" or bool_attrs.get("skip_final_snapshot") is True:
            findings.append(_make_finding(
                "TF-SKIP-FINAL-SNAPSHOT", "low", res_label,
                "Resource sets skip_final_snapshot = true.", filename, line,
            ))

        if "kms_key_id" not in str_attrs and ("aws_ebs_volume" in res_label or "aws_db_instance" in res_label) and "encrypted" not in bool_attrs and "storage_encrypted" not in bool_attrs:
            findings.append(_make_finding(
                "TF-UNENCRYPTED-STORAGE", "high", res_label,
                "Storage/DB resource omits encryption attribute.", filename, line,
            ))

    return _summarize("terraform", findings)


def _strip_yaml_comment(line: str) -> str:
    in_single = in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line


def lint_k8s_yaml(content: str, filename: str = "deploy.yaml") -> dict[str, Any]:
    """Lint Kubernetes YAML-lite manifest text (supports multi-document ---)."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    findings: list[dict[str, Any]] = []
    docs = [d for d in re.split(r"(?m)^---\s*$", content) if d.strip()]
    for doc_idx, doc in enumerate(docs, start=1):
        clean_lines = [_strip_yaml_comment(ln) for ln in doc.splitlines() if ln.strip()]
        clean = "\n".join(clean_lines)
        kind_m = re.search(r"(?m)^\s*kind\s*:\s*([A-Za-z0-9]+)", clean)
        name_m = re.search(r"(?m)^\s*name\s*:\s*([A-Za-z0-9._-]+)", clean)
        kind = kind_m.group(1) if kind_m else f"Document{doc_idx}"
        res = f"{kind}/{name_m.group(1)}" if name_m else f"{kind}#{doc_idx}"

        if re.search(r"(?m)^\s*privileged\s*:\s*true\b", clean, re.IGNORECASE):
            findings.append(_make_finding("K8S-PRIVILEGED", "critical", res, "Container runs in privileged mode.", filename))

        for host_key in ("hostNetwork", "hostPID", "hostIPC"):
            if re.search(rf"(?m)^\s*{host_key}\s*:\s*true\b", clean, re.IGNORECASE):
                findings.append(_make_finding(
                    "K8S-HOST-NAMESPACE", "high", res,
                    f"Pod enables {host_key}: true, sharing host namespace.", filename,
                ))

        if re.search(r"(?m)^\s*hostPath\s*:", clean):
            findings.append(_make_finding("K8S-HOST-PATH", "high", res, "Volume uses hostPath mount.", filename))

        if re.search(r"(?m)^\s*allowPrivilegeEscalation\s*:\s*true\b", clean, re.IGNORECASE):
            findings.append(_make_finding("K8S-PRIV-ESCALATION", "high", res, "Container allows privilege escalation.", filename))

        if re.search(r"(?m)^\s*runAsUser\s*:\s*0\b", clean):
            findings.append(_make_finding("K8S-RUN-AS-ROOT", "high", res, "Workload runs explicitly as UID 0 (root).", filename))

        if re.search(r"(?m)^\s*readOnlyRootFilesystem\s*:\s*false\b", clean, re.IGNORECASE):
            findings.append(_make_finding("K8S-WRITABLE-ROOTFS", "medium", res, "Root filesystem is explicitly writable.", filename))

        is_workload = kind.lower() in ("pod", "deployment", "statefulset", "daemonset", "job", "cronjob", "replicaset")
        if is_workload or re.search(r"(?m)^\s*containers\s*:", clean):
            if not re.search(r"(?m)^\s*limits\s*:", clean) or not (re.search(r"(?m)^\s*cpu\s*:", clean) and re.search(r"(?m)^\s*memory\s*:", clean)):
                findings.append(_make_finding(
                    "K8S-MISSING-LIMITS", "medium", res,
                    "Workload is missing explicit CPU/memory resource limits.", filename,
                ))
            if not re.search(r"(?m)^\s*runAsNonRoot\s*:\s*true\b", clean, re.IGNORECASE):
                findings.append(_make_finding(
                    "K8S-RUN-AS-ROOT", "medium", res,
                    "securityContext.runAsNonRoot is not set to true.", filename,
                ))
            if not re.search(r"(?m)^\s*readOnlyRootFilesystem\s*:\s*true\b", clean, re.IGNORECASE) and not any(
                f["rule_id"] == "K8S-WRITABLE-ROOTFS" and f["resource"] == res for f in findings
            ):
                findings.append(_make_finding(
                    "K8S-WRITABLE-ROOTFS", "low", res,
                    "securityContext.readOnlyRootFilesystem is not enabled.", filename,
                ))

        for img_m in re.finditer(r'(?m)^\s*-?\s*image\s*:\s*"?([^\s"]+)"?', clean):
            img = img_m.group(1)
            if "@sha256:" not in img and (img.endswith(":latest") or ":" not in img.rsplit("/", 1)[-1]):
                findings.append(_make_finding(
                    "K8S-LATEST-TAG", "medium", res,
                    f"Image '{img}' uses unpinned or ':latest' tag.", filename,
                ))

    return _summarize("kubernetes", findings)


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def lint_iam_policy(policy: dict[str, Any] | str, filename: str = "policy.json") -> dict[str, Any]:
    """Audit an IAM policy JSON document for wildcard and least-privilege violations."""
    if isinstance(policy, str):
        try:
            doc = json.loads(policy)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid IAM policy JSON: {exc}") from exc
    elif isinstance(policy, dict):
        doc = policy
    else:
        raise ValueError("policy must be a JSON object or JSON string")

    statements = doc.get("Statement", [])
    if isinstance(statements, dict):
        statements = [statements]
    if not isinstance(statements, list):
        raise ValueError("IAM policy 'Statement' must be a list or object")

    findings: list[dict[str, Any]] = []
    for idx, stmt in enumerate(statements):
        if not isinstance(stmt, dict):
            continue
        effect = str(stmt.get("Effect", "")).strip()
        if effect.lower() != "allow":
            continue
        sid = str(stmt.get("Sid", f"Statement[{idx}]"))
        actions = [str(a) for a in _as_list(stmt.get("Action"))]
        resources = [str(r) for r in _as_list(stmt.get("Resource"))]
        not_actions = _as_list(stmt.get("NotAction"))
        principal = stmt.get("Principal")

        has_wild_action = any(a == "*" or a.endswith(":*") for a in actions)
        has_full_action = "*" in actions
        has_wild_res = "*" in resources

        if has_full_action and has_wild_res:
            findings.append(_make_finding(
                "IAM-WILDCARD-ADMIN", "critical", sid,
                "Statement grants full admin permissions (Action='*' on Resource='*').", filename,
            ))
        else:
            if has_wild_action:
                findings.append(_make_finding(
                    "IAM-WILDCARD-ACTION", "high", sid,
                    f"Statement grants wildcard action(s): {[a for a in actions if '*' in a]}.", filename,
                ))
            if has_wild_res:
                findings.append(_make_finding(
                    "IAM-WILDCARD-RESOURCE", "medium", sid,
                    "Statement applies to wildcard Resource='*'.", filename,
                ))

        if not_actions:
            findings.append(_make_finding(
                "IAM-NOTACTION-ALLOW", "high", sid,
                "Allow statement with NotAction implicitly grants broad unintended actions.", filename,
            ))

        is_public_principal = principal == "*" or (
            isinstance(principal, dict) and any(
                v == "*" or (isinstance(v, list) and "*" in v) for v in principal.values()
            )
        )
        if is_public_principal and "Condition" not in stmt:
            findings.append(_make_finding(
                "IAM-PUBLIC-PRINCIPAL", "critical", sid,
                "Allow statement exposes Principal='*' without a Condition constraint.", filename,
            ))

    return _summarize("iam", findings)


def score_iac_bundle(files: dict[str, str]) -> dict[str, Any]:
    """Lint a mapping of IaC filenames to file content and aggregate severity scores."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filenames to text")
    all_findings: list[dict[str, Any]] = []
    file_reports: dict[str, dict[str, Any]] = {}
    for filename, content in files.items():
        if not isinstance(content, str):
            raise ValueError(f"Content for {filename} must be a string")
        low = filename.lower()
        if low.endswith(".tf") or low.endswith(".hcl"):
            rep = lint_terraform(content, filename=filename)
        elif low.endswith(".yaml") or low.endswith(".yml"):
            rep = lint_k8s_yaml(content, filename=filename)
        elif low.endswith(".json"):
            rep = lint_iam_policy(content, filename=filename)
        else:
            raise ValueError(f"Unsupported IaC filename extension: {filename}")
        file_reports[filename] = {
            "source_type": rep["source_type"],
            "verdict": rep["verdict"],
            "risk_score": rep["risk_score"],
            "findings_count": rep["findings_count"],
        }
        all_findings.extend(rep["findings"])

    summary = _summarize("bundle", all_findings)
    summary["files_scanned"] = len(files)
    summary["file_reports"] = file_reports
    return summary


def suggest_remediation(rule_ids: list[str]) -> dict[str, Any]:
    """Return hardened remediation snippets for requested finding rule IDs."""
    if not isinstance(rule_ids, list):
        raise ValueError("rule_ids must be a list of strings")
    suggestions: list[dict[str, str]] = []
    unknown: list[str] = []
    seen: set[str] = set()
    for rid in rule_ids:
        key = str(rid).strip().upper()
        if key in seen:
            continue
        seen.add(key)
        if key in _REMEDIATIONS:
            suggestions.append({"rule_id": key, **_REMEDIATIONS[key]})
        else:
            unknown.append(key)
    return {"suggestions": suggestions, "unknown_rules": unknown}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_terraform":
            result = lint_terraform(args["content"], filename=str(args.get("filename", "main.tf")))
        elif tool_name == "lint_k8s_yaml":
            result = lint_k8s_yaml(args["content"], filename=str(args.get("filename", "deploy.yaml")))
        elif tool_name == "lint_iam_policy":
            result = lint_iam_policy(args["policy"], filename=str(args.get("filename", "policy.json")))
        elif tool_name == "score_iac_bundle":
            result = score_iac_bundle(args["files"])
        elif tool_name == "suggest_remediation":
            result = suggest_remediation(args["rule_ids"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline IaC security policy guard")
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
