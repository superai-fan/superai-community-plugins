"""Pure-stdlib offline SQL CREATE TABLE DDL differ and safe migration drafter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-ddl-diff-kit"

_CREATE_TBL_RE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(", re.IGNORECASE)
_CREATE_IDX_RE = re.compile(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s+ON\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)", re.IGNORECASE)
_DEFAULT_RE = re.compile(r"\bDEFAULT\s+('[^']*'|[^\s,]+)", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_ddl",
        "description": "Compare v1 vs v2 SQL CREATE TABLE/INDEX DDL snapshots for changes and destructive risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ddl": {"type": "string"},
                "new_ddl": {"type": "string"},
            },
            "required": ["old_ddl", "new_ddl"],
        },
    },
    {
        "name": "parse_snapshot",
        "description": "Parse SQL DDL text into a normalized schema snapshot mapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "draft_migration",
        "description": "Generate safe expand-phase SQL migration steps from v1 DDL to v2 DDL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ddl": {"type": "string"},
                "new_ddl": {"type": "string"},
            },
            "required": ["old_ddl", "new_ddl"],
        },
    },
    {
        "name": "check_destructive",
        "description": "Return only destructive/breaking DDL changes and overall risk verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ddl": {"type": "string"},
                "new_ddl": {"type": "string"},
            },
            "required": ["old_ddl", "new_ddl"],
        },
    },
    {
        "name": "summarize_risk",
        "description": "Return a compact risk score and change-count summary comparing two DDL snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ddl": {"type": "string"},
                "new_ddl": {"type": "string"},
            },
            "required": ["old_ddl", "new_ddl"],
        },
    },
]


def _clean(ident: str) -> str:
    return ident.strip().strip('`"[]').split(".")[-1]


def _split_top(text: str) -> list[str]:
    out: list[str] = []
    depth = 0
    quote: str | None = None
    buf: list[str] = []
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            s = "".join(buf).strip()
            if s:
                out.append(s)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def _extract_body(text: str, open_idx: int) -> str:
    depth = 0
    quote: str | None = None
    for i in range(open_idx, len(text)):
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
    raise ValueError("Unbalanced parentheses in CREATE TABLE statement")


def parse_snapshot(ddl: str) -> dict[str, Any]:
    """Parse CREATE TABLE and CREATE INDEX DDL statements into a normalized snapshot."""
    if not isinstance(ddl, str) or not ddl.strip():
        raise ValueError("ddl must be a non-empty string")
    cleaned = re.sub(r"--[^\n]*", "", ddl)
    tables: dict[str, dict[str, Any]] = {}
    indexes: dict[str, dict[str, Any]] = {}

    for tm in _CREATE_TBL_RE.finditer(cleaned):
        tname = _clean(tm.group(1))
        body = _extract_body(cleaned, tm.end() - 1)
        cols: dict[str, dict[str, Any]] = {}
        raw_defs: dict[str, str] = {}
        for part in _split_top(body):
            up = part.upper().lstrip()
            if up.startswith(("CONSTRAINT ", "FOREIGN KEY", "PRIMARY KEY", "UNIQUE ", "CHECK ")):
                continue
            toks = part.split(None, 2)
            if len(toks) < 2:
                continue
            cname = _clean(toks[0])
            rest = " ".join(toks[1:])
            ctype = toks[1].upper()
            rest_up = rest.upper()
            nullable = not ("PRIMARY KEY" in rest_up or "NOT NULL" in rest_up)
            dm = _DEFAULT_RE.search(rest)
            default_val = dm.group(1) if dm else None
            cols[cname] = {"type": ctype, "nullable": nullable, "default": default_val, "definition": rest}
            raw_defs[cname] = part
        tables[tname] = {"name": tname, "columns": cols, "raw": f"CREATE TABLE {tname} ({body.strip()});"}

    for im in _CREATE_IDX_RE.finditer(cleaned):
        iname = _clean(im.group(1))
        tname = _clean(im.group(2))
        icols = [_clean(c.split()[0]) for c in im.group(3).split(",") if c.strip()]
        indexes[iname] = {"name": iname, "table": tname, "columns": icols}

    return {"table_count": len(tables), "index_count": len(indexes), "tables": tables, "indexes": indexes}


def diff_ddl(old_ddl: str, new_ddl: str) -> dict[str, Any]:
    """Compare v1 vs v2 SQL DDL snapshots."""
    old = parse_snapshot(old_ddl)
    new = parse_snapshot(new_ddl)
    old_t = old["tables"]
    new_t = new["tables"]
    changes: list[dict[str, Any]] = []

    for t in sorted(set(old_t) - set(new_t)):
        changes.append({"kind": "table_dropped", "severity": "critical", "destructive": True, "table": t, "column": None, "detail": f"Table '{t}' dropped"})
    for t in sorted(set(new_t) - set(old_t)):
        changes.append({"kind": "table_added", "severity": "low", "destructive": False, "table": t, "column": None, "detail": f"Table '{t}' added"})

    for t in sorted(set(old_t) & set(new_t)):
        oc = old_t[t]["columns"]
        nc = new_t[t]["columns"]
        for c in sorted(set(oc) - set(nc)):
            changes.append({"kind": "column_dropped", "severity": "critical", "destructive": True, "table": t, "column": c, "detail": f"Column '{t}.{c}' dropped"})
        for c in sorted(set(nc) - set(oc)):
            info = nc[c]
            risky = not info["nullable"] and info["default"] is None
            changes.append({
                "kind": "column_added",
                "severity": "high" if risky else "low",
                "destructive": risky,
                "table": t,
                "column": c,
                "detail": f"Column '{t}.{c}' ({info['type']}) added" + (" NOT NULL without DEFAULT" if risky else ""),
            })
        for c in sorted(set(oc) & set(nc)):
            o_i, n_i = oc[c], nc[c]
            if o_i["type"] != n_i["type"]:
                changes.append({"kind": "type_changed", "severity": "high", "destructive": True, "table": t, "column": c, "detail": f"Column '{t}.{c}' type changed {o_i['type']} -> {n_i['type']}"})
            if o_i["nullable"] and not n_i["nullable"]:
                changes.append({"kind": "nullability_tightened", "severity": "high", "destructive": True, "table": t, "column": c, "detail": f"Column '{t}.{c}' changed NULL -> NOT NULL"})
            elif not o_i["nullable"] and n_i["nullable"]:
                changes.append({"kind": "nullability_relaxed", "severity": "low", "destructive": False, "table": t, "column": c, "detail": f"Column '{t}.{c}' relaxed NOT NULL -> NULL"})
            if o_i["default"] != n_i["default"]:
                changes.append({"kind": "default_changed", "severity": "low", "destructive": False, "table": t, "column": c, "detail": f"Column '{t}.{c}' default {o_i['default']} -> {n_i['default']}"})

    old_i, new_i = old["indexes"], new["indexes"]
    for iname in sorted(set(old_i) - set(new_i)):
        changes.append({"kind": "index_dropped", "severity": "medium", "destructive": True, "table": old_i[iname]["table"], "column": None, "detail": f"Index '{iname}' dropped"})
    for iname in sorted(set(new_i) - set(old_i)):
        changes.append({"kind": "index_added", "severity": "low", "destructive": False, "table": new_i[iname]["table"], "column": None, "detail": f"Index '{iname}' added"})

    destructive = [ch for ch in changes if ch["destructive"]]
    score = min(100, sum(30 if ch["severity"] == "critical" else 18 if ch["severity"] == "high" else 10 if ch["severity"] == "medium" else 2 for ch in changes))
    level = "critical" if any(c["severity"] == "critical" for c in changes) else ("high" if score >= 25 else ("medium" if score >= 10 else "low"))
    return {
        "change_count": len(changes),
        "destructive_count": len(destructive),
        "risk_score": score,
        "risk_level": level,
        "changes": changes,
    }


def draft_migration(old_ddl: str, new_ddl: str) -> dict[str, Any]:
    """Draft safe expand-first SQL migration steps from old_ddl to new_ddl."""
    new = parse_snapshot(new_ddl)
    diff = diff_ddl(old_ddl, new_ddl)
    stmts: list[str] = []
    warnings: list[str] = []
    for ch in diff["changes"]:
        k, t, c = ch["kind"], ch["table"], ch["column"]
        if k == "table_added":
            stmts.append(new["tables"][t]["raw"])
        elif k == "column_added" and c:
            defn = new["tables"][t]["columns"][c]["definition"]
            if ch["destructive"]:
                stmts.append(f"-- REVIEW: add nullable first, backfill, then SET NOT NULL\nALTER TABLE {t} ADD COLUMN {c} {defn};")
                warnings.append(ch["detail"])
            else:
                stmts.append(f"ALTER TABLE {t} ADD COLUMN {c} {defn};")
        elif k == "index_added":
            idx = next((v for v in new["indexes"].values() if v["table"] == t and ch["detail"].startswith(f"Index '{v['name']}'")), None)
            if idx:
                stmts.append(f"CREATE INDEX CONCURRENTLY {idx['name']} ON {t} ({', '.join(idx['columns'])});")
        elif ch["destructive"]:
            stmts.append(f"-- DESTRUCTIVE (manual contract phase): {ch['detail']}")
            warnings.append(ch["detail"])
    return {
        "risk_level": diff["risk_level"],
        "step_count": len(stmts),
        "warning_count": len(warnings),
        "warnings": warnings,
        "migration_sql": "\n".join(stmts),
    }


def check_destructive(old_ddl: str, new_ddl: str) -> dict[str, Any]:
    """Return only destructive/breaking DDL changes."""
    diff = diff_ddl(old_ddl, new_ddl)
    hits = [c for c in diff["changes"] if c["destructive"]]
    return {"safe": len(hits) == 0, "destructive_count": len(hits), "risk_level": diff["risk_level"], "changes": hits}


def summarize_risk(old_ddl: str, new_ddl: str) -> dict[str, Any]:
    """Return compact risk summary comparing two DDL snapshots."""
    diff = diff_ddl(old_ddl, new_ddl)
    return {
        "risk_level": diff["risk_level"],
        "risk_score": diff["risk_score"],
        "change_count": diff["change_count"],
        "destructive_count": diff["destructive_count"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "diff_ddl":
            result = diff_ddl(payload["old_ddl"], payload["new_ddl"])
        elif name == "parse_snapshot":
            result = parse_snapshot(payload["ddl"])
        elif name == "draft_migration":
            result = draft_migration(payload["old_ddl"], payload["new_ddl"])
        elif name == "check_destructive":
            result = check_destructive(payload["old_ddl"], payload["new_ddl"])
        elif name == "summarize_risk":
            result = summarize_risk(payload["old_ddl"], payload["new_ddl"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL DDL schema differ")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
