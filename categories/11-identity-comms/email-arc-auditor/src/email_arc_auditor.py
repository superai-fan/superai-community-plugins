"""Pure-stdlib RFC 8617 email Authenticated Received Chain (ARC) header parser and auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-email-arc-auditor"

ARC_HEADERS = {
    "arc-seal": "seal",
    "arc-message-signature": "message_signature",
    "arc-authentication-results": "authentication_results",
}

REQUIRED_SEAL_TAGS = {"i", "a", "cv", "d", "s", "b"}
REQUIRED_AMS_TAGS = {"i", "a", "d", "s", "h", "bh", "b"}
VALID_CV = {"none", "pass", "fail"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_arc_chain",
        "description": "Parse raw RFC 8617 ARC headers into instance-ordered hop sets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "validate_arc_chain",
        "description": "Validate instance sequencing, required tags, and cv= state transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "diagnose_forwarding_break",
        "description": "Identify the exact forwarding hop where cv=fail or auth failure occurred.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "score_arc_trust",
        "description": "Compute an overall ARC trust score based on continuity and earliest hop verdicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
    {
        "name": "render_arc_markdown",
        "description": "Export a Markdown hop-by-hop ARC inspection table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_headers": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["raw_headers"],
        },
    },
]


def _unfold_headers(raw_headers: str) -> list[tuple[str, str]]:
    if not isinstance(raw_headers, str) or not raw_headers.strip():
        raise ValueError("raw_headers must be a non-empty string")
    unfolded: list[str] = []
    for line in raw_headers.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            continue
        if line[0] in (" ", "\t") and unfolded:
            unfolded[-1] += " " + line.strip()
        else:
            unfolded.append(line.strip())
    pairs: list[tuple[str, str]] = []
    for item in unfolded:
        if ":" in item:
            name, val = item.split(":", 1)
            pairs.append((name.strip().lower(), val.strip()))
    return pairs


def _parse_tags(value: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for part in value.split(";"):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        k, v = piece.split("=", 1)
        tags[k.strip().lower()] = re.sub(r"\s+", "", v.strip()) if k.strip().lower() in {"b", "bh"} else v.strip()
    return tags


def _parse_aar(value: str) -> dict[str, Any]:
    instance: int | None = None
    body = value
    m = re.match(r"^\s*i\s*=\s*(\d+)\s*;\s*(.*)$", value, re.IGNORECASE)
    if m:
        instance = int(m.group(1))
        body = m.group(2)
    parts = [p.strip() for p in body.split(";") if p.strip()]
    authserv_id = parts[0] if parts else ""
    results: dict[str, str] = {}
    for seg in parts[1:]:
        rm = re.match(r"^([a-z0-9_-]+)\s*=\s*([a-z0-9_-]+)", seg.lower())
        if rm:
            results[rm.group(1)] = rm.group(2)
    return {"instance": instance, "authserv_id": authserv_id, "results": results}


def parse_arc_chain(raw_headers: str) -> dict[str, Any]:
    """Parse ARC-Seal, ARC-Message-Signature, and ARC-Authentication-Results by instance."""
    headers = _unfold_headers(raw_headers)
    instances: dict[int, dict[str, Any]] = {}
    unassigned = 0

    for name, val in headers:
        if name not in ARC_HEADERS:
            continue
        kind = ARC_HEADERS[name]
        if kind in {"seal", "message_signature"}:
            tags = _parse_tags(val)
            raw_i = tags.get("i", "")
            if not raw_i.isdigit():
                unassigned += 1
                continue
            inst = int(raw_i)
            entry = instances.setdefault(inst, {"instance": inst, "seal": None, "message_signature": None, "authentication_results": None})
            entry[kind] = tags
        else:
            aar = _parse_aar(val)
            if aar["instance"] is None:
                unassigned += 1
                continue
            inst = int(aar["instance"])
            entry = instances.setdefault(inst, {"instance": inst, "seal": None, "message_signature": None, "authentication_results": None})
            entry[kind] = aar

    ordered = [instances[k] for k in sorted(instances)]
    return {
        "instance_count": len(ordered),
        "unassigned_headers": unassigned,
        "chain": ordered,
    }


def validate_arc_chain(raw_headers: str) -> dict[str, Any]:
    """Validate RFC 8617 structural rules across parsed ARC instances."""
    parsed = parse_arc_chain(raw_headers)
    chain = parsed["chain"]
    issues: list[dict[str, Any]] = []

    if not chain:
        return {
            "valid": False,
            "instance_count": 0,
            "chain_status": "none",
            "issue_count": 1,
            "issues": [{"severity": "warning", "instance": 0, "code": "no_arc_headers", "detail": "No ARC headers found"}],
        }

    if parsed["unassigned_headers"] > 0:
        issues.append({
            "severity": "error",
            "instance": 0,
            "code": "missing_instance_tag",
            "detail": f"{parsed['unassigned_headers']} ARC header(s) lack a valid integer i= tag",
        })

    expected_seq = list(range(1, len(chain) + 1))
    actual_seq = [h["instance"] for h in chain]
    if actual_seq != expected_seq:
        issues.append({
            "severity": "error",
            "instance": 0,
            "code": "non_contiguous_instances",
            "detail": f"Expected i={expected_seq}, got i={actual_seq}",
        })

    chain_status = "pass"
    seen_fail = False
    for hop in chain:
        inst = hop["instance"]
        for key in ("seal", "message_signature", "authentication_results"):
            if hop[key] is None:
                issues.append({
                    "severity": "error",
                    "instance": inst,
                    "code": f"missing_{key}",
                    "detail": f"Instance i={inst} is missing {key}",
                })
                chain_status = "fail"
        seal = hop["seal"]
        if seal:
            miss = sorted(REQUIRED_SEAL_TAGS - set(seal))
            if miss:
                issues.append({"severity": "error", "instance": inst, "code": "seal_missing_tags", "detail": f"i={inst} missing {miss}"})
            cv = str(seal.get("cv", "")).lower()
            if cv not in VALID_CV:
                issues.append({"severity": "error", "instance": inst, "code": "invalid_cv", "detail": f"i={inst} invalid cv='{cv}'"})
                chain_status = "fail"
            elif inst == 1 and cv != "none":
                issues.append({"severity": "error", "instance": inst, "code": "invalid_initial_cv", "detail": "i=1 must declare cv=none"})
                chain_status = "fail"
            elif inst > 1 and cv == "none":
                issues.append({"severity": "error", "instance": inst, "code": "unexpected_cv_none", "detail": f"i={inst} cannot declare cv=none"})
                chain_status = "fail"
            elif cv == "fail":
                seen_fail = True
                chain_status = "fail"
            elif seen_fail and cv == "pass":
                issues.append({"severity": "error", "instance": inst, "code": "cv_recovered_after_fail", "detail": f"i={inst} reports cv=pass after earlier cv=fail"})
                chain_status = "fail"
        ams = hop["message_signature"]
        if ams:
            miss = sorted(REQUIRED_AMS_TAGS - set(ams))
            if miss:
                issues.append({"severity": "error", "instance": inst, "code": "ams_missing_tags", "detail": f"i={inst} missing {miss}"})

    err_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": err_count == 0,
        "instance_count": len(chain),
        "chain_status": chain_status if err_count == 0 else "fail",
        "issue_count": len(issues),
        "issues": issues,
    }


def diagnose_forwarding_break(raw_headers: str) -> dict[str, Any]:
    """Identify the first hop reporting cv=fail or broken SPF/DKIM/DMARC verdicts."""
    parsed = parse_arc_chain(raw_headers)
    chain = parsed["chain"]
    first_break_hop: int | None = None
    hop_notes: list[dict[str, Any]] = []

    for hop in chain:
        inst = hop["instance"]
        seal_cv = (hop["seal"] or {}).get("cv", "missing").lower()
        seal_dom = (hop["seal"] or {}).get("d", "unknown")
        aar_res = (hop["authentication_results"] or {}).get("results", {})
        failed_checks = sorted(k for k, v in aar_res.items() if v in {"fail", "permerror", "temperror", "softfail"})
        note = {
            "instance": inst,
            "domain": seal_dom,
            "cv": seal_cv,
            "auth_results": aar_res,
            "failed_checks": failed_checks,
        }
        hop_notes.append(note)
        if first_break_hop is None and (seal_cv == "fail" or failed_checks):
            first_break_hop = inst

    salvageable = bool(chain) and (chain[0]["authentication_results"] or {}).get("results", {}).get("dmarc") == "pass"
    return {
        "instance_count": len(chain),
        "break_detected": first_break_hop is not None,
        "first_break_hop": first_break_hop,
        "earliest_dmarc_pass_salvageable": salvageable,
        "hops": hop_notes,
    }


def score_arc_trust(raw_headers: str) -> dict[str, Any]:
    """Compute a 0-100 trust score reflecting ARC chain validity and initial auth results."""
    val = validate_arc_chain(raw_headers)
    parsed = parse_arc_chain(raw_headers)
    chain = parsed["chain"]
    if not chain:
        return {"score": 0, "band": "none", "valid": False, "earliest_auth": {}}

    score = 50 if val["valid"] else 15
    earliest = (chain[0]["authentication_results"] or {}).get("results", {})
    if earliest.get("spf") == "pass":
        score += 15
    if earliest.get("dkim") == "pass":
        score += 20
    if earliest.get("dmarc") == "pass":
        score += 15
    score = min(100, score - max(0, len(chain) - 5) * 5)
    band = "high" if score >= 85 else ("medium" if score >= 55 else "low")
    return {
        "score": max(0, score),
        "band": band,
        "valid": val["valid"],
        "chain_status": val["chain_status"],
        "earliest_auth": earliest,
    }


def render_arc_markdown(raw_headers: str, title: str = "ARC Chain Audit") -> dict[str, Any]:
    """Export a concise Markdown hop-by-hop ARC inspection report."""
    val = validate_arc_chain(raw_headers)
    diag = diagnose_forwarding_break(raw_headers)
    trust = score_arc_trust(raw_headers)
    lines = [
        f"# {title}",
        "",
        f"- Instances: {val['instance_count']} | Valid: {val['valid']} | Status: `{val['chain_status']}` | Trust Score: {trust['score']} ({trust['band']})",
        "",
        "| Hop (i) | Domain | cv | Auth Results | Failed Checks |",
        "| ---: | --- | --- | --- | --- |",
    ]
    for hop in diag["hops"]:
        auth_txt = ", ".join(f"{k}={v}" for k, v in sorted(hop["auth_results"].items())) or "-"
        fail_txt = ", ".join(hop["failed_checks"]) or "-"
        lines.append(f"| {hop['instance']} | {hop['domain']} | `{hop['cv']}` | {auth_txt} | {fail_txt} |")
    return {"format": "markdown", "content": "\n".join(lines), "instance_count": val["instance_count"]}


_HANDLERS = {
    "parse_arc_chain": parse_arc_chain,
    "validate_arc_chain": validate_arc_chain,
    "diagnose_forwarding_break": diagnose_forwarding_break,
    "score_arc_trust": score_arc_trust,
    "render_arc_markdown": render_arc_markdown,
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
    parser = argparse.ArgumentParser(description="RFC 8617 email ARC header parser and validator")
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
