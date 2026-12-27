"""Pure-stdlib RFC 5545 .ics compliance validator and line-folding utility."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-calendar-ics-lint"

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")
_VALID_PARTSTATS = frozenset({"NEEDS-ACTION", "ACCEPTED", "DECLINED", "TENTATIVE", "DELEGATED"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_ics_calendar",
        "description": "Validate RFC 5545 VCALENDAR/VEVENT required properties, UIDs, TZIDs, and folding.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
    {
        "name": "check_vtimezone_refs",
        "description": "Verify TZID parameter references against declared VTIMEZONE blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
    {
        "name": "check_line_folding",
        "description": "Identify physical lines exceeding RFC 5545's 75-octet limit.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
    {
        "name": "audit_attendee_hygiene",
        "description": "Audit ORGANIZER and ATTENDEE mailto format, PARTSTAT enums, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
    {
        "name": "fold_ics_content",
        "description": "Fold ICS lines to <= 75 UTF-8 octets using CRLF + single space per RFC 5545.",
        "inputSchema": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    },
]


def _issue(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def _unfold(content: str) -> list[str]:
    norm = content.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for line in norm.split("\n"):
        if line.startswith((" ", "\t")) and out:
            out[-1] += line[1:]
        elif line:
            out.append(line)
    return out


def _split_prop(line: str) -> tuple[str, dict[str, str], str] | None:
    if ":" not in line:
        return None
    left, value = line.split(":", 1)
    segs = left.split(";")
    name = segs[0].strip().upper()
    params: dict[str, str] = {}
    for p in segs[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            params[k.strip().upper()] = v.strip().strip('"')
    return name, params, value.strip()


def check_line_folding(content: str) -> dict[str, Any]:
    """Flag physical lines exceeding the RFC 5545 75-octet line limit."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    has_crlf = "\r\n" in content
    norm = content.replace("\r\n", "\n").replace("\r", "\n")
    over_lines: list[dict[str, Any]] = []
    max_octets = 0
    for idx, line in enumerate(norm.split("\n"), start=1):
        octets = len(line.encode("utf-8"))
        max_octets = max(max_octets, octets)
        if octets > 75:
            over_lines.append({"line": idx, "octets": octets, "preview": line[:40] + "..."})
    return {
        "has_crlf": has_crlf,
        "max_octets": max_octets,
        "over_limit_count": len(over_lines),
        "over_limit_lines": over_lines,
        "compliant": not over_lines,
    }


def _fold_single_line(line: str, max_octets: int = 75) -> list[str]:
    if len(line.encode("utf-8")) <= max_octets:
        return [line]
    chunks: list[str] = []
    cur = ""
    limit = max_octets
    for ch in line:
        cand = cur + ch
        if len(cand.encode("utf-8")) > limit and cur:
            chunks.append(cur)
            cur = " " + ch
            limit = max_octets
        else:
            cur = cand
    if cur:
        chunks.append(cur)
    return chunks


def fold_ics_content(content: str) -> dict[str, Any]:
    """Fold all unfolded lines to <= 75 UTF-8 octets with CRLF line endings."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    unfolded = _unfold(content)
    folded_lines: list[str] = []
    for line in unfolded:
        folded_lines.extend(_fold_single_line(line, 75))
    output = "\r\n".join(folded_lines) + "\r\n"
    return {
        "original_lines": len(unfolded),
        "folded_lines": len(folded_lines),
        "content": output,
    }


def check_vtimezone_refs(content: str) -> dict[str, Any]:
    """Cross-check TZID parameter references against declared VTIMEZONE blocks."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    declared: set[str] = set()
    referenced: set[str] = set()
    in_tz = False
    for line in _unfold(content):
        prop = _split_prop(line)
        if not prop:
            continue
        name, params, val = prop
        if name == "BEGIN" and val.upper() == "VTIMEZONE":
            in_tz = True
        elif name == "END" and val.upper() == "VTIMEZONE":
            in_tz = False
        elif in_tz and name == "TZID" and val:
            declared.add(val)
        elif "TZID" in params and params["TZID"]:
            referenced.add(params["TZID"])

    missing = sorted(referenced - declared)
    unused = sorted(declared - referenced)
    return {
        "declared_timezones": sorted(declared),
        "referenced_timezones": sorted(referenced),
        "missing_vtimezones": missing,
        "unused_vtimezones": unused,
        "valid": not missing,
    }


