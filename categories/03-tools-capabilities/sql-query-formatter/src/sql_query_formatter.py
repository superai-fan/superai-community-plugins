"""Pure-stdlib offline SQL lexer, formatter, minifier, linter, and reference extractor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-query-formatter"

_KEYWORDS: frozenset[str] = frozenset({
    "SELECT", "DISTINCT", "FROM", "WHERE", "AND", "OR", "NOT", "IN", "IS", "NULL",
    "AS", "JOIN", "INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "NATURAL",
    "ON", "USING", "GROUP", "BY", "HAVING", "ORDER", "ASC", "DESC", "NULLS", "FIRST",
    "LAST", "LIMIT", "OFFSET", "UNION", "INTERSECT", "EXCEPT", "ALL", "WITH",
    "RECURSIVE", "INSERT", "INTO", "VALUES", "UPDATE", "SET", "DELETE", "CREATE",
    "TABLE", "VIEW", "INDEX", "DROP", "ALTER", "TRUNCATE", "CASE", "WHEN", "THEN",
    "ELSE", "END", "EXISTS", "BETWEEN", "LIKE", "ILIKE", "CAST", "COALESCE", "OVER",
    "PARTITION", "WINDOW", "ROWS", "RANGE", "RETURNING", "CONFLICT", "DO", "NOTHING",
    "TRUE", "FALSE", "IF", "UNIQUE", "PRIMARY", "KEY", "FOREIGN", "REFERENCES",
    "DEFAULT", "CHECK", "CONSTRAINT", "AUTO_INCREMENT", "AUTOINCREMENT", "TEMP",
    "TEMPORARY", "EXPLAIN", "ANALYZE", "BEGIN", "COMMIT", "ROLLBACK",
})

_CLAUSE_STARTERS: frozenset[str] = frozenset({
    "SELECT", "FROM", "WHERE", "HAVING", "LIMIT", "OFFSET", "UNION", "INTERSECT",
    "EXCEPT", "VALUES", "SET", "RETURNING", "WITH", "UPDATE", "DELETE", "INSERT",
})

_JOIN_MODIFIERS: frozenset[str] = frozenset({"INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "NATURAL"})
_MULTI_OPS: tuple[str, ...] = ("->>", "<>", "!=", "<=", ">=", "::", "||", "->")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "format_sql",
        "description": "Format SQL with keyword case, indent width, comma placement, and comment preservation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "keyword_case": {"type": "string", "enum": ["upper", "lower", "preserve"]},
                "indent_size": {"type": "integer"},
                "comma_style": {"type": "string", "enum": ["trailing", "leading"]},
                "preserve_comments": {"type": "boolean"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "minify_sql",
        "description": "Safely minify SQL while preserving literals and optional block comments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "keep_block_comments": {"type": "boolean"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "lint_sql",
        "description": "Lint SQL for anti-patterns and dialect compatibility (ansi/postgres/mysql/sqlite).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "dialect": {"type": "string", "enum": ["ansi", "postgres", "mysql", "sqlite"]},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "extract_references",
        "description": "Extract CTEs, tables, aliases, join types, columns, and statement types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "tokenize_sql",
        "description": "Tokenize SQL into structured lexer tokens with line and column positions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "include_whitespace": {"type": "boolean"},
            },
            "required": ["sql"],
        },
    },
]


def tokenize_sql(sql: str, include_whitespace: bool = False) -> list[dict[str, Any]]:
    """Lex SQL text into structured tokens preserving comments and literals."""
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    tokens: list[dict[str, Any]] = []
    n = len(sql)
    pos = 0
    line = 1
    col = 1

    def advance(count: int) -> str:
        nonlocal pos, line, col
        chunk = sql[pos : pos + count]
        newlines = chunk.count("\n")
        if newlines:
            line += newlines
            col = len(chunk) - chunk.rfind("\n")
        else:
            col += count
        pos += count
        return chunk

    while pos < n:
        ch = sql[pos]
        start_line, start_col = line, col
        if ch.isspace():
            end = pos + 1
            while end < n and sql[end].isspace():
                end += 1
            val = advance(end - pos)
            if include_whitespace:
                tokens.append({"type": "WHITESPACE", "value": val, "line": start_line, "col": start_col})
            continue
        if sql.startswith("--", pos):
            nl = sql.find("\n", pos)
            end = n if nl == -1 else nl
            tokens.append({"type": "LINE_COMMENT", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        if sql.startswith("/*", pos):
            close = sql.find("*/", pos + 2)
            end = n if close == -1 else close + 2
            tokens.append({"type": "BLOCK_COMMENT", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        if ch == "'":
            end = pos + 1
            while end < n:
                if sql[end] == "'":
                    if end + 1 < n and sql[end + 1] == "'":
                        end += 2
                        continue
                    end += 1
                    break
                end += 1
            tokens.append({"type": "STRING", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        if ch in ('"', "`", "["):
            closer = "]" if ch == "[" else ch
            end = pos + 1
            while end < n:
                if sql[end] == closer:
                    if closer != "]" and end + 1 < n and sql[end + 1] == closer:
                        end += 2
                        continue
                    end += 1
                    break
                end += 1
            tokens.append({"type": "QUOTED_IDENT", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        if ch == "?" or (ch == ":" and pos + 1 < n and (sql[pos + 1].isalpha() or sql[pos + 1] == "_")) or (
            ch == "$" and pos + 1 < n and sql[pos + 1].isdigit()
        ) or (ch == "%" and pos + 1 < n and sql[pos + 1] in ("s", "d")):
            end = pos + 1
            if ch != "?":
                while end < n and (sql[end].isalnum() or sql[end] == "_"):
                    end += 1
            tokens.append({"type": "PARAM", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        if ch.isdigit():
            end = pos + 1
            while end < n and (sql[end].isdigit() or sql[end] == "."):
                end += 1
            tokens.append({"type": "NUMBER", "value": advance(end - pos), "line": start_line, "col": start_col})
            continue
        matched_op = next((op for op in _MULTI_OPS if sql.startswith(op, pos)), None)
        if matched_op:
            tokens.append({"type": "OPERATOR", "value": advance(len(matched_op)), "line": start_line, "col": start_col})
            continue
        if ch in "(),;.*":
            ttype = "PUNCT" if ch in "(),;" else ("DOT" if ch == "." else "STAR")
            tokens.append({"type": ttype, "value": advance(1), "line": start_line, "col": start_col})
            continue
        if ch in "=<>+-/%|&!~^":
            tokens.append({"type": "OPERATOR", "value": advance(1), "line": start_line, "col": start_col})
            continue
        if ch.isalpha() or ch == "_":
            end = pos + 1
            while end < n and (sql[end].isalnum() or sql[end] in "_$"):
                end += 1
            word = advance(end - pos)
            ttype = "KEYWORD" if word.upper() in _KEYWORDS else "IDENT"
            tokens.append({"type": ttype, "value": word, "line": start_line, "col": start_col})
            continue
        tokens.append({"type": "SYMBOL", "value": advance(1), "line": start_line, "col": start_col})
    return tokens


def _case_kw(word: str, mode: str) -> str:
    if mode == "upper":
        return word.upper()
    if mode == "lower":
        return word.lower()
    return word


def _no_space_before(prev: dict[str, Any] | None, cur: dict[str, Any]) -> bool:
    if prev is None:
        return True
    pv, cv = prev["value"], cur["value"]
    if prev["type"] in ("DOT", "LINE_COMMENT"):
        return True
    if pv == "(" or cv in (")", ",", ";", "."):
        return True
    if pv == "::" or cv == "::":
        return True
    if cv == "(" and prev["type"] in ("IDENT", "KEYWORD") and pv.upper() not in {
        "IN", "AS", "ON", "AND", "OR", "SELECT", "FROM", "WHERE", "VALUES", "USING", "EXISTS", "NOT", "WITH"
    }:
        return True
    return False


def format_sql(
    sql: str,
    keyword_case: str = "upper",
    indent_size: int = 2,
    comma_style: str = "trailing",
    preserve_comments: bool = True,
) -> dict[str, Any]:
    """Pretty-print SQL with clause alignment, CTE/JOIN/CASE indentation, and comments."""
    if keyword_case not in ("upper", "lower", "preserve"):
        raise ValueError("keyword_case must be 'upper', 'lower', or 'preserve'")
    if indent_size < 1 or indent_size > 8:
        raise ValueError("indent_size must be between 1 and 8")
    if comma_style not in ("trailing", "leading"):
        raise ValueError("comma_style must be 'trailing' or 'leading'")

    tokens = tokenize_sql(sql)
    if not preserve_comments:
        tokens = [t for t in tokens if t["type"] not in ("LINE_COMMENT", "BLOCK_COMMENT")]

    unit = " " * indent_size
    lines: list[str] = []
    buf: list[str] = []
    depth = 0
    case_depth = 0
    in_select = False
    in_with = False
    prev: dict[str, Any] | None = None

    def cur_indent(extra: int = 0) -> str:
        return unit * max(0, depth + case_depth + extra)

    def flush(next_indent: int = 0) -> None:
        nonlocal buf
        text = "".join(buf).rstrip()
        if text:
            lines.append(text)
        buf = [cur_indent(next_indent)] if next_indent >= 0 else []

    buf = [""]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        ttype = tok["type"]
        val = _case_kw(tok["value"], keyword_case) if ttype == "KEYWORD" else tok["value"]
        up = tok["value"].upper()
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        nxt_up = nxt["value"].upper() if nxt else ""

        if ttype == "LINE_COMMENT":
            if buf and "".join(buf).strip():
                buf.append(" " + val)
            else:
                buf = [cur_indent() + val]
            flush(0)
            prev = tok
            i += 1
            continue

        if ttype == "BLOCK_COMMENT":
            if buf and "".join(buf).strip():
                buf.append(" " + val)
            else:
                buf = [cur_indent() + val]
            if "\n" in val:
                flush(0)
            prev = tok
            i += 1
            continue

        if up == ";":
            buf.append(";")
            flush(0)
            lines.append("")
            in_select = False
            in_with = False
            depth = 0
            case_depth = 0
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up in ("GROUP", "ORDER", "PARTITION") and nxt_up == "BY":
            flush(0)
            buf = [cur_indent(), f"{val} {_case_kw(nxt['value'], keyword_case)}"]
            in_select = False
            prev = nxt
            i += 2
            continue

        if ttype == "KEYWORD" and up in _JOIN_MODIFIERS and (
            nxt_up == "JOIN" or (nxt_up == "OUTER" and i + 2 < len(tokens) and tokens[i + 2]["value"].upper() == "JOIN")
        ):
            flush(0)
            parts = [val]
            step = 1
            if nxt_up == "OUTER":
                parts.append(_case_kw(tokens[i + 1]["value"], keyword_case))
                parts.append(_case_kw(tokens[i + 2]["value"], keyword_case))
                step = 3
            else:
                parts.append(_case_kw(tokens[i + 1]["value"], keyword_case))
                step = 2
            buf = [cur_indent(), " ".join(parts)]
            in_select = False
            prev = tokens[i + step - 1]
            i += step
            continue

        if ttype == "KEYWORD" and up == "JOIN":
            flush(0)
            buf = [cur_indent(), val]
            in_select = False
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up in _CLAUSE_STARTERS:
            if up == "WITH":
                in_with = True
                if "".join(buf).strip():
                    flush(0)
                buf = [cur_indent(), val]
            elif up == "SELECT":
                in_select = True
                in_with = False
                if "".join(buf).strip():
                    flush(0)
                buf = [cur_indent(), val]
            else:
                in_select = False
                if "".join(buf).strip():
                    flush(0)
                buf = [cur_indent(), val]
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up in ("AND", "OR") and depth >= 0 and not in_select:
            flush(1)
            buf.append(val)
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up == "CASE":
            if buf and not _no_space_before(prev, tok) and "".join(buf).strip():
                buf.append(" ")
            buf.append(val)
            case_depth += 1
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up in ("WHEN", "ELSE") and case_depth > 0:
            flush(0)
            buf = [cur_indent(), val]
            prev = tok
            i += 1
            continue

        if ttype == "KEYWORD" and up == "END" and case_depth > 0:
            case_depth -= 1
            flush(0)
            buf = [cur_indent(), val]
            prev = tok
            i += 1
            continue

        if val == ",":
            if in_select and comma_style == "leading":
                flush(1)
                buf.append(",")
            elif in_select or in_with:
                buf.append(",")
                flush(1 if in_select else 0)
            else:
                buf.append(",")
            prev = tok
            i += 1
            continue

        if val == "(":
            if not _no_space_before(prev, tok) and "".join(buf).strip():
                buf.append(" ")
            buf.append("(")
            if nxt and nxt["type"] == "KEYWORD" and nxt_up in ("SELECT", "WITH"):
                depth += 1
                flush(0)
            prev = tok
            i += 1
            continue

        if val == ")":
            if depth > 0 and prev and prev["value"] != "(":
                depth -= 1
                flush(0)
            buf.append(")")
            prev = tok
            i += 1
            continue

        if not _no_space_before(prev, tok) and "".join(buf).strip():
            buf.append(" ")
        buf.append(val)
        prev = tok
        i += 1

    flush(-1)
    while lines and not lines[-1].strip():
        lines.pop()
    formatted = "\n".join(lines)
    return {
        "formatted": formatted,
        "line_count": len(lines),
        "token_count": len(tokens),
        "keyword_case": keyword_case,
        "indent_size": indent_size,
    }


def minify_sql(sql: str, keep_block_comments: bool = False) -> dict[str, Any]:
    """Minify SQL safely while preserving literals and quoted identifiers."""
    tokens = tokenize_sql(sql)
    out: list[str] = []
    prev: dict[str, Any] | None = None
    for tok in tokens:
        ttype = tok["type"]
        if ttype == "LINE_COMMENT":
            continue
        if ttype == "BLOCK_COMMENT" and not keep_block_comments:
            continue
        if prev is not None and not _no_space_before(prev, tok):
            out.append(" ")
        out.append(tok["value"])
        prev = tok
    minified = "".join(out).strip()
    return {
        "minified": minified,
        "original_length": len(sql),
        "minified_length": len(minified),
        "saved_bytes": max(0, len(sql) - len(minified)),
    }


def _split_statements(tokens: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    stmts: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for tok in tokens:
        if tok["type"] in ("LINE_COMMENT", "BLOCK_COMMENT"):
            continue
        if tok["value"] == ";":
            if cur:
                stmts.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        stmts.append(cur)
    return stmts


def _extract_cte_names(stmt: list[dict[str, Any]]) -> list[str]:
    ctes: list[str] = []
    if not stmt or stmt[0]["value"].upper() != "WITH":
        return ctes
    idx = 1
    if idx < len(stmt) and stmt[idx]["value"].upper() == "RECURSIVE":
        idx += 1
    depth = 0
    while idx < len(stmt):
        tok = stmt[idx]
        if tok["value"] == "(":
            depth += 1
        elif tok["value"] == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            if tok["value"].upper() in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                break
            if tok["type"] in ("IDENT", "QUOTED_IDENT") and idx + 1 < len(stmt) and stmt[idx + 1]["value"].upper() == "AS":
                ctes.append(tok["value"].strip('"`[]'))
        idx += 1
    return ctes


def lint_sql(sql: str, dialect: str = "ansi") -> dict[str, Any]:
    """Check SQL for anti-patterns and dialect compatibility issues."""
    if dialect not in ("ansi", "postgres", "mysql", "sqlite"):
        raise ValueError("dialect must be 'ansi', 'postgres', 'mysql', or 'sqlite'")
    tokens = tokenize_sql(sql)
    findings: list[dict[str, Any]] = []

    def add_issue(rule: str, severity: str, message: str, tok: dict[str, Any] | None = None) -> None:
        findings.append({
            "rule": rule,
            "severity": severity,
            "message": message,
            "line": tok["line"] if tok else 1,
            "col": tok["col"] if tok else 1,
        })

    for stmt_idx, stmt in enumerate(_split_statements(tokens), start=1):
        upper_words = [t["value"].upper() for t in stmt]
        first = stmt[0]
        head_kw = first["value"].upper()
        if head_kw == "WITH":
            for t in stmt:
                if t["type"] == "KEYWORD" and t["value"].upper() in ("SELECT", "UPDATE", "DELETE", "INSERT"):
                    head_kw = t["value"].upper()
                    break

        for i, tok in enumerate(stmt):
            if tok["value"].upper() == "SELECT" and i + 1 < len(stmt):
                nxt = stmt[i + 1]
                if nxt["value"] == "*" or (nxt["value"].upper() == "DISTINCT" and i + 2 < len(stmt) and stmt[i + 2]["value"] == "*"):
                    add_issue("no-select-star", "warning", f"Statement {stmt_idx}: avoid SELECT *; list explicit columns.", nxt)

        if head_kw in ("UPDATE", "DELETE"):
            depth = 0
            has_where = False
            for tok in stmt:
                if tok["value"] == "(":
                    depth += 1
                elif tok["value"] == ")":
                    depth = max(0, depth - 1)
                elif depth == 0 and tok["value"].upper() == "WHERE":
                    has_where = True
                    break
            if not has_where:
                add_issue("missing-where", "error", f"Statement {stmt_idx}: {head_kw} without WHERE clause.", first)

        # Implicit cross join & unaliased subquery in FROM / JOIN
        for i, tok in enumerate(stmt):
            up = tok["value"].upper()
            if up == "FROM":
                depth = 0
                j = i + 1
                while j < len(stmt):
                    cur = stmt[j]
                    cup = cur["value"].upper()
                    if cur["value"] == "(":
                        depth += 1
                    elif cur["value"] == ")":
                        depth = max(0, depth - 1)
                    elif depth == 0:
                        if cup in ("WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "UNION", "INTERSECT", "EXCEPT", "JOIN", "INNER", "LEFT", "RIGHT", "FULL", "CROSS"):
                            break
                        if cur["value"] == ",":
                            add_issue("implicit-cross-join", "warning", "Implicit comma join in FROM clause; use explicit JOIN ... ON.", cur)
                    j += 1
            if up in ("FROM", "JOIN") and i + 1 < len(stmt) and stmt[i + 1]["value"] == "(":
                depth = 0
                close_idx = -1
                for k in range(i + 1, len(stmt)):
                    if stmt[k]["value"] == "(":
                        depth += 1
                    elif stmt[k]["value"] == ")":
                        depth -= 1
                        if depth == 0:
                            close_idx = k
                            break
                if close_idx != -1:
                    after = stmt[close_idx + 1] if close_idx + 1 < len(stmt) else None
                    if after is None or (after["value"].upper() != "AS" and after["type"] not in ("IDENT", "QUOTED_IDENT")):
                        add_issue("unaliased-subquery", "error", "Subquery in FROM/JOIN must have an alias.", stmt[i + 1])

        if "LIMIT" in upper_words and "ORDER" not in upper_words and head_kw == "SELECT":
            add_issue("limit-without-order", "info", "LIMIT used without ORDER BY may return non-deterministic rows.", stmt[upper_words.index("LIMIT")])

        for i, tok in enumerate(stmt):
            if tok["value"].upper() in ("LIKE", "ILIKE") and i + 1 < len(stmt) and stmt[i + 1]["type"] == "STRING":
                lit = stmt[i + 1]["value"].strip("'")
                if lit.startswith("%"):
                    add_issue("leading-wildcard-like", "info", "Leading wildcard in LIKE prevents standard B-tree index usage.", stmt[i + 1])

        # Dialect-specific compatibility checks
        for i, tok in enumerate(stmt):
            val = tok["value"]
            up = val.upper()
            if dialect == "postgres":
                if tok["type"] == "QUOTED_IDENT" and val.startswith("`"):
                    add_issue("dialect-backtick", "error", "PostgreSQL uses double quotes for identifiers, not backticks.", tok)
                if up == "AUTO_INCREMENT":
                    add_issue("dialect-auto-increment", "error", "Use SERIAL or GENERATED AS IDENTITY in PostgreSQL.", tok)
                if up == "IFNULL":
                    add_issue("dialect-ifnull", "warning", "Use COALESCE() instead of IFNULL() in PostgreSQL.", tok)
                if up == "GROUP_CONCAT":
                    add_issue("dialect-group-concat", "error", "Use STRING_AGG() instead of GROUP_CONCAT() in PostgreSQL.", tok)
                if up == "LIMIT" and i + 2 < len(stmt) and stmt[i + 2]["value"] == ",":
                    add_issue("dialect-limit-comma", "error", "PostgreSQL uses LIMIT n OFFSET m syntax.", tok)
            elif dialect == "mysql":
                if up == "ILIKE":
                    add_issue("dialect-ilike", "error", "MySQL does not support ILIKE; use case-insensitive collation or LOWER().", tok)
                if val == "::":
                    add_issue("dialect-pg-cast", "error", "MySQL does not support :: cast operator; use CAST(x AS type).", tok)
                if up == "STRING_AGG":
                    add_issue("dialect-string-agg", "error", "Use GROUP_CONCAT() instead of STRING_AGG() in MySQL.", tok)
                if up == "RETURNING":
                    add_issue("dialect-returning", "error", "MySQL does not support standard RETURNING clause.", tok)
            elif dialect == "sqlite":
                if up == "ILIKE":
                    add_issue("dialect-ilike", "error", "SQLite does not support ILIKE.", tok)
                if val == "::":
                    add_issue("dialect-pg-cast", "error", "SQLite does not support :: cast operator; use CAST(x AS type).", tok)
                if up == "TRUNCATE":
                    add_issue("dialect-truncate", "error", "SQLite does not support TRUNCATE TABLE; use DELETE FROM.", tok)
                if up == "AUTO_INCREMENT":
                    add_issue("dialect-auto-increment", "error", "Use AUTOINCREMENT (single word) in SQLite.", tok)

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    infos = sum(1 for f in findings if f["severity"] == "info")
    return {
        "dialect": dialect,
        "issue_count": len(findings),
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
        "valid": errors == 0,
        "findings": findings,
    }


def extract_references(sql: str) -> dict[str, Any]:
    """Extract statement types, CTEs, tables with aliases, joins, and columns."""
    tokens = tokenize_sql(sql)
    stmts = _split_statements(tokens)
    statement_types: list[str] = []
    all_ctes: list[str] = []
    tables: list[dict[str, Any]] = []
    joins: list[str] = []
    qualified_columns: list[str] = []
    seen_tables: set[tuple[str, str | None]] = set()
    seen_cols: set[str] = set()

    for stmt in stmts:
        ctes = _extract_cte_names(stmt)
        cte_set = {c.lower() for c in ctes}
        all_ctes.extend(ctes)
        st_type = stmt[0]["value"].upper()
        if st_type == "WITH":
            for t in stmt:
                if t["type"] == "KEYWORD" and t["value"].upper() in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    st_type = t["value"].upper()
                    break
        statement_types.append(st_type)

        for i, tok in enumerate(stmt):
            up = tok["value"].upper()
            if up == "JOIN":
                kind = stmt[i - 1]["value"].upper() if i > 0 and stmt[i - 1]["value"].upper() in _JOIN_MODIFIERS else "INNER"
                joins.append(kind)
            if up in ("FROM", "JOIN", "INTO", "UPDATE") and i + 1 < len(stmt):
                nxt = stmt[i + 1]
                if nxt["type"] in ("IDENT", "QUOTED_IDENT"):
                    tname = nxt["value"].strip('"`[]')
                    step = 2
                    if i + 3 < len(stmt) and stmt[i + 2]["value"] == "." and stmt[i + 3]["type"] in ("IDENT", "QUOTED_IDENT"):
                        tname = f"{tname}.{stmt[i + 3]['value'].strip('\"`[]')}"
                        step = 4
                    alias: str | None = None
                    if i + step < len(stmt):
                        cand = stmt[i + step]
                        if cand["value"].upper() == "AS" and i + step + 1 < len(stmt) and stmt[i + step + 1]["type"] in ("IDENT", "QUOTED_IDENT"):
                            alias = stmt[i + step + 1]["value"].strip('"`[]')
                        elif cand["type"] in ("IDENT", "QUOTED_IDENT"):
                            alias = cand["value"].strip('"`[]')
                    if tname.lower() not in cte_set and (tname, alias) not in seen_tables:
                        seen_tables.add((tname, alias))
                        tables.append({"name": tname, "alias": alias, "clause": up})
            if tok["value"] == "." and i > 0 and i + 1 < len(stmt):
                left, right = stmt[i - 1], stmt[i + 1]
                if left["type"] in ("IDENT", "QUOTED_IDENT") and right["type"] in ("IDENT", "QUOTED_IDENT", "STAR"):
                    ref = f"{left['value'].strip('\"`[]')}.{right['value'].strip('\"`[]')}"
                    if ref not in seen_cols and not any(t["name"] == ref for t in tables):
                        seen_cols.add(ref)
                        qualified_columns.append(ref)

    return {
        "statement_count": len(stmts),
        "statement_types": statement_types,
        "ctes": sorted(set(all_ctes)),
        "tables": tables,
        "table_names": sorted({t["name"] for t in tables}),
        "joins": joins,
        "qualified_columns": qualified_columns,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "format_sql":
            res = format_sql(
                sql=args["sql"],
                keyword_case=str(args.get("keyword_case", "upper")),
                indent_size=int(args.get("indent_size", 2)),
                comma_style=str(args.get("comma_style", "trailing")),
                preserve_comments=bool(args.get("preserve_comments", True)),
            )
        elif tool_name == "minify_sql":
            res = minify_sql(
                sql=args["sql"],
                keep_block_comments=bool(args.get("keep_block_comments", False)),
            )
        elif tool_name == "lint_sql":
            res = lint_sql(sql=args["sql"], dialect=str(args.get("dialect", "ansi")))
        elif tool_name == "extract_references":
            res = extract_references(sql=args["sql"])
        elif tool_name == "tokenize_sql":
            toks = tokenize_sql(sql=args["sql"], include_whitespace=bool(args.get("include_whitespace", False)))
            res = {"token_count": len(toks), "tokens": toks}
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL formatter, minifier & linter")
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
