#!/usr/bin/env python3
"""Zero-trust overlay-network ACL JSON policy linter, simulator, and least-privilege advisor.

Pure Python 3.12 stdlib. Offline analysis only; zero network calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tailnet-acl-lint"

_SEVERITY_PENALTY: dict[str, int] = {
    "CRITICAL": 25,
    "HIGH": 15,
    "MEDIUM": 8,
    "LOW": 4,
    "INFO": 0,
}


def _split_dst(spec: str) -> tuple[str, str]:
    text = str(spec).strip()
    if ":" not in text:
        return text, "*"
    host, port = text.rsplit(":", 1)
    if host in ("tag", "group", "autogroup"):
        return text, "*"
    if port == "*" or all(ch.isdigit() or ch in ",-" for ch in port) and port:
        return host, port
    return text, "*"


def _port_matches(pattern: str, port: int) -> bool:
    pat = str(pattern).strip()
    if pat == "*":
        return True
    for part in pat.split(","):
        tok = part.strip()
        if not tok:
            continue
        if "-" in tok:
            bounds = tok.split("-", 1)
            try:
                lo, hi = int(bounds[0]), int(bounds[1])
            except ValueError:
                continue
            if lo <= port <= hi:
                return True
        else:
            try:
                if int(tok) == port:
                    return True
            except ValueError:
                continue
    return False


def _principal_matches(rule_principal: str, target: str, groups: dict[str, list[str]]) -> bool:
    rp = rule_principal.strip()
    if rp == "*" or rp == target:
        return True
    if rp.startswith("group:") and rp in groups:
        return target in groups[rp]
    return False


def _extract_tags_and_groups(items: list[str], strip_port: bool = False) -> tuple[set[str], set[str]]:
    tags: set[str] = set()
    groups: set[str] = set()
    for raw in items:
        host = _split_dst(raw)[0] if strip_port else str(raw).strip()
        if host.startswith("tag:"):
            tags.add(host)
        elif host.startswith("group:"):
            groups.add(host)
    return tags, groups


def lint_tailnet_acl(policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")

    groups: dict[str, list[str]] = policy.get("groups") or {}
    tag_owners: dict[str, list[str]] = policy.get("tagOwners") or {}
    acls: list[dict[str, Any]] = policy.get("acls") or []
    ssh_rules: list[dict[str, Any]] = policy.get("ssh") or []
    tests: list[dict[str, Any]] = policy.get("tests") or []

    findings: list[dict[str, Any]] = []
    used_tags: set[str] = set()
    used_groups: set[str] = set()
    tested_entities: set[str] = set()
    has_global_allow_all = False

    # Inspect tagOwners
    for tag, owners in tag_owners.items():
        if not str(tag).startswith("tag:"):
            findings.append({
                "code": "INVALID_TAG_NAME",
                "severity": "MEDIUM",
                "location": f"tagOwners.{tag}",
                "message": f"Tag '{tag}' does not start with 'tag:'.",
                "suggestion": "Prefix tag names with 'tag:'.",
            })
        if "*" in (owners or []):
            findings.append({
                "code": "WILDCARD_TAG_OWNER",
                "severity": "HIGH",
                "location": f"tagOwners.{tag}",
                "message": f"Tag '{tag}' allows '*' as owner.",
                "suggestion": "Restrict tagOwners to explicit groups or admins.",
            })
        _, g_refs = _extract_tags_and_groups(list(owners or []))
        for g in g_refs:
            used_groups.add(g)
            if g not in groups:
                findings.append({
                    "code": "UNDEFINED_GROUP",
                    "severity": "HIGH",
                    "location": f"tagOwners.{tag}",
                    "message": f"Referenced group '{g}' is not defined in groups.",
                    "suggestion": f"Define '{g}' in policy.groups.",
                })

    # Inspect ACL rules
    seen_rules: set[tuple[tuple[str, ...], tuple[str, ...], str]] = set()
    for idx, rule in enumerate(acls):
        loc = f"acls[{idx}]"
        action = str(rule.get("action", "")).lower()
        if action != "accept":
            findings.append({
                "code": "INVALID_ACL_ACTION",
                "severity": "MEDIUM",
                "location": loc,
                "message": f"Unexpected ACL action '{action}' (expected 'accept').",
                "suggestion": "Use 'accept'; default posture is implicit deny.",
            })
            continue
        srcs = [str(x) for x in (rule.get("src") or [])]
        dsts = [str(x) for x in (rule.get("dst") or [])]
        proto = str(rule.get("proto", "*")).lower()
        if not srcs or not dsts:
            findings.append({
                "code": "EMPTY_ACL_RULE",
                "severity": "LOW",
                "location": loc,
                "message": "ACL rule has empty src or dst list.",
                "suggestion": "Remove unused rule or specify explicit principals.",
            })
            continue

        sig = (tuple(sorted(srcs)), tuple(sorted(dsts)), proto)
        if sig in seen_rules:
            findings.append({
                "code": "DUPLICATE_ACL_RULE",
                "severity": "LOW",
                "location": loc,
                "message": "Duplicate ACL rule repeats an earlier allow rule.",
                "suggestion": "Remove duplicate rule to keep policy concise.",
            })
        seen_rules.add(sig)

        t_refs_s, g_refs_s = _extract_tags_and_groups(srcs, strip_port=False)
        t_refs_d, g_refs_d = _extract_tags_and_groups(dsts, strip_port=True)
        t_refs = t_refs_s | t_refs_d
        g_refs = g_refs_s | g_refs_d
        used_tags.update(t_refs)
        used_groups.update(g_refs)

        for t in t_refs:
            if t not in tag_owners:
                findings.append({
                    "code": "UNDEFINED_TAG",
                    "severity": "HIGH",
                    "location": loc,
                    "message": f"Tag '{t}' is used in rule but missing from tagOwners.",
                    "suggestion": f"Declare '{t}' in tagOwners with least-privilege owners.",
                })
        for g in g_refs:
            if g not in groups:
                findings.append({
                    "code": "UNDEFINED_GROUP",
                    "severity": "HIGH",
                    "location": loc,
                    "message": f"Group '{g}' is used in rule but missing from groups.",
                    "suggestion": f"Declare '{g}' in groups.",
                })

        wildcard_src = "*" in srcs
        for d in dsts:
            host, port = _split_dst(d)
            if wildcard_src and host == "*" and port == "*":
                has_global_allow_all = True
                findings.append({
                    "code": "OVERBROAD_ALLOW_ALL",
                    "severity": "CRITICAL",
                    "location": loc,
                    "message": "Rule allows '*' to '*:*' (disables zero-trust segmentation).",
                    "suggestion": "Replace with explicit group/tag sources and named ports.",
                })
            elif wildcard_src and host == "*":
                findings.append({
                    "code": "WILDCARD_SRC_DST",
                    "severity": "HIGH",
                    "location": loc,
                    "message": f"Rule allows wildcard '*' to '*:{port}'.",
                    "suggestion": "Scope src and dst to specific tags or groups.",
                })
            elif port == "*":
                findings.append({
                    "code": "WILDCARD_PORT",
                    "severity": "MEDIUM",
                    "location": loc,
                    "message": f"Destination '{d}' exposes all ports.",
                    "suggestion": "Pin explicit ports such as 443, 22, or 5432.",
                })
            elif host == "autogroup:internet" and wildcard_src:
                findings.append({
                    "code": "UNSCOPED_EXIT_NODE",
                    "severity": "HIGH",
                    "location": loc,
                    "message": "All principals ('*') may route traffic to autogroup:internet.",
                    "suggestion": "Limit exit-node access to approved groups or tags.",
                })

    if has_global_allow_all and len(acls) > 1:
        findings.append({
            "code": "SHADOWED_RULES",
            "severity": "MEDIUM",
            "location": "acls",
            "message": "Global '* -> *:*' allow rule shadows more specific ACL rules.",
            "suggestion": "Remove the global wildcard rule so scoped rules take effect.",
        })

    # Inspect SSH rules
    for idx, rule in enumerate(ssh_rules):
        loc = f"ssh[{idx}]"
        srcs = [str(x) for x in (rule.get("src") or [])]
        dsts = [str(x) for x in (rule.get("dst") or [])]
        users = [str(x) for x in (rule.get("users") or [])]
        action = str(rule.get("action", "check")).lower()
        t_refs_s, g_refs_s = _extract_tags_and_groups(srcs, strip_port=False)
        t_refs_d, g_refs_d = _extract_tags_and_groups(dsts, strip_port=True)
        t_refs = t_refs_s | t_refs_d
        g_refs = g_refs_s | g_refs_d
        used_tags.update(t_refs)
        used_groups.update(g_refs)
        if action == "accept" and ("root" in users or "*" in srcs or "*" in dsts):
            findings.append({
                "code": "OVERBROAD_SSH_RULE",
                "severity": "HIGH",
                "location": loc,
                "message": "SSH accept rule grants root or wildcard access without check mode.",
                "suggestion": "Use action 'check', restrict src/dst to groups/tags, and avoid root.",
            })

    # Inspect unreachable tags
    unreachable_tags = sorted(t for t in tag_owners.keys() if t not in used_tags)
    for t in unreachable_tags:
        findings.append({
            "code": "UNREACHABLE_TAG",
            "severity": "LOW",
            "location": f"tagOwners.{t}",
            "message": f"Tag '{t}' is declared in tagOwners but never referenced in rules.",
            "suggestion": "Remove unused tag or add explicit least-privilege rules for it.",
        })

    # Inspect tests coverage
    if not tests:
        findings.append({
            "code": "MISSING_ACL_TESTS",
            "severity": "MEDIUM",
            "location": "tests",
            "message": "Policy defines zero ACL regression tests.",
            "suggestion": "Add 'tests' with both accept and deny assertions.",
        })
    else:
        has_deny = False
        for t in tests:
            if t.get("src"):
                tested_entities.add(str(t["src"]))
            for field_name in ("accept", "deny"):
                vals = t.get(field_name) or []
                if field_name == "deny" and vals:
                    has_deny = True
                for item in vals:
                    host, _ = _split_dst(item)
                    tested_entities.add(host)
        if not has_deny:
            findings.append({
                "code": "MISSING_DENY_TESTS",
                "severity": "LOW",
                "location": "tests",
                "message": "ACL tests only assert 'accept'; no negative 'deny' tests found.",
                "suggestion": "Add deny assertions to prove segmentation holds.",
            })
        untested_tags = sorted(t for t in used_tags if t not in tested_entities)
        if untested_tags:
            findings.append({
                "code": "UNTESTED_TAGS",
                "severity": "LOW",
                "location": "tests",
                "message": f"Used tag(s) lack test coverage: {', '.join(untested_tags)}.",
                "suggestion": "Reference each tag in tests (accept/deny).",
            })

    counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEVERITY_PENALTY.get(sev, 0)
    score = max(0, 100 - penalty)

    return {
        "score": score,
        "grade": "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F",
        "severity_counts": counts,
        "finding_count": len(findings),
        "unreachable_tags": unreachable_tags,
        "defined_tags": sorted(tag_owners.keys()),
        "used_tags": sorted(used_tags),
        "test_count": len(tests),
        "findings": findings,
    }


def suggest_least_privilege(
    policy: dict[str, Any],
    default_ports: list[int] | None = None,
) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")
    ports = [int(p) for p in (default_ports or [443])]
    port_spec = ",".join(str(p) for p in ports)

    groups = policy.get("groups") or {}
    tag_owners = policy.get("tagOwners") or {}
    acls = policy.get("acls") or []

    src_fallback = sorted(groups.keys())[:1] or ["group:operators"]
    dst_tags = sorted(tag_owners.keys()) or ["tag:app"]

    suggested_acls: list[dict[str, Any]] = []
    rewritten_count = 0
    for rule in acls:
        srcs = [str(x) for x in (rule.get("src") or [])]
        dsts = [str(x) for x in (rule.get("dst") or [])]
        needs_rewrite = "*" in srcs or any(_split_dst(d)[0] == "*" or _split_dst(d)[1] == "*" for d in dsts)
        if not needs_rewrite:
            suggested_acls.append(rule)
            continue
        rewritten_count += 1
        new_srcs = src_fallback if "*" in srcs else srcs
        new_dsts: list[str] = []
        for d in dsts:
            host, port = _split_dst(d)
            target_hosts = dst_tags if host == "*" else [host]
            target_port = port_spec if port == "*" else port
            for th in target_hosts:
                new_dsts.append(f"{th}:{target_port}")
        suggested_acls.append({
            "action": "accept",
            "src": new_srcs,
            "dst": sorted(set(new_dsts)),
            "proto": rule.get("proto", "tcp"),
        })

    starter_tests: list[dict[str, Any]] = []
    if suggested_acls:
        sample = suggested_acls[0]
        starter_tests.append({
            "src": sample["src"][0],
            "accept": [sample["dst"][0]],
            "deny": [f"{dst_tags[0]}:23"],
        })

    return {
        "rewritten_rule_count": rewritten_count,
        "suggested_acls": suggested_acls,
        "starter_tests": starter_tests,
    }


def simulate_acl_access(
    policy: dict[str, Any],
    src: str,
    dst: str,
    port: int,
    proto: str = "tcp",
) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be a JSON object")
    groups: dict[str, list[str]] = policy.get("groups") or {}
    acls: list[dict[str, Any]] = policy.get("acls") or []
    port_num = int(port)
    if not (1 <= port_num <= 65535):
        raise ValueError("port must be between 1 and 65535")
    proto_l = str(proto).lower()

    matched_indices: list[int] = []
    for idx, rule in enumerate(acls):
        if str(rule.get("action", "")).lower() != "accept":
            continue
        r_proto = str(rule.get("proto", "*")).lower()
        if r_proto not in ("*", proto_l):
            continue
        srcs = [str(x) for x in (rule.get("src") or [])]
        if not any(_principal_matches(s, src, groups) for s in srcs):
            continue
        dsts = [str(x) for x in (rule.get("dst") or [])]
        for d in dsts:
            host, port_pat = _split_dst(d)
            if _principal_matches(host, dst, groups) and _port_matches(port_pat, port_num):
                matched_indices.append(idx)
                break

    allowed = bool(matched_indices)
    return {
        "allowed": allowed,
        "decision": "allow" if allowed else "deny",
        "src": src,
        "dst": dst,
        "port": port_num,
        "proto": proto_l,
        "matched_rule_indices": matched_indices,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_tailnet_acl",
        "description": "Audit a zero-trust overlay-network ACL JSON policy for wildcards, undefined/unreachable tags, SSH risks, and missing tests.",
        "inputSchema": {
            "type": "object",
            "properties": {"policy": {"type": "object"}},
            "required": ["policy"],
        },
    },
    {
        "name": "suggest_least_privilege",
        "description": "Rewrite overly broad wildcard ACL rules into tag/port-scoped least-privilege suggestions with starter tests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "default_ports": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "simulate_acl_access",
        "description": "Evaluate whether (src, dst, port, proto) is allowed or denied by the ACL policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "src": {"type": "string"},
                "dst": {"type": "string"},
                "port": {"type": "integer", "minimum": 1, "maximum": 65535},
                "proto": {"type": "string", "default": "tcp"},
            },
            "required": ["policy", "src", "dst", "port"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_tailnet_acl":
            return {"ok": True, "result": lint_tailnet_acl(args["policy"])}
        if tool_name == "suggest_least_privilege":
            return {
                "ok": True,
                "result": suggest_least_privilege(args["policy"], args.get("default_ports")),
            }
        if tool_name == "simulate_acl_access":
            return {
                "ok": True,
                "result": simulate_acl_access(
                    policy=args["policy"],
                    src=args["src"],
                    dst=args["dst"],
                    port=args["port"],
                    proto=args.get("proto", "tcp"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PLUGIN_ID} CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
