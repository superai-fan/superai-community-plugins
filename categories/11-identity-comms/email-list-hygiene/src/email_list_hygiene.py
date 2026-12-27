"""Pure-stdlib mailing-list hygiene, role-account, and typo auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-list-hygiene"

LOCAL_PART_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*$")
LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")

ROLE_PREFIXES = {
    "admin", "administrator", "billing", "compliance", "contact", "feedback",
    "help", "helpdesk", "hr", "info", "jobs", "legal", "marketing", "noreply",
    "no-reply", "office", "ops", "postmaster", "privacy", "sales", "security",
    "support", "team", "webmaster",
}

DEFAULT_DISPOSABLE_DOMAINS = {
    "disposable.test", "tempbox.test", "throwaway.local", "trashmail.test",
    "maildrop.test", "burner.test", "10min.test",
}

DEFAULT_KNOWN_DOMAINS = (
    "example.com", "example.org", "example.net",
    "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
    "proton.me", "fastmail.com", "qq.com", "163.com",
)

DOT_INSENSITIVE_DOMAINS = {"gmail.com", "googlemail.com"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_email_list",
        "description": "Audit a list of email addresses for syntax, role prefixes, disposables, typos, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "addresses": {"type": "array", "items": {"type": "string"}},
                "known_domains": {"type": "array", "items": {"type": "string"}},
                "disposable_domains": {"type": "array", "items": {"type": "string"}},
                "strip_plus_tags": {"type": "boolean"},
            },
            "required": ["addresses"],
        },
    },
    {
        "name": "suggest_domain_fixes",
        "description": "Detect likely mistyped email domains using Levenshtein edit distance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "addresses": {"type": "array", "items": {"type": "string"}},
                "known_domains": {"type": "array", "items": {"type": "string"}},
                "max_distance": {"type": "integer", "minimum": 1, "maximum": 3},
            },
            "required": ["addresses"],
        },
    },
    {
        "name": "deduplicate_addresses",
        "description": "Canonicalize and deduplicate email addresses preserving first occurrence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "addresses": {"type": "array", "items": {"type": "string"}},
                "strip_plus_tags": {"type": "boolean"},
                "collapse_dots": {"type": "boolean"},
            },
            "required": ["addresses"],
        },
    },
    {
        "name": "classify_role_and_disposable",
        "description": "Classify valid addresses into personal, role_account, and disposable buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "addresses": {"type": "array", "items": {"type": "string"}},
                "role_prefixes": {"type": "array", "items": {"type": "string"}},
                "disposable_domains": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["addresses"],
        },
    },
    {
        "name": "render_hygiene_markdown",
        "description": "Render a concise Markdown summary report of mailing-list hygiene results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "addresses": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["addresses"],
        },
    },
]


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur[j] = min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


def _syntax_check(raw: str) -> tuple[bool, str, str, str]:
    addr = str(raw).strip()
    if not addr:
        return False, "empty", "", ""
    if any(ch.isspace() for ch in addr):
        return False, "contains_whitespace", "", ""
    if len(addr) > 254:
        return False, "exceeds_254_chars", "", ""
    if addr.count("@") != 1:
        return False, "invalid_at_count", "", ""
    local, domain = addr.split("@", 1)
    if not local or len(local) > 64:
        return False, "invalid_local_length", local, domain.lower()
    if not LOCAL_PART_RE.match(local):
        return False, "invalid_local_syntax", local, domain.lower()
    dom = domain.lower()
    if "." not in dom or len(dom) > 253:
        return False, "invalid_domain", local, dom
    labels = dom.split(".")
    if any(not LABEL_RE.match(lbl) for lbl in labels) or len(labels[-1]) < 2:
        return False, "invalid_domain_label", local, dom
    return True, "ok", local, dom


def _canonicalize(local: str, domain: str, strip_plus_tags: bool, collapse_dots: bool) -> str:
    loc = local.lower()
    if strip_plus_tags and "+" in loc:
        loc = loc.split("+", 1)[0]
    if collapse_dots and domain in DOT_INSENSITIVE_DOMAINS:
        loc = loc.replace(".", "")
    return f"{loc}@{domain}"


def _best_domain_fix(domain: str, known: tuple[str, ...], max_distance: int) -> tuple[str | None, int]:
    if domain in known:
        return None, 0
    best: str | None = None
    best_dist = max_distance + 1
    for cand in known:
        if abs(len(domain) - len(cand)) > max_distance:
            continue
        dist = _edit_distance(domain, cand)
        if 0 < dist <= max_distance and dist < best_dist:
            best_dist = dist
            best = cand
    return (best, best_dist) if best is not None else (None, 0)


def suggest_domain_fixes(
    addresses: list[str],
    known_domains: list[str] | None = None,
    max_distance: int = 2,
) -> dict[str, Any]:
    """Identify likely mistyped domains and recommend nearest canonical domains."""
    if not isinstance(addresses, list):
        raise ValueError("addresses must be a list")
    known = tuple(sorted({d.strip().lower() for d in (known_domains or DEFAULT_KNOWN_DOMAINS) if d.strip()}))
    suggestions: list[dict[str, Any]] = []
    for raw in addresses:
        ok, _, local, dom = _syntax_check(raw)
        if not ok:
            continue
        fix, dist = _best_domain_fix(dom, known, int(max_distance))
        if fix is not None:
            suggestions.append({
                "original": str(raw).strip(),
                "domain": dom,
                "suggested_domain": fix,
                "suggested_address": f"{local}@{fix}",
                "edit_distance": dist,
            })
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def deduplicate_addresses(
    addresses: list[str],
    strip_plus_tags: bool = True,
    collapse_dots: bool = True,
) -> dict[str, Any]:
    """Canonicalize and deduplicate email addresses preserving first occurrence."""
    if not isinstance(addresses, list):
        raise ValueError("addresses must be a list")
    seen: dict[str, str] = {}
    unique: list[str] = []
    duplicates: list[dict[str, str]] = []
    invalid = 0
    for raw in addresses:
        ok, _, local, dom = _syntax_check(raw)
        if not ok:
            invalid += 1
            continue
        canon = _canonicalize(local, dom, strip_plus_tags, collapse_dots)
        cleaned = f"{local}@{dom}"
        if canon in seen:
            duplicates.append({"duplicate": cleaned, "canonical": canon, "kept": seen[canon]})
        else:
            seen[canon] = cleaned
            unique.append(cleaned)
    return {
        "input_count": len(addresses),
        "unique_count": len(unique),
        "duplicate_count": len(duplicates),
        "invalid_count": invalid,
        "unique_addresses": unique,
        "duplicates": duplicates,
    }


def classify_role_and_disposable(
    addresses: list[str],
    role_prefixes: list[str] | None = None,
    disposable_domains: list[str] | None = None,
) -> dict[str, Any]:
    """Classify valid addresses into personal, role_account, and disposable categories."""
    if not isinstance(addresses, list):
        raise ValueError("addresses must be a list")
    roles = {r.strip().lower() for r in (role_prefixes or ROLE_PREFIXES) if r.strip()}
    disposables = {d.strip().lower() for d in (disposable_domains or DEFAULT_DISPOSABLE_DOMAINS) if d.strip()}
    buckets: dict[str, list[str]] = {"personal": [], "role_account": [], "disposable": []}
    for raw in addresses:
        ok, _, local, dom = _syntax_check(raw)
        if not ok:
            continue
        base_local = local.lower().split("+", 1)[0]
        cleaned = f"{local}@{dom}"
        if dom in disposables:
            buckets["disposable"].append(cleaned)
        elif base_local in roles:
            buckets["role_account"].append(cleaned)
        else:
            buckets["personal"].append(cleaned)
    return {
        "counts": {k: len(v) for k, v in buckets.items()},
        "buckets": buckets,
    }


def audit_email_list(
    addresses: list[str],
    known_domains: list[str] | None = None,
    disposable_domains: list[str] | None = None,
    strip_plus_tags: bool = True,
) -> dict[str, Any]:
    """Run complete hygiene auditing across syntax, roles, disposables, typos, and duplicates."""
    if not isinstance(addresses, list):
        raise ValueError("addresses must be a list")
    known = tuple(sorted({d.strip().lower() for d in (known_domains or DEFAULT_KNOWN_DOMAINS) if d.strip()}))
    disposables = {d.strip().lower() for d in (disposable_domains or DEFAULT_DISPOSABLE_DOMAINS) if d.strip()}
    seen_canon: set[str] = set()

    counts = {"clean": 0, "invalid": 0, "duplicate": 0, "role_account": 0, "disposable": 0, "typo_suspected": 0}
    records: list[dict[str, Any]] = []

    for raw in addresses:
        ok, reason, local, dom = _syntax_check(raw)
        if not ok:
            counts["invalid"] += 1
            records.append({"address": str(raw).strip(), "status": "invalid", "flags": [reason]})
            continue
        flags: list[str] = []
        canon = _canonicalize(local, dom, strip_plus_tags, True)
        if canon in seen_canon:
            flags.append("duplicate")
            counts["duplicate"] += 1
        seen_canon.add(canon)
        if dom in disposables:
            flags.append("disposable")
            counts["disposable"] += 1
        if local.lower().split("+", 1)[0] in ROLE_PREFIXES:
            flags.append("role_account")
            counts["role_account"] += 1
        fix, _ = _best_domain_fix(dom, known, 2)
        if fix is not None:
            flags.append(f"typo_suggest:{fix}")
            counts["typo_suspected"] += 1
        status = "clean" if not flags else "flagged"
        if status == "clean":
            counts["clean"] += 1
        records.append({"address": f"{local}@{dom}", "status": status, "flags": flags})

    health_pct = round((counts["clean"] / len(addresses)) * 100.0, 2) if addresses else 0.0
    return {
        "total_count": len(addresses),
        "health_pct": health_pct,
        "counts": counts,
        "records": records,
    }


def render_hygiene_markdown(addresses: list[str], title: str = "Email List Hygiene Report") -> dict[str, Any]:
    """Render a concise Markdown summary of mailing-list hygiene results."""
    rep = audit_email_list(addresses)
    c = rep["counts"]
    lines = [
        f"# {title}",
        "",
        f"- Total: {rep['total_count']} | Clean: {c['clean']} ({rep['health_pct']}%) | Invalid: {c['invalid']} | Duplicates: {c['duplicate']}",
        f"- Role Accounts: {c['role_account']} | Disposable: {c['disposable']} | Typo Suspected: {c['typo_suspected']}",
        "",
        "| Address | Status | Flags |",
        "| --- | --- | --- |",
    ]
    for rec in rep["records"]:
        ftxt = ", ".join(rec["flags"]) or "-"
        lines.append(f"| {rec['address']} | {rec['status']} | {ftxt} |")
    return {"format": "markdown", "content": "\n".join(lines), "total_count": rep["total_count"]}


_HANDLERS = {
    "audit_email_list": audit_email_list,
    "suggest_domain_fixes": suggest_domain_fixes,
    "deduplicate_addresses": deduplicate_addresses,
    "classify_role_and_disposable": classify_role_and_disposable,
    "render_hygiene_markdown": render_hygiene_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Email list hygiene and role-account auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
