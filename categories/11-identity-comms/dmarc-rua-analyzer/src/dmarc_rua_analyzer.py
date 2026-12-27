"""Pure-stdlib offline DMARC aggregate (RUA) XML report parser and auditor."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-dmarc-rua-analyzer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_rua_xml",
        "description": "Safely parse a DMARC aggregate (RUA) XML feedback report into structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "summarize_alignment",
        "description": "Compute SPF/DKIM alignment pass rates and disposition totals for a RUA report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "rank_sending_sources",
        "description": "Rank sending sources by volume with alignment pass rates and classification labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "top_n": {"type": "integer"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "detect_spoofing_anomalies",
        "description": "Detect suspicious failing sources, disposition bursts, and header-from mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "fail_rate_threshold": {"type": "number"},
                "min_volume": {"type": "integer"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "assess_reject_readiness",
        "description": "Assess whether a domain is ready to enforce DMARC p=quarantine or p=reject.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "min_pass_rate": {"type": "number"},
                "min_messages": {"type": "integer"},
            },
            "required": ["xml_content"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _find_child(elem: ET.Element | None, name: str) -> ET.Element | None:
    if elem is None:
        return None
    for child in elem:
        if _local_tag(child.tag) == name:
            return child
    return None


def _child_text(elem: ET.Element | None, name: str, default: str = "") -> str:
    node = _find_child(elem, name)
    if node is None or node.text is None:
        return default
    return node.text.strip()


def _parse_safe_xml(xml_content: str) -> ET.Element:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty XML string")
    upper = xml_content.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("XML DTD and entity declarations are not permitted")
    try:
        root = ET.fromstring(xml_content.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML payload: {exc}") from exc
    if _local_tag(root.tag) != "feedback":
        raise ValueError(f"Expected root tag <feedback>, got <{_local_tag(root.tag)}>")
    return root


def parse_rua_xml(xml_content: str) -> dict[str, Any]:
    """Safely parse a DMARC RUA XML report into structured metadata and records."""
    root = _parse_safe_xml(xml_content)

    meta_el = _find_child(root, "report_metadata")
    date_el = _find_child(meta_el, "date_range")
    metadata = {
        "org_name": _child_text(meta_el, "org_name"),
        "email": _child_text(meta_el, "email"),
        "report_id": _child_text(meta_el, "report_id"),
        "date_begin": _child_text(date_el, "begin"),
        "date_end": _child_text(date_el, "end"),
    }

    pol_el = _find_child(root, "policy_published")
    pct_raw = _child_text(pol_el, "pct", "100")
    policy = {
        "domain": _child_text(pol_el, "domain").lower(),
        "adkim": _child_text(pol_el, "adkim", "r").lower(),
        "aspf": _child_text(pol_el, "aspf", "r").lower(),
        "p": _child_text(pol_el, "p", "none").lower(),
        "sp": _child_text(pol_el, "sp", _child_text(pol_el, "p", "none")).lower(),
        "pct": int(pct_raw) if pct_raw.isdigit() else 100,
    }

    records: list[dict[str, Any]] = []
    for child in root:
        if _local_tag(child.tag) != "record":
            continue
        row_el = _find_child(child, "row")
        eval_el = _find_child(row_el, "policy_evaluated")
        ident_el = _find_child(child, "identifiers")
        auth_el = _find_child(child, "auth_results")

        count_raw = _child_text(row_el, "count", "0")
        try:
            count = max(0, int(count_raw))
        except ValueError as exc:
            raise ValueError(f"Invalid record count: {count_raw!r}") from exc

        dkim_eval = _child_text(eval_el, "dkim", "fail").lower()
        spf_eval = _child_text(eval_el, "spf", "fail").lower()
        dmarc_pass = (dkim_eval == "pass") or (spf_eval == "pass")

        dkim_results: list[dict[str, str]] = []
        spf_results: list[dict[str, str]] = []
        if auth_el is not None:
            for a_child in auth_el:
                atag = _local_tag(a_child.tag)
                if atag == "dkim":
                    dkim_results.append({
                        "domain": _child_text(a_child, "domain").lower(),
                        "selector": _child_text(a_child, "selector"),
                        "result": _child_text(a_child, "result").lower(),
                    })
                elif atag == "spf":
                    spf_results.append({
                        "domain": _child_text(a_child, "domain").lower(),
                        "scope": _child_text(a_child, "scope", "mfrom").lower(),
                        "result": _child_text(a_child, "result").lower(),
                    })

        records.append({
            "source_ip": _child_text(row_el, "source_ip"),
            "count": count,
            "disposition": _child_text(eval_el, "disposition", "none").lower(),
            "dkim_aligned": dkim_eval,
            "spf_aligned": spf_eval,
            "dmarc_pass": dmarc_pass,
            "header_from": _child_text(ident_el, "header_from").lower(),
            "envelope_from": _child_text(ident_el, "envelope_from").lower(),
            "dkim_auth": dkim_results,
            "spf_auth": spf_results,
        })

    return {
        "report_metadata": metadata,
        "policy_published": policy,
        "record_count": len(records),
        "total_messages": sum(r["count"] for r in records),
        "records": records,
    }


def summarize_alignment(xml_content: str) -> dict[str, Any]:
    """Compute SPF/DKIM alignment pass rates and disposition breakdown."""
    parsed = parse_rua_xml(xml_content)
    total = parsed["total_messages"]
    passed = both_pass = spf_only = dkim_only = failed = 0
    dispositions: dict[str, int] = {"none": 0, "quarantine": 0, "reject": 0}

    for rec in parsed["records"]:
        cnt = rec["count"]
        d_ok = rec["dkim_aligned"] == "pass"
        s_ok = rec["spf_aligned"] == "pass"
        if d_ok or s_ok:
            passed += cnt
        if d_ok and s_ok:
            both_pass += cnt
        elif s_ok:
            spf_only += cnt
        elif d_ok:
            dkim_only += cnt
        else:
            failed += cnt
        disp = rec["disposition"]
        dispositions[disp] = dispositions.get(disp, 0) + cnt

    pass_rate = round((passed / total) * 100.0, 2) if total > 0 else 0.0
    fail_rate = round((failed / total) * 100.0, 2) if total > 0 else 0.0

    return {
        "domain": parsed["policy_published"]["domain"],
        "policy": parsed["policy_published"]["p"],
        "total_messages": total,
        "dmarc_passed": passed,
        "dmarc_failed": failed,
        "pass_rate_pct": pass_rate,
        "fail_rate_pct": fail_rate,
        "alignment_breakdown": {
            "both_pass": both_pass,
            "spf_only_pass": spf_only,
            "dkim_only_pass": dkim_only,
            "both_fail": failed,
        },
        "dispositions": dispositions,
    }


def rank_sending_sources(xml_content: str, top_n: int = 10) -> dict[str, Any]:
    """Aggregate and classify sending sources ordered by message volume."""
    if top_n < 1:
        raise ValueError("top_n must be >= 1")
    parsed = parse_rua_xml(xml_content)
    by_src: dict[str, dict[str, Any]] = {}

    for rec in parsed["records"]:
        src = rec["source_ip"] or "unknown"
        entry = by_src.setdefault(src, {
            "source_ip": src,
            "total": 0,
            "passed": 0,
            "failed": 0,
            "dkim_pass": 0,
            "spf_pass": 0,
            "quarantined_or_rejected": 0,
        })
        cnt = rec["count"]
        entry["total"] += cnt
        if rec["dmarc_pass"]:
            entry["passed"] += cnt
        else:
            entry["failed"] += cnt
        if rec["dkim_aligned"] == "pass":
            entry["dkim_pass"] += cnt
        if rec["spf_aligned"] == "pass":
            entry["spf_pass"] += cnt
        if rec["disposition"] in ("quarantine", "reject"):
            entry["quarantined_or_rejected"] += cnt

    ranked: list[dict[str, Any]] = []
    for entry in by_src.values():
        total = entry["total"]
        rate = round((entry["passed"] / total) * 100.0, 2) if total > 0 else 0.0
        if rate >= 95.0:
            label = "legitimate"
        elif rate >= 50.0:
            label = "partial_alignment"
        else:
            label = "suspicious_spoof"
        ranked.append({**entry, "pass_rate_pct": rate, "classification": label})

    ranked.sort(key=lambda x: (-x["total"], x["source_ip"]))
    return {
        "unique_sources": len(ranked),
        "top_sources": ranked[:top_n],
    }


def detect_spoofing_anomalies(
    xml_content: str,
    fail_rate_threshold: float = 0.5,
    min_volume: int = 5,
) -> dict[str, Any]:
    """Flag suspicious failing senders, disposition spikes, and domain mismatches."""
    if not (0.0 <= fail_rate_threshold <= 1.0):
        raise ValueError("fail_rate_threshold must be between 0.0 and 1.0")
    if min_volume < 1:
        raise ValueError("min_volume must be >= 1")

    parsed = parse_rua_xml(xml_content)
    domain = parsed["policy_published"]["domain"]
    sources = rank_sending_sources(xml_content, top_n=1000)["top_sources"]
    anomalies: list[dict[str, Any]] = []

    for src in sources:
        fail_frac = (src["failed"] / src["total"]) if src["total"] > 0 else 0.0
        if src["total"] >= min_volume and fail_frac >= fail_rate_threshold:
            anomalies.append({
                "severity": "high" if fail_frac >= 0.8 else "medium",
                "code": "HIGH_FAILURE_SOURCE",
                "source_ip": src["source_ip"],
                "total": src["total"],
                "failed": src["failed"],
                "fail_rate_pct": round(fail_frac * 100.0, 1),
                "message": f"Source {src['source_ip']} failed DMARC on {src['failed']}/{src['total']} messages",
            })

    for rec in parsed["records"]:
        if rec["header_from"] and domain and rec["header_from"] != domain and not rec["header_from"].endswith("." + domain):
            anomalies.append({
                "severity": "medium",
                "code": "HEADER_FROM_MISMATCH",
                "source_ip": rec["source_ip"],
                "header_from": rec["header_from"],
                "expected_domain": domain,
                "message": f"Record header_from '{rec['header_from']}' differs from published domain '{domain}'",
            })
        if rec["disposition"] in ("quarantine", "reject") and rec["count"] >= min_volume:
            anomalies.append({
                "severity": "info",
                "code": "ENFORCED_DISPOSITION",
                "source_ip": rec["source_ip"],
                "disposition": rec["disposition"],
                "count": rec["count"],
                "message": f"{rec['count']} messages from {rec['source_ip']} received disposition={rec['disposition']}",
            })

    return {
        "domain": domain,
        "anomaly_count": len(anomalies),
        "has_high_risk": any(a["severity"] == "high" for a in anomalies),
        "anomalies": anomalies,
    }


def assess_reject_readiness(
    xml_content: str,
    min_pass_rate: float = 98.0,
    min_messages: int = 100,
) -> dict[str, Any]:
    """Evaluate readiness to progress from p=none to p=quarantine or p=reject."""
    if not (0.0 < min_pass_rate <= 100.0):
        raise ValueError("min_pass_rate must be in (0, 100]")
    if min_messages < 1:
        raise ValueError("min_messages must be >= 1")

    summary = summarize_alignment(xml_content)
    sources = rank_sending_sources(xml_content, top_n=50)["top_sources"]
    partial = [s for s in sources if s["classification"] == "partial_alignment"]
    blockers: list[str] = []

    if summary["total_messages"] < min_messages:
        blockers.append(f"Insufficient sample size: {summary['total_messages']} < {min_messages} messages")
    if summary["pass_rate_pct"] < min_pass_rate:
        blockers.append(f"Alignment pass rate {summary['pass_rate_pct']}% is below target {min_pass_rate}%")
    if partial:
        blockers.append(f"{len(partial)} partially aligned source(s) may experience false rejections")

    if not blockers:
        recommended = "reject"
        verdict = "ready_for_reject"
    elif summary["pass_rate_pct"] >= 90.0:
        recommended = "quarantine"
        verdict = "ready_for_quarantine"
    else:
        recommended = "none"
        verdict = "remain_monitoring"

    return {
        "domain": summary["domain"],
        "current_policy": summary["policy"],
        "recommended_policy": recommended,
        "verdict": verdict,
        "pass_rate_pct": summary["pass_rate_pct"],
        "total_messages": summary["total_messages"],
        "blockers": blockers,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_rua_xml":
            res = parse_rua_xml(args["xml_content"])
        elif tool_name == "summarize_alignment":
            res = summarize_alignment(args["xml_content"])
        elif tool_name == "rank_sending_sources":
            res = rank_sending_sources(args["xml_content"], int(args.get("top_n", 10)))
        elif tool_name == "detect_spoofing_anomalies":
            res = detect_spoofing_anomalies(
                args["xml_content"],
                float(args.get("fail_rate_threshold", 0.5)),
                int(args.get("min_volume", 5)),
            )
        elif tool_name == "assess_reject_readiness":
            res = assess_reject_readiness(
                args["xml_content"],
                float(args.get("min_pass_rate", 98.0)),
                int(args.get("min_messages", 100)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline DMARC RUA XML report analyzer")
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
