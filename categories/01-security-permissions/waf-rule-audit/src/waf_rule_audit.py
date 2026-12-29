"""Pure-stdlib offline WAF and rate-limit rule-set static auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-waf-rule-audit"

_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}
_NESTED_QUANT_RE = re.compile(r"\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)\s*[+*{]")
_ALT_OVERLAP_RE = re.compile(r"\(([^()|]+)\|([^()|]+)\)\s*[+*]")
_MULTI_DOTSTAR_RE = re.compile(r"\.\*.*\.\*")
_VALID_ACTIONS = frozenset({"allow", "block", "challenge", "log", "rate_limit"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_waf_rules",
        "description": "Audit a prioritized WAF rule set for bypasses, shadowing, ReDoS, and hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "check_regex_redos",
        "description": "Statically check regex patterns for ReDoS backtracking cues and syntax validity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "patterns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["patterns"],
        },
    },
    {
        "name": "detect_bypass_and_shadows",
        "description": "Find allow-bypass and shadowed rule pairs across ordered WAF rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "simulate_request",
        "description": "Simulate first-match WAF verdict for an HTTP request descriptor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
                "request": {"type": "object"},
                "default_action": {"type": "string", "enum": ["allow", "block"]},
            },
            "required": ["rules", "request"],
        },
    },
    {
        "name": "score_rate_limits",
        "description": "Audit rate-limit policies for window sizing, thresholds, and endpoint coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limits": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["limits"],
        },
    },
]


def _normalize_waf_rule(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Rule at index {idx} must be an object")
    rid = str(raw.get("id", f"waf-{idx + 1}"))
    priority = int(raw.get("priority", (idx + 1) * 100))
    action = str(raw.get("action", "block")).strip().lower()
    if action not in _VALID_ACTIONS:
        raise ValueError(f"Rule '{rid}': unsupported action '{action}'")
    enabled = bool(raw.get("enabled", True))
    path_prefix = str(raw.get("path_prefix", raw.get("path", ""))).strip()
    methods = [str(m).strip().upper() for m in (raw.get("methods") or []) if str(m).strip()]
    match_field = str(raw.get("field", "")).strip().lower()
    pattern = str(raw.get("pattern", "")).strip()
    regex = bool(raw.get("regex", False))
    description = str(raw.get("description", "")).strip()
    return {
        "id": rid,
        "priority": priority,
        "action": action,
        "enabled": enabled,
        "path_prefix": path_prefix,
        "methods": methods,
        "field": match_field,
        "pattern": pattern,
        "regex": regex,
        "description": description,
    }


def check_regex_redos(patterns: list[str]) -> dict[str, Any]:
    """Statically inspect regex strings for ReDoS backtracking cues."""
    if not isinstance(patterns, list):
        raise ValueError("patterns must be a list of strings")
    results: list[dict[str, Any]] = []
    flagged_count = 0
    for pat in patterns:
        text = str(pat)
        cues: list[dict[str, str]] = []
        valid_syntax = True
        try:
            re.compile(text)
        except re.error as exc:
            valid_syntax = False
            cues.append({"cue": "INVALID_REGEX", "severity": "high", "detail": str(exc)})

        if valid_syntax:
            if _NESTED_QUANT_RE.search(text):
                cues.append({"cue": "NESTED_QUANTIFIER", "severity": "critical", "detail": "Quantified group contains an inner unbounded quantifier."})
            alt_m = _ALT_OVERLAP_RE.search(text)
            if alt_m:
                left, right = alt_m.group(1), alt_m.group(2)
                if left == right or left in right or right in left:
                    cues.append({"cue": "OVERLAPPING_ALTERNATION", "severity": "high", "detail": f"Quantified alternation '{left}|{right}' overlaps."})
            if _MULTI_DOTSTAR_RE.search(text):
                cues.append({"cue": "MULTIPLE_DOTSTAR", "severity": "medium", "detail": "Multiple greedy '.*' segments can trigger quadratic backtracking."})
            if len(text) > 256:
                cues.append({"cue": "OVERSIZED_PATTERN", "severity": "low", "detail": f"Pattern length ({len(text)}) exceeds 256 chars."})

        if cues:
            flagged_count += 1
        results.append({
            "pattern": text[:120],
            "valid_syntax": valid_syntax,
            "redos_risk": bool(cues),
            "cues": cues,
        })
    return {"checked": len(patterns), "flagged_count": flagged_count, "results": results}


def _rule_covers_waf(earlier: dict[str, Any], later: dict[str, Any]) -> bool:
    if not earlier["enabled"] or not later["enabled"]:
        return False
    ep = earlier["path_prefix"]
    lp = later["path_prefix"]
    path_ok = (not ep or ep == "/") or (lp.startswith(ep) and bool(lp))
    em = set(earlier["methods"])
    lm = set(later["methods"])
    method_ok = (not em) or (bool(lm) and lm <= em)
    if earlier["pattern"]:
        pat_ok = (earlier["field"] == later["field"]) and (earlier["pattern"] == later["pattern"])
    else:
        pat_ok = True
    return path_ok and method_ok and pat_ok


def detect_bypass_and_shadows(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect allow-bypass and shadowed rule pairs across ordered WAF rules."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    norm = sorted((_normalize_waf_rule(r, i) for i, r in enumerate(rules)), key=lambda x: (x["priority"], x["id"]))
    bypasses: list[dict[str, Any]] = []
    shadows: list[dict[str, Any]] = []

    for i in range(len(norm)):
        e = norm[i]
        for j in range(i + 1, len(norm)):
            l = norm[j]
            if _rule_covers_waf(e, l):
                pair = {
                    "earlier_id": e["id"],
                    "earlier_action": e["action"],
                    "later_id": l["id"],
                    "later_action": l["action"],
                    "path_prefix": l["path_prefix"],
                }
                if e["action"] == "allow" and l["action"] in ("block", "challenge", "rate_limit"):
                    bypasses.append({**pair, "reason": "Earlier allow rule short-circuits later protective rule."})
                else:
                    shadows.append({**pair, "reason": "Earlier rule completely shadows later rule."})

    return {
        "rule_count": len(norm),
        "bypass_count": len(bypasses),
        "shadow_count": len(shadows),
        "bypasses": bypasses,
        "shadows": shadows,
    }


def audit_waf_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Run static security and hygiene audit over a WAF rule list."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    norm = sorted((_normalize_waf_rule(r, i) for i, r in enumerate(rules)), key=lambda x: (x["priority"], x["id"]))
    findings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for r in norm:
        if r["id"] in seen_ids:
            findings.append({"rule_id": "WAF-DUPLICATE-ID", "severity": "medium", "target": r["id"], "message": f"Duplicate rule ID '{r['id']}'."})
        seen_ids.add(r["id"])
        if not r["enabled"]:
            findings.append({"rule_id": "WAF-DISABLED-RULE", "severity": "low", "target": r["id"], "message": f"Rule '{r['id']}' is disabled."})
        if r["action"] == "allow" and (not r["path_prefix"] or r["path_prefix"] == "/") and not r["methods"] and not r["pattern"]:
            findings.append({"rule_id": "WAF-BROAD-ALLOW", "severity": "critical", "target": r["id"], "message": f"Rule '{r['id']}' unconditionally allows all requests."})
        if r["action"] == "log" and r["pattern"]:
            findings.append({"rule_id": "WAF-LOG-ONLY", "severity": "low", "target": r["id"], "message": f"Rule '{r['id']}' is in log-only mode."})
        if not r["description"]:
            findings.append({"rule_id": "WAF-NO-DESCRIPTION", "severity": "low", "target": r["id"], "message": f"Rule '{r['id']}' lacks a description."})
        if r["regex"] and r["pattern"]:
            redos = check_regex_redos([r["pattern"]])
            for cue in redos["results"][0]["cues"]:
                findings.append({"rule_id": f"WAF-REGEX-{cue['cue']}", "severity": cue["severity"], "target": r["id"], "message": cue["detail"]})

    bs = detect_bypass_and_shadows(rules)
    for b in bs["bypasses"]:
        findings.append({"rule_id": "WAF-ALLOW-BYPASS", "severity": "critical", "target": b["later_id"], "message": f"Rule '{b['later_id']}' bypassed by earlier allow rule '{b['earlier_id']}'."})
    for s in bs["shadows"]:
        findings.append({"rule_id": "WAF-SHADOWED-RULE", "severity": "medium", "target": s["later_id"], "message": f"Rule '{s['later_id']}' shadowed by '{s['earlier_id']}'."})

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or penalty >= 45 else (
        "warn" if findings else "pass"
    )
    return {
        "rule_count": len(norm),
        "risk_score": penalty,
        "security_score": max(0, 100 - penalty),
        "verdict": verdict,
        "bypass_count": bs["bypass_count"],
        "shadow_count": bs["shadow_count"],
        "findings": findings,
    }


def _extract_req_field(req: dict[str, Any], field_name: str) -> str:
    if not field_name:
        return ""
    if field_name == "path":
        return str(req.get("path", ""))
    if field_name == "query":
        return str(req.get("query", ""))
    if field_name == "body":
        return str(req.get("body", ""))
    if field_name.startswith("header:"):
        hkey = field_name.split(":", 1)[1].lower()
        headers = {str(k).lower(): str(v) for k, v in (req.get("headers") or {}).items()}
        return headers.get(hkey, "")
    return str(req.get(field_name, ""))


def simulate_request(
    rules: list[dict[str, Any]],
    request: dict[str, Any],
    default_action: str = "allow",
) -> dict[str, Any]:
    """Simulate first-match WAF verdict for a sample HTTP request."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    if default_action not in ("allow", "block"):
        raise ValueError("default_action must be 'allow' or 'block'")
    path = str(request.get("path", "/"))
    method = str(request.get("method", "GET")).upper()
    norm = sorted((_normalize_waf_rule(r, i) for i, r in enumerate(rules)), key=lambda x: (x["priority"], x["id"]))
    trace: list[dict[str, Any]] = []

    for r in norm:
        if not r["enabled"]:
            continue
        path_match = not r["path_prefix"] or path.startswith(r["path_prefix"])
        method_match = not r["methods"] or method in r["methods"]
        pat_match = True
        if r["pattern"]:
            target = _extract_req_field(request, r["field"] or "path")
            if r["regex"]:
                try:
                    pat_match = bool(re.search(r["pattern"], target, re.IGNORECASE))
                except re.error:
                    pat_match = False
            else:
                pat_match = r["pattern"].lower() in target.lower()
        matched = path_match and method_match and pat_match
        trace.append({"rule_id": r["id"], "priority": r["priority"], "matched": matched})
        if matched and r["action"] != "log":
            return {
                "verdict": r["action"],
                "matched_rule_id": r["id"],
                "default_applied": False,
                "trace": trace,
            }
    return {
        "verdict": default_action,
        "matched_rule_id": None,
        "default_applied": True,
        "trace": trace,
    }


