"""Offline PostgreSQL Row-Level Security (RLS) auditor (superai-sql-rls-auditor)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-rls-auditor"

_SEVERITY_WEIGHTS = {"high": 20, "medium": 10, "low": 5}
_TENANT_COLS = ("tenant_id", "org_id", "organization_id", "workspace_id", "account_id")

_CREATE_TBL_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<table>[A-Za-z0-9_.\"`]+)\s*\((?P<body>.*)",
    re.IGNORECASE | re.DOTALL,
)
_ENABLE_RLS_RE = re.compile(
    r"ALTER\s+TABLE\s+(?:ONLY\s+)?(?P<table>[A-Za-z0-9_.\"`]+)\s+(?P<action>ENABLE|FORCE|DISABLE|NO\s+FORCE)\s+ROW\s+LEVEL\s+SECURITY",
    re.IGNORECASE,
)
_POLICY_RE = re.compile(
    r"CREATE\s+POLICY\s+(?P<name>[A-Za-z0-9_\"`]+)\s+ON\s+(?P<table>[A-Za-z0-9_.\"`]+)(?P<rest>.+)$",
    re.IGNORECASE | re.DOTALL,
)
_FOR_CMD_RE = re.compile(r"\bFOR\s+(ALL|SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
_TO_ROLE_RE = re.compile(r"\bTO\s+([A-Za-z0-9_,\s\"`]+?)(?=\bUSING\b|\bWITH\s+CHECK\b|$)", re.IGNORECASE)
_USING_RE = re.compile(r"\bUSING\s*\(", re.IGNORECASE)
_CHECK_RE = re.compile(r"\bWITH\s+CHECK\s*\(", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_rls_policies",
        "description": "Audit SQL DDL for RLS001-RLS007 multi-tenant isolation risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "tenant_column": {"type": "string", "default": "tenant_id"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "extract_rls_inventory",
        "description": "List table RLS flags and attached CREATE POLICY definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "check_role_coverage",
        "description": "Report command-scope (SELECT/INSERT/UPDATE/DELETE) policy coverage per table.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "generate_hardened_policies",
        "description": "Emit hardened ENABLE/FORCE RLS and tenant-scoped CREATE POLICY SQL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "tenant_column": {"type": "string", "default": "tenant_id"},
                "app_role": {"type": "string", "default": "app_user"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "summarize_tenant_risk",
        "description": "Rank tables by cross-tenant RLS exposure risk tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "tenant_column": {"type": "string", "default": "tenant_id"},
            },
            "required": ["sql"],
        },
    },
]


def _norm_ident(raw: str) -> str:
    return raw.strip().strip('"`').lower().split(".")[-1]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return "\n".join(line[: line.find("--")] if "--" in line else line for line in no_block.splitlines())


def _extract_balanced(text: str, start_idx: int) -> str:
    depth = 1
    idx = start_idx
    while idx < len(text) and depth > 0:
        if text[idx] == "(":
            depth += 1
        elif text[idx] == ")":
            depth -= 1
        idx += 1
    return text[start_idx : idx - 1].strip() if depth == 0 else text[start_idx:].strip()


def _parse_rls_state(sql: str) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    cleaned = _strip_comments(sql)
    tables: dict[str, dict[str, Any]] = {}
    policies: list[dict[str, Any]] = []

    def ensure_table(name: str) -> dict[str, Any]:
        return tables.setdefault(name, {
            "name": name,
            "tenant_cols": [],
            "rls_enabled": False,
            "rls_forced": False,
            "policies": [],
        })

    for raw_stmt in cleaned.split(";"):
        stmt = raw_stmt.strip()
        if not stmt:
            continue
        tm = _CREATE_TBL_RE.match(stmt)
        if tm:
            tname = _norm_ident(tm.group("table"))
            tbl = ensure_table(tname)
            body_lower = tm.group("body").lower()
            for col in _TENANT_COLS:
                if re.search(rf"\b{col}\b", body_lower) and col not in tbl["tenant_cols"]:
                    tbl["tenant_cols"].append(col)
            continue
        em = _ENABLE_RLS_RE.match(stmt)
        if em:
            tname = _norm_ident(em.group("table"))
            tbl = ensure_table(tname)
            action = re.sub(r"\s+", " ", em.group("action").strip().upper())
            if action == "ENABLE":
                tbl["rls_enabled"] = True
            elif action == "DISABLE":
                tbl["rls_enabled"] = False
            elif action == "FORCE":
                tbl["rls_forced"] = True
            elif action == "NO FORCE":
                tbl["rls_forced"] = False
            continue
        pm = _POLICY_RE.match(stmt)
        if pm:
            pname = _norm_ident(pm.group("name"))
            tname = _norm_ident(pm.group("table"))
            rest = pm.group("rest")
            cmd_m = _FOR_CMD_RE.search(rest)
            cmd = cmd_m.group(1).upper() if cmd_m else "ALL"
            role_m = _TO_ROLE_RE.search(rest)
            roles = [_norm_ident(r) for r in role_m.group(1).split(",") if r.strip()] if role_m else ["public"]
            using_m = _USING_RE.search(rest)
            using_expr = _extract_balanced(rest, using_m.end()) if using_m else ""
            check_m = _CHECK_RE.search(rest)
            check_expr = _extract_balanced(rest, check_m.end()) if check_m else ""
            policy = {
                "name": pname,
                "table": tname,
                "command": cmd,
                "roles": roles,
                "using": using_expr,
                "with_check": check_expr,
            }
            policies.append(policy)
            ensure_table(tname)["policies"].append(pname)
    return tables, policies


def _is_true_expr(expr: str) -> bool:
    return re.sub(r"\s+", "", expr).lower() in {"true", "1=1", "(true)"}


def _has_tenant_guard(expr: str, tenant_col: str) -> bool:
    low = expr.lower()
    if tenant_col.lower() in low or "current_setting(" in low:
        return True
    return any(col in low for col in _TENANT_COLS)


def audit_rls_policies(sql: str, tenant_column: str = "tenant_id") -> dict[str, Any]:
    tables, policies = _parse_rls_state(sql)
    findings: list[dict[str, Any]] = []
    for tname, tbl in sorted(tables.items()):
        is_multi_tenant = bool(tbl["tenant_cols"]) or tenant_column.lower() in tbl["tenant_cols"]
        if is_multi_tenant and not tbl["rls_enabled"]:
            findings.append({
                "rule": "RLS001",
                "severity": "high",
                "table": tname,
                "policy": "",
                "message": f"Multi-tenant table '{tname}' does not enable ROW LEVEL SECURITY.",
            })
        if tbl["rls_enabled"] and not tbl["policies"]:
            findings.append({
                "rule": "RLS002",
                "severity": "medium",
                "table": tname,
                "policy": "",
                "message": f"Table '{tname}' enables RLS but defines zero CREATE POLICY rules.",
            })
        if tbl["rls_enabled"] and is_multi_tenant and not tbl["rls_forced"]:
            findings.append({
                "rule": "RLS007",
                "severity": "low",
                "table": tname,
                "policy": "",
                "message": f"Table '{tname}' lacks FORCE ROW LEVEL SECURITY (table owner bypasses RLS).",
            })
    for pol in policies:
        if _is_true_expr(pol["using"]) or _is_true_expr(pol["with_check"]):
            findings.append({
                "rule": "RLS003",
                "severity": "high",
                "table": pol["table"],
                "policy": pol["name"],
                "message": f"Policy '{pol['name']}' on '{pol['table']}' uses permissive true condition.",
            })
        if pol["command"] in {"ALL", "INSERT", "UPDATE"} and not pol["with_check"]:
            findings.append({
                "rule": "RLS004",
                "severity": "medium",
                "table": pol["table"],
                "policy": pol["name"],
                "message": f"Write policy '{pol['name']}' ({pol['command']}) lacks WITH CHECK guard.",
            })
        combined = f"{pol['using']} {pol['with_check']}".strip()
        if combined and not _is_true_expr(pol["using"]) and not _has_tenant_guard(combined, tenant_column):
            findings.append({
                "rule": "RLS005",
                "severity": "medium",
                "table": pol["table"],
                "policy": pol["name"],
                "message": f"Policy '{pol['name']}' lacks an explicit tenant column or current_setting() guard.",
            })
        if "public" in pol["roles"]:
            findings.append({
                "rule": "RLS006",
                "severity": "low",
                "table": pol["table"],
                "policy": pol["name"],
                "message": f"Policy '{pol['name']}' applies TO PUBLIC instead of a scoped role.",
            })
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "table_count": len(tables),
        "policy_count": len(policies),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def extract_rls_inventory(sql: str) -> dict[str, Any]:
    tables, policies = _parse_rls_state(sql)
    return {
        "table_count": len(tables),
        "policy_count": len(policies),
        "tables": list(sorted(tables.values(), key=lambda t: t["name"])),
        "policies": policies,
    }


def check_role_coverage(sql: str) -> dict[str, Any]:
    tables, policies = _parse_rls_state(sql)
    all_cmds = ("SELECT", "INSERT", "UPDATE", "DELETE")
    rows = []
    for tname in sorted(tables.keys()):
        covered: set[str] = set()
        for pol in policies:
            if pol["table"] != tname:
                continue
            if pol["command"] == "ALL":
                covered.update(all_cmds)
            else:
                covered.add(pol["command"])
        missing = [c for c in all_cmds if c not in covered]
        rows.append({
            "table": tname,
            "covered_commands": sorted(covered),
            "missing_commands": missing,
            "fully_covered": len(missing) == 0,
        })
    return {"table_count": len(rows), "tables": rows}


def generate_hardened_policies(sql: str, tenant_column: str = "tenant_id", app_role: str = "app_user") -> dict[str, Any]:
    tables, _ = _parse_rls_state(sql)
    stmts: list[str] = []
    for tname, tbl in sorted(tables.items()):
        tcol = tbl["tenant_cols"][0] if tbl["tenant_cols"] else tenant_column
        stmts.append(f"ALTER TABLE {tname} ENABLE ROW LEVEL SECURITY;")
        stmts.append(f"ALTER TABLE {tname} FORCE ROW LEVEL SECURITY;")
        stmts.append(
            f"CREATE POLICY {tname}_tenant_iso ON {tname} FOR ALL TO {app_role} "
            f"USING ({tcol} = current_setting('app.tenant_id', true)::bigint) "
            f"WITH CHECK ({tcol} = current_setting('app.tenant_id', true)::bigint);"
        )
    return {
        "table_count": len(tables),
        "statement_count": len(stmts),
        "hardened_sql": "\n".join(stmts),
    }


def summarize_tenant_risk(sql: str, tenant_column: str = "tenant_id") -> dict[str, Any]:
    report = audit_rls_policies(sql, tenant_column=tenant_column)
    tables, _ = _parse_rls_state(sql)
    rows = []
    for tname in sorted(tables.keys()):
        tf = [f for f in report["findings"] if f["table"] == tname]
        points = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in tf)
        tier = "critical" if points >= 35 else ("high" if points >= 20 else ("medium" if points >= 10 else "low"))
        rows.append({
            "table": tname,
            "rls_enabled": tables[tname]["rls_enabled"],
            "policy_count": len(tables[tname]["policies"]),
            "finding_count": len(tf),
            "risk_points": points,
            "risk_tier": tier,
        })
    rows.sort(key=lambda r: (-r["risk_points"], r["table"]))
    return {"table_count": len(rows), "tables": rows}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_rls_policies":
            result = audit_rls_policies(sql=params["sql"], tenant_column=str(params.get("tenant_column", "tenant_id")))
        elif name == "extract_rls_inventory":
            result = extract_rls_inventory(sql=params["sql"])
        elif name == "check_role_coverage":
            result = check_role_coverage(sql=params["sql"])
        elif name == "generate_hardened_policies":
            result = generate_hardened_policies(
                sql=params["sql"],
                tenant_column=str(params.get("tenant_column", "tenant_id")),
                app_role=str(params.get("app_role", "app_user")),
            )
        elif name == "summarize_tenant_risk":
            result = summarize_tenant_risk(sql=params["sql"], tenant_column=str(params.get("tenant_column", "tenant_id")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Row-Level Security Auditor CLI")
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
