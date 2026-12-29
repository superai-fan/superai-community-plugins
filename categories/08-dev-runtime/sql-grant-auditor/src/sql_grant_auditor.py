"""Offline SQL GRANT/REVOKE/ROLE privilege auditor (superai-sql-grant-auditor)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-grant-auditor"

_SEVERITY_WEIGHTS = {"high": 20, "medium": 10, "low": 5}
_DESTRUCTIVE_PRIVS = frozenset({"DELETE", "TRUNCATE", "DROP", "ALTER", "SUPER", "ALL", "ALL PRIVILEGES"})
_READER_HINTS = ("reader", "readonly", "read_only", "ro", "viewer", "analyst", "report")
_HIGH_RISK_ROLE_FLAGS = ("SUPERUSER", "BYPASSRLS", "CREATEROLE", "CREATEDB")

_GRANT_OBJ_RE = re.compile(
    r"^\s*GRANT\s+(?P<privs>.+?)\s+ON\s+(?:(?P<obj_type>TABLE|SCHEMA|DATABASE|SEQUENCE|FUNCTION|ALL\s+TABLES\s+IN\s+SCHEMA)\s+)?(?P<obj>[^\s]+)\s+TO\s+(?P<grantees>.+?)(?P<opt>\s+WITH\s+(?:GRANT|ADMIN)\s+OPTION)?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_REVOKE_OBJ_RE = re.compile(
    r"^\s*REVOKE\s+(?:(?:GRANT|ADMIN)\s+OPTION\s+FOR\s+)?(?P<privs>.+?)\s+ON\s+(?:(?P<obj_type>TABLE|SCHEMA|DATABASE|SEQUENCE|FUNCTION|ALL\s+TABLES\s+IN\s+SCHEMA)\s+)?(?P<obj>[^\s]+)\s+FROM\s+(?P<grantees>.+?)(?:\s+CASCADE|\s+RESTRICT)?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_GRANT_ROLE_RE = re.compile(
    r"^\s*GRANT\s+(?P<roles>.+?)\s+TO\s+(?P<grantees>.+?)(?P<opt>\s+WITH\s+ADMIN\s+OPTION)?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_REVOKE_ROLE_RE = re.compile(
    r"^\s*REVOKE\s+(?:ADMIN\s+OPTION\s+FOR\s+)?(?P<roles>.+?)\s+FROM\s+(?P<grantees>.+?)(?:\s+CASCADE|\s+RESTRICT)?\s*$",
    re.IGNORECASE | re.DOTALL,
)
_CREATE_ROLE_RE = re.compile(
    r"^\s*CREATE\s+(?:ROLE|USER)\s+(?P<name>[A-Za-z0-9_.\"`]+)(?P<attrs>.*)$",
    re.IGNORECASE | re.DOTALL,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sql_grants",
        "description": "Audit SQL GRANT/REVOKE/ROLE statements for SG001-SG007 privilege risks.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "detect_role_cycles",
        "description": "Build the role inheritance graph and report direct or indirect cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "build_privilege_matrix",
        "description": "Compute effective role-to-object privilege matrix after grants and revokes.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "generate_least_priv_diff",
        "description": "Emit REVOKE and scoped GRANT remediation SQL for risky privilege findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "summarize_role_risk",
        "description": "Rank roles by blast radius, destructive privileges, and delegation exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    lines = []
    for line in no_block.splitlines():
        cut = line.find("--")
        lines.append(line[:cut] if cut >= 0 else line)
    return "\n".join(lines)


def _split_statements(sql: str) -> list[str]:
    cleaned = _strip_comments(sql)
    return [part.strip() for part in cleaned.split(";") if part.strip()]


def _norm_ident(raw: str) -> str:
    return raw.strip().strip('"`').lower()


def _split_list(raw: str) -> list[str]:
    return [_norm_ident(item) for item in raw.split(",") if item.strip()]


def _parse_privs(raw: str) -> list[str]:
    out: list[str] = []
    for part in raw.split(","):
        p = re.sub(r"\s+", " ", part.strip().upper())
        if p:
            out.append(p)
    return out


def _parse_statements(sql: str) -> list[dict[str, Any]]:
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    parsed: list[dict[str, Any]] = []
    for idx, stmt in enumerate(_split_statements(sql), start=1):
        m = _CREATE_ROLE_RE.match(stmt)
        if m:
            attrs_upper = m.group("attrs").upper()
            flags = [flag for flag in _HIGH_RISK_ROLE_FLAGS if re.search(rf"\b{flag}\b", attrs_upper)]
            parsed.append({"index": idx, "kind": "create_role", "role": _norm_ident(m.group("name")), "flags": flags, "raw": stmt})
            continue
        m = _GRANT_OBJ_RE.match(stmt)
        if m:
            parsed.append({
                "index": idx,
                "kind": "grant_obj",
                "privs": _parse_privs(m.group("privs")),
                "obj": _norm_ident(m.group("obj")),
                "grantees": _split_list(m.group("grantees")),
                "with_option": bool(m.group("opt")),
                "raw": stmt,
            })
            continue
        m = _REVOKE_OBJ_RE.match(stmt)
        if m:
            parsed.append({
                "index": idx,
                "kind": "revoke_obj",
                "privs": _parse_privs(m.group("privs")),
                "obj": _norm_ident(m.group("obj")),
                "grantees": _split_list(m.group("grantees")),
                "raw": stmt,
            })
            continue
        m = _GRANT_ROLE_RE.match(stmt)
        if m:
            parsed.append({
                "index": idx,
                "kind": "grant_role",
                "roles": _split_list(m.group("roles")),
                "grantees": _split_list(m.group("grantees")),
                "with_option": bool(m.group("opt")),
                "raw": stmt,
            })
            continue
        m = _REVOKE_ROLE_RE.match(stmt)
        if m:
            parsed.append({
                "index": idx,
                "kind": "revoke_role",
                "roles": _split_list(m.group("roles")),
                "grantees": _split_list(m.group("grantees")),
                "raw": stmt,
            })
            continue
    return parsed


def _make_finding(
    rule: str,
    severity: str,
    index: int,
    message: str,
    subject: str,
    remediation: str,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "statement_index": index,
        "subject": subject,
        "message": message,
        "remediation": remediation,
    }


def _find_cycles_in_graph(graph: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(start: str, node: str, path: list[str], visiting: set[str]) -> None:
        for nxt in sorted(graph.get(node, set())):
            if nxt == start:
                ring = path + [start]
                sig = tuple(min(ring[i:-1] + ring[:i] for i in range(len(ring) - 1)))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(ring)
            elif nxt not in visiting:
                visiting.add(nxt)
                path.append(nxt)
                dfs(start, nxt, path, visiting)
                path.pop()
                visiting.remove(nxt)

    for node in sorted(graph.keys()):
        dfs(node, node, [node], {node})
    return cycles


def _build_role_graph(stmts: list[dict[str, Any]]) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {}
    for st in stmts:
        if st["kind"] == "grant_role":
            for grantee in st["grantees"]:
                bucket = graph.setdefault(grantee, set())
                for role in st["roles"]:
                    bucket.add(role)
        elif st["kind"] == "revoke_role":
            for grantee in st["grantees"]:
                bucket = graph.get(grantee)
                if bucket:
                    for role in st["roles"]:
                        bucket.discard(role)
    return graph


def detect_role_cycles(sql: str) -> dict[str, Any]:
    stmts = _parse_statements(sql)
    graph = _build_role_graph(stmts)
    cycles = _find_cycles_in_graph(graph)
    edges = [
        {"member": member, "inherits": role}
        for member, roles in sorted(graph.items())
        for role in sorted(roles)
    ]
    return {"cycle_count": len(cycles), "cycles": cycles, "edges": edges}


def build_privilege_matrix(sql: str) -> dict[str, Any]:
    stmts = _parse_statements(sql)
    matrix: dict[str, dict[str, set[str]]] = {}
    orphan_revokes: list[dict[str, Any]] = []
    for st in stmts:
        if st["kind"] == "grant_obj":
            obj = st["obj"]
            for grantee in st["grantees"]:
                target = matrix.setdefault(grantee, {}).setdefault(obj, set())
                for priv in st["privs"]:
                    target.add(priv)
        elif st["kind"] == "revoke_obj":
            obj = st["obj"]
            for grantee in st["grantees"]:
                current = matrix.get(grantee, {}).get(obj, set())
                for priv in st["privs"]:
                    if priv in current:
                        current.remove(priv)
                    elif priv in {"ALL", "ALL PRIVILEGES"} and current:
                        current.clear()
                    else:
                        orphan_revokes.append({
                            "statement_index": st["index"],
                            "grantee": grantee,
                            "object": obj,
                            "privilege": priv,
                        })
                if grantee in matrix and obj in matrix[grantee] and not matrix[grantee][obj]:
                    del matrix[grantee][obj]
    serializable = {
        role: {obj: sorted(privs) for obj, privs in sorted(objs.items())}
        for role, objs in sorted(matrix.items())
    }
    return {"roles": serializable, "orphan_revokes": orphan_revokes}


def audit_sql_grants(sql: str) -> dict[str, Any]:
    stmts = _parse_statements(sql)
    findings: list[dict[str, Any]] = []
    seen_grants: set[tuple[str, str, str]] = set()
    for st in stmts:
        idx = st["index"]
        if st["kind"] == "create_role" and st["flags"]:
            findings.append(_make_finding(
                "SG005", "high", idx,
                f"Role '{st['role']}' created with elevated flags: {', '.join(st['flags'])}.",
                subject=st["role"],
                remediation=f"ALTER ROLE {st['role']} " + " ".join(f"NO{f}" for f in st["flags"]) + ";",
            ))
        elif st["kind"] == "grant_obj":
            privs = st["privs"]
            obj = st["obj"]
            has_wildcard_obj = obj in {"*.*", "*"} or obj.endswith(".*")
            has_all_priv = any(p in {"ALL", "ALL PRIVILEGES"} for p in privs)
            for grantee in st["grantees"]:
                if grantee == "public":
                    findings.append(_make_finding(
                        "SG001", "high", idx,
                        f"Privilege(s) {', '.join(privs)} on {obj} granted to PUBLIC.",
                        subject=f"PUBLIC:{obj}",
                        remediation=f"REVOKE {', '.join(privs)} ON {obj} FROM PUBLIC;",
                    ))
                if st["with_option"]:
                    findings.append(_make_finding(
                        "SG002", "high", idx,
                        f"Delegable WITH GRANT OPTION granted to '{grantee}' on {obj}.",
                        subject=f"{grantee}:{obj}",
                        remediation=f"REVOKE GRANT OPTION FOR {', '.join(privs)} ON {obj} FROM {grantee};",
                    ))
                if has_wildcard_obj or has_all_priv:
                    findings.append(_make_finding(
                        "SG003", "medium", idx,
                        f"Overly broad grant ({', '.join(privs)} ON {obj}) to '{grantee}'.",
                        subject=f"{grantee}:{obj}",
                        remediation=f"REVOKE {', '.join(privs)} ON {obj} FROM {grantee}; GRANT SELECT ON {obj} TO {grantee};",
                    ))
                destructive = [p for p in privs if p in _DESTRUCTIVE_PRIVS]
                if destructive and any(hint in grantee for hint in _READER_HINTS):
                    findings.append(_make_finding(
                        "SG006", "medium", idx,
                        f"Reader-style role '{grantee}' received destructive privileges: {', '.join(destructive)}.",
                        subject=f"{grantee}:{obj}",
                        remediation=f"REVOKE {', '.join(destructive)} ON {obj} FROM {grantee};",
                    ))
                for priv in privs:
                    sig = (grantee, obj, priv)
                    if sig in seen_grants:
                        findings.append(_make_finding(
                            "SG007", "low", idx,
                            f"Redundant duplicate grant {priv} ON {obj} TO {grantee}.",
                            subject=f"{grantee}:{obj}",
                            remediation=f"-- Remove duplicate GRANT {priv} ON {obj} TO {grantee};",
                        ))
                    seen_grants.add(sig)
        elif st["kind"] == "grant_role" and st["with_option"]:
            for grantee in st["grantees"]:
                findings.append(_make_finding(
                    "SG002", "high", idx,
                    f"Delegable WITH ADMIN OPTION granted to '{grantee}' for role(s) {', '.join(st['roles'])}.",
                    subject=grantee,
                    remediation=f"REVOKE ADMIN OPTION FOR {', '.join(st['roles'])} FROM {grantee};",
                ))
    matrix_info = build_privilege_matrix(sql)
    for orphan in matrix_info["orphan_revokes"]:
        findings.append(_make_finding(
            "SG007", "low", orphan["statement_index"],
            f"Orphan REVOKE of {orphan['privilege']} on {orphan['object']} from '{orphan['grantee']}'.",
            subject=f"{orphan['grantee']}:{orphan['object']}",
            remediation="-- Verify privilege grant order or remove obsolete REVOKE.",
        ))
    cycles = detect_role_cycles(sql)["cycles"]
    for cycle in cycles:
        chain = " -> ".join(cycle)
        findings.append(_make_finding(
            "SG004", "high", 0,
            f"Role inheritance cycle detected: {chain}.",
            subject=cycle[0],
            remediation=f"REVOKE {cycle[1]} FROM {cycle[0]};",
        ))
    penalty = sum(_SEVERITY_WEIGHTS.get(item["severity"], 5) for item in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for item in findings:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
    return {
        "score": score,
        "statement_count": len(stmts),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def generate_least_priv_diff(sql: str) -> dict[str, Any]:
    report = audit_sql_grants(sql)
    statements: list[str] = []
    seen: set[str] = set()
    for finding in report["findings"]:
        rem = finding["remediation"].strip()
        if rem and not rem.startswith("--") and rem not in seen:
            seen.add(rem)
            statements.append(rem)
    return {
        "score": report["score"],
        "action_count": len(statements),
        "remediation_sql": "\n".join(statements),
        "actions": statements,
    }


def summarize_role_risk(sql: str) -> dict[str, Any]:
    audit = audit_sql_grants(sql)
    matrix = build_privilege_matrix(sql)["roles"]
    graph = _build_role_graph(_parse_statements(sql))
    roles: set[str] = set(matrix.keys()) | set(graph.keys())
    for finding in audit["findings"]:
        subj = finding["subject"].split(":", 1)[0].lower()
        if subj:
            roles.add(subj)
    summary: list[dict[str, Any]] = []
    for role in sorted(roles):
        objs = matrix.get(role, {})
        priv_count = sum(len(v) for v in objs.values())
        destructive_count = sum(
            1 for privs in objs.values() for p in privs if p in _DESTRUCTIVE_PRIVS
        )
        role_findings = [
            f for f in audit["findings"]
            if f["subject"].split(":", 1)[0].lower() == role
        ]
        risk_points = destructive_count * 12 + len(role_findings) * 8 + priv_count * 2
        tier = "critical" if risk_points >= 35 else ("high" if risk_points >= 20 else ("medium" if risk_points >= 8 else "low"))
        summary.append({
            "role": role,
            "object_count": len(objs),
            "privilege_count": priv_count,
            "destructive_count": destructive_count,
            "inherited_roles": sorted(graph.get(role, set())),
            "finding_count": len(role_findings),
            "risk_points": risk_points,
            "risk_tier": tier,
        })
    summary.sort(key=lambda item: (-item["risk_points"], item["role"]))
    return {"role_count": len(summary), "roles": summary}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_sql_grants":
            result = audit_sql_grants(sql=params["sql"])
        elif name == "detect_role_cycles":
            result = detect_role_cycles(sql=params["sql"])
        elif name == "build_privilege_matrix":
            result = build_privilege_matrix(sql=params["sql"])
        elif name == "generate_least_priv_diff":
            result = generate_least_priv_diff(sql=params["sql"])
        elif name == "summarize_role_risk":
            result = summarize_role_risk(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Grant Privilege Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