def score_rate_limits(limits: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate rate-limit configurations for thresholds, windows, and endpoint coverage."""
    if not isinstance(limits, list) or not limits:
        raise ValueError("limits must be a non-empty list")
    findings: list[dict[str, str]] = []
    has_auth_limit = False
    for idx, lim in enumerate(limits):
        if not isinstance(lim, dict):
            continue
        lid = str(lim.get("id", f"rl-{idx + 1}"))
        scope = str(lim.get("path_prefix", lim.get("scope", "/"))).lower()
        max_req = int(lim.get("max_requests", 0))
        window_s = int(lim.get("window_seconds", 0))
        key_by = str(lim.get("key_by", "ip")).lower()
        if any(tok in scope for tok in ("login", "auth", "token", "otp")):
            has_auth_limit = True
            if window_s > 0 and (max_req / window_s) > 1.0:
                findings.append({"rule_id": "RL-AUTH-TOO-HIGH", "severity": "high", "target": lid, "message": f"Auth endpoint limit ({max_req}/{window_s}s) exceeds 1 req/s."})
        if max_req <= 0 or window_s <= 0:
            findings.append({"rule_id": "RL-INVALID-BOUNDS", "severity": "high", "target": lid, "message": f"Rate limit '{lid}' requires positive max_requests and window_seconds."})
        elif max_req / window_s > 500:
            findings.append({"rule_id": "RL-VERY-HIGH-CEILING", "severity": "medium", "target": lid, "message": f"Rate limit '{lid}' allows > 500 req/s ({round(max_req / window_s, 1)} req/s)."})
        if window_s > 3600:
            findings.append({"rule_id": "RL-LONG-WINDOW", "severity": "low", "target": lid, "message": f"Rate limit '{lid}' window ({window_s}s) is wide; add a short burst cap."})
        if key_by == "global":
            findings.append({"rule_id": "RL-GLOBAL-KEY", "severity": "medium", "target": lid, "message": f"Global-only rate limit '{lid}' risks noisy-neighbor denial of service."})
    if not has_auth_limit:
        findings.append({"rule_id": "RL-MISSING-AUTH-CAP", "severity": "medium", "target": "auth", "message": "No dedicated strict rate limit covers login/auth/token endpoints."})

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or penalty >= 45 else ("warn" if findings else "pass")
    return {"limit_count": len(limits), "score": max(0, 100 - penalty), "verdict": verdict, "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_waf_rules":
            result = audit_waf_rules(args["rules"])
        elif tool_name == "check_regex_redos":
            result = check_regex_redos(args["patterns"])
        elif tool_name == "detect_bypass_and_shadows":
            result = detect_bypass_and_shadows(args["rules"])
        elif tool_name == "simulate_request":
            result = simulate_request(args["rules"], args["request"], default_action=str(args.get("default_action", "allow")))
        elif tool_name == "score_rate_limits":
            result = score_rate_limits(args["limits"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline WAF & rate-limit rule auditor")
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