def audit_attendee_hygiene(content: str) -> dict[str, Any]:
    """Audit ORGANIZER and ATTENDEE mailto format, PARTSTAT values, and duplicates."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    issues: list[dict[str, str]] = []
    event_idx = 0
    in_event = False
    seen_attendees: set[str] = set()
    has_organizer = False
    attendee_count = 0

    for line in _unfold(content):
        prop = _split_prop(line)
        if not prop:
            continue
        name, params, val = prop
        if name == "BEGIN" and val.upper() == "VEVENT":
            in_event = True
            event_idx += 1
            seen_attendees = set()
            has_organizer = False
        elif name == "END" and val.upper() == "VEVENT":
            if seen_attendees and not has_organizer:
                issues.append(_issue("medium", "ATTENDEES_WITHOUT_ORGANIZER", f"VEVENT #{event_idx} has ATTENDEE lines but no ORGANIZER"))
            in_event = False
        elif in_event and name in ("ORGANIZER", "ATTENDEE"):
            if not val.lower().startswith("mailto:"):
                issues.append(_issue("high", "MISSING_MAILTO", f"VEVENT #{event_idx} {name} must start with mailto:"))
                addr = val.lower()
            else:
                addr = val[7:].strip().lower()
            if not _EMAIL_RE.match(addr):
                issues.append(_issue("high", "INVALID_EMAIL", f"VEVENT #{event_idx} {name} has invalid email '{addr}'"))
            if name == "ORGANIZER":
                has_organizer = True
            else:
                attendee_count += 1
                if addr in seen_attendees:
                    issues.append(_issue("medium", "DUPLICATE_ATTENDEE", f"VEVENT #{event_idx} lists duplicate attendee '{addr}'"))
                seen_attendees.add(addr)
                ps = params.get("PARTSTAT", "").upper()
                if ps and ps not in _VALID_PARTSTATS:
                    issues.append(_issue("high", "INVALID_PARTSTAT", f"VEVENT #{event_idx} invalid PARTSTAT '{ps}'"))

    return {"events_checked": event_idx, "attendee_count": attendee_count, "issues": issues}


def lint_ics_calendar(content: str) -> dict[str, Any]:
    """Run full RFC 5545 compliance lint on an .ics payload."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    issues: list[dict[str, str]] = []
    stack: list[str] = []
    cal_props: dict[str, str] = {}
    events: list[dict[str, str]] = []
    cur_ev: dict[str, str] | None = None

    for line in _unfold(content):
        prop = _split_prop(line)
        if not prop:
            issues.append(_issue("high", "MALFORMED_LINE", f"Malformed content line: {line[:50]!r}"))
            continue
        name, _, val = prop
        if name == "BEGIN":
            stack.append(val.upper())
            if val.upper() == "VEVENT":
                cur_ev = {}
        elif name == "END":
            block = val.upper()
            if not stack or stack[-1] != block:
                issues.append(_issue("critical", "UNBALANCED_BLOCK", f"Unexpected END:{block}"))
            else:
                stack.pop()
            if block == "VEVENT" and cur_ev is not None:
                events.append(cur_ev)
                cur_ev = None
        elif cur_ev is not None:
            cur_ev[name] = val
        elif stack and stack[-1] == "VCALENDAR":
            cal_props[name] = val

    if stack:
        issues.append(_issue("critical", "UNCLOSED_BLOCK", f"Unclosed block(s): {', '.join(stack)}"))
    if cal_props.get("VERSION") != "2.0":
        issues.append(_issue("critical", "INVALID_VERSION", f"Expected VERSION:2.0, got {cal_props.get('VERSION')!r}"))
    if not cal_props.get("PRODID"):
        issues.append(_issue("high", "MISSING_PRODID", "VCALENDAR requires PRODID property"))

    seen_uids: set[str] = set()
    for idx, ev in enumerate(events, start=1):
        for req in ("UID", "DTSTAMP", "DTSTART", "SUMMARY"):
            if not ev.get(req):
                sev = "high" if req in ("UID", "DTSTART") else "medium"
                issues.append(_issue(sev, f"MISSING_{req}", f"VEVENT #{idx} is missing {req}"))
        uid = ev.get("UID")
        if uid:
            uid_key = f"{uid}|{ev.get('RECURRENCE-ID', '')}"
            if uid_key in seen_uids:
                issues.append(_issue("high", "DUPLICATE_UID", f"Duplicate UID '{uid}' detected"))
            seen_uids.add(uid_key)

    tz_check = check_vtimezone_refs(content)
    for m_tz in tz_check["missing_vtimezones"]:
        issues.append(_issue("high", "UNDEFINED_TZID", f"TZID '{m_tz}' referenced without VTIMEZONE block"))

    fold = check_line_folding(content)
    if fold["over_limit_count"] > 0:
        issues.append(_issue("low", "LINE_OVER_75_OCTETS", f"{fold['over_limit_count']} physical line(s) exceed 75 UTF-8 octets"))
    if not fold["has_crlf"]:
        issues.append(_issue("low", "NON_CRLF_ENDINGS", "RFC 5545 specifies CRLF line endings"))

    issues.extend(audit_attendee_hygiene(content)["issues"])
    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {
        "valid": verdict != "fail",
        "verdict": verdict,
        "event_count": len(events),
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_ics_calendar":
            res = lint_ics_calendar(args["content"])
        elif tool_name == "check_vtimezone_refs":
            res = check_vtimezone_refs(args["content"])
        elif tool_name == "check_line_folding":
            res = check_line_folding(args["content"])
        elif tool_name == "audit_attendee_hygiene":
            res = audit_attendee_hygiene(args["content"])
        elif tool_name == "fold_ics_content":
            res = fold_ics_content(args["content"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 5545 ICS compliance linter")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
