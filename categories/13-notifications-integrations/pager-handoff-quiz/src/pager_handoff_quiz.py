"""On-Call Readiness & Incident Drill Scorer (superai-pager-handoff-quiz).

Pure Python 3.12 standard-library module providing scenario-based on-call
readiness drills, multi-dimension grading (severity triage, escalation recall,
runbook lookup, mitigation judgment), contact recall checks, and team scorecards.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pager-handoff-quiz"

SCENARIO_BANK: dict[str, dict[str, Any]] = {
    "db_pool_exhaustion": {
        "scenario_id": "db_pool_exhaustion",
        "title": "Primary Database Connection Pool Exhausted",
        "symptoms": ["checkout 503 errors spike to 45%", "active DB connections pinned at 100%", "no workaround"],
        "expected_severity": "SEV1",
        "expected_escalation": "dba-oncall",
        "expected_runbook_url": "https://docs.example.com/runbooks/db-pool",
        "expected_ack_sla_minutes": 5,
        "accepted_actions": ["shed load", "terminate idle connections", "failover", "rollback"],
    },
    "cache_stampede": {
        "scenario_id": "cache_stampede",
        "title": "Regional Cache Miss Storm After Release",
        "symptoms": ["p95 latency up 4x in single region", "CPU rising on origin API", "stale-while-revalidate available"],
        "expected_severity": "SEV2",
        "expected_escalation": "platform-ic",
        "expected_runbook_url": "https://docs.example.com/runbooks/cache-stampede",
        "expected_ack_sla_minutes": 15,
        "accepted_actions": ["rollback", "warm cache", "enable request coalescing", "rate limit"],
    },
    "webhook_backlog": {
        "scenario_id": "webhook_backlog",
        "title": "Partner Webhook Delivery Queue Delayed",
        "symptoms": ["single tenant queue lag 25 minutes", "core API healthy", "retries active"],
        "expected_severity": "SEV3",
        "expected_escalation": "integrations-lead",
        "expected_runbook_url": "https://docs.example.com/runbooks/webhook-lag",
        "expected_ack_sla_minutes": 60,
        "accepted_actions": ["isolate tenant lane", "inspect endpoint errors", "pause retries"],
    },
    "region_outage": {
        "scenario_id": "region_outage",
        "title": "Full Cloud Region Ingress Unavailable",
        "symptoms": ["100% traffic failing in region A", "multi-region failover ready", "revenue impacting"],
        "expected_severity": "SEV1",
        "expected_escalation": "incident-commander",
        "expected_runbook_url": "https://docs.example.com/runbooks/region-failover",
        "expected_ack_sla_minutes": 5,
        "accepted_actions": ["dns failover", "drain region", "update status page", "page ic"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_drill_scenario",
        "description": "Retrieve a structured on-call incident drill prompt without exposing rubric answers (unless requested).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string", "enum": list(SCENARIO_BANK.keys())},
                "include_rubric": {"type": "boolean", "default": False},
            },
            "required": ["scenario_id"],
        },
    },
    {
        "name": "score_drill_submission",
        "description": "Grade a responder's drill answers across severity triage, escalation recall, runbook lookup, ACK SLA, and mitigation action.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario_id": {"type": "string"},
                "responder": {"type": "string"},
                "severity": {"type": "string"},
                "escalation": {"type": "string"},
                "runbook_url": {"type": "string"},
                "ack_sla_minutes": {"type": "number"},
                "first_action": {"type": "string"},
                "custom_scenario": {"type": "object"},
            },
            "required": ["scenario_id", "responder"],
        },
    },
    {
        "name": "verify_contact_recall",
        "description": "Check a responder's recalled escalation contacts and runbooks against the authoritative team directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recalled": {"type": "object"},
                "directory": {"type": "object"},
            },
            "required": ["recalled", "directory"],
        },
    },
    {
        "name": "build_readiness_scorecard",
        "description": "Aggregate multiple drill submissions into a team readiness scorecard with weakest-domain training priorities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "submissions": {"type": "array", "items": {"type": "object"}},
                "pass_threshold": {"type": "number", "minimum": 0, "maximum": 100, "default": 75.0},
            },
            "required": ["submissions"],
        },
    },
]


def generate_drill_scenario(
    scenario_id: str,
    include_rubric: bool = False,
) -> dict[str, Any]:
    """Return an on-call readiness drill scenario prompt."""
    key = str(scenario_id or "").strip().lower()
    if key not in SCENARIO_BANK:
        raise ValueError(f"Unknown scenario_id: {scenario_id!r}. Available: {sorted(SCENARIO_BANK)}")
    data = SCENARIO_BANK[key]
    prompt = {
        "scenario_id": data["scenario_id"],
        "title": data["title"],
        "symptoms": list(data["symptoms"]),
        "questions": [
            "Assign severity (SEV1-SEV4).",
            "Identify the primary escalation contact/role.",
            "Provide the canonical runbook URL.",
            "State the acknowledgement SLA target in minutes.",
            "Describe the immediate safe mitigation action.",
        ],
    }
    if include_rubric:
        prompt["rubric"] = {
            "expected_severity": data["expected_severity"],
            "expected_escalation": data["expected_escalation"],
            "expected_runbook_url": data["expected_runbook_url"],
            "expected_ack_sla_minutes": data["expected_ack_sla_minutes"],
            "accepted_actions": list(data["accepted_actions"]),
        }
    return prompt


def score_drill_submission(
    scenario_id: str,
    responder: str,
    severity: str = "",
    escalation: str = "",
    runbook_url: str = "",
    ack_sla_minutes: float | None = None,
    first_action: str = "",
    custom_scenario: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grade an incident drill submission across five readiness dimensions."""
    user = str(responder or "").strip()
    if not user:
        raise ValueError("responder must be non-empty")

    if custom_scenario:
        rubric = custom_scenario
    else:
        key = str(scenario_id or "").strip().lower()
        if key not in SCENARIO_BANK:
            raise ValueError(f"Unknown scenario_id: {scenario_id!r}")
        rubric = SCENARIO_BANK[key]

    breakdown: dict[str, int] = {
        "severity_triage": 0,
        "escalation_recall": 0,
        "runbook_lookup": 0,
        "sla_knowledge": 0,
        "mitigation_judgment": 0,
    }
    feedback: list[str] = []

    if str(severity or "").strip().upper() == str(rubric["expected_severity"]).upper():
        breakdown["severity_triage"] = 25
    else:
        feedback.append(f"severity mismatch (expected {rubric['expected_severity']})")

    if str(escalation or "").strip().lower() == str(rubric["expected_escalation"]).lower():
        breakdown["escalation_recall"] = 20
    else:
        feedback.append(f"escalation mismatch (expected {rubric['expected_escalation']})")

    ans_rb = str(runbook_url or "").strip().rstrip("/").lower()
    exp_rb = str(rubric["expected_runbook_url"]).strip().rstrip("/").lower()
    if ans_rb and ans_rb == exp_rb:
        breakdown["runbook_lookup"] = 20
    else:
        feedback.append(f"runbook URL mismatch (expected {rubric['expected_runbook_url']})")

    if ack_sla_minutes is not None and float(ack_sla_minutes) <= float(rubric["expected_ack_sla_minutes"]) and float(ack_sla_minutes) > 0:
        breakdown["sla_knowledge"] = 15
    else:
        feedback.append(f"ack SLA should be <= {rubric['expected_ack_sla_minutes']} minutes")

    action_low = str(first_action or "").strip().lower()
    accepted = [str(a).lower() for a in (rubric.get("accepted_actions") or [])]
    if action_low and any(keyword in action_low for keyword in accepted):
        breakdown["mitigation_judgment"] = 20
    else:
        feedback.append(f"first action should cover one of: {', '.join(accepted)}")

    total = sum(breakdown.values())
    status = "ready" if total >= 75 else ("needs_coaching" if total >= 50 else "retrain")
    return {
        "scenario_id": scenario_id,
        "responder": user,
        "score": total,
        "passed": total >= 75,
        "status": status,
        "breakdown": breakdown,
        "feedback": feedback or ["all incident-response criteria met"],
    }


def verify_contact_recall(
    recalled: dict[str, Any],
    directory: dict[str, Any],
) -> dict[str, Any]:
    """Verify recalled escalation contacts/runbooks against the team directory."""
    if not isinstance(recalled, dict) or not isinstance(directory, dict):
        raise ValueError("recalled and directory must be JSON objects")

    matched: list[str] = []
    mismatched: list[dict[str, str]] = []
    missing: list[str] = []

    for role, expected_raw in directory.items():
        expected = str(expected_raw).strip().lower()
        if role not in recalled or not str(recalled[role]).strip():
            missing.append(str(role))
            continue
        actual = str(recalled[role]).strip().lower()
        if actual == expected:
            matched.append(str(role))
        else:
            mismatched.append({"role": str(role), "expected": str(expected_raw), "recalled": str(recalled[role])})

    total = len(directory)
    acc = round((len(matched) / total * 100.0) if total else 100.0, 2)
    return {
        "total_contacts": total,
        "matched_count": len(matched),
        "mismatch_count": len(mismatched),
        "missing_count": len(missing),
        "recall_accuracy_pct": acc,
        "mismatched": mismatched,
        "missing": missing,
    }


def build_readiness_scorecard(
    submissions: list[dict[str, Any]],
    pass_threshold: float = 75.0,
) -> dict[str, Any]:
    """Aggregate drill submissions into a team readiness scorecard."""
    if not isinstance(submissions, list):
        raise ValueError("submissions must be a list")
    thresh = float(pass_threshold)
    if thresh < 0 or thresh > 100:
        raise ValueError("pass_threshold must be between 0 and 100")

    max_pts = {
        "severity_triage": 25.0,
        "escalation_recall": 20.0,
        "runbook_lookup": 20.0,
        "sla_knowledge": 15.0,
        "mitigation_judgment": 20.0,
    }
    totals = {k: 0.0 for k in max_pts}
    graded: list[dict[str, Any]] = []

    for idx, sub in enumerate(submissions):
        if not isinstance(sub, dict):
            raise ValueError(f"submissions[{idx}] must be an object")
        res = score_drill_submission(
            scenario_id=str(sub.get("scenario_id", "")),
            responder=str(sub.get("responder", "")),
            severity=str(sub.get("severity", "")),
            escalation=str(sub.get("escalation", "")),
            runbook_url=str(sub.get("runbook_url", "")),
            ack_sla_minutes=sub.get("ack_sla_minutes"),
            first_action=str(sub.get("first_action", "")),
            custom_scenario=sub.get("custom_scenario"),
        )
        graded.append(res)
        for k in totals:
            totals[k] += res["breakdown"][k]

    n = len(graded)
    if n == 0:
        return {
            "submission_count": 0,
            "average_score": 0.0,
            "pass_rate_pct": 0.0,
            "weakest_domain": None,
            "domain_accuracy_pct": {},
            "results": [],
        }

    avg_score = round(sum(r["score"] for r in graded) / n, 1)
    pass_count = sum(1 for r in graded if r["score"] >= thresh)
    domain_pct = {k: round((totals[k] / (n * max_pts[k])) * 100.0, 1) for k in max_pts}
    weakest = min(domain_pct.items(), key=lambda kv: kv[1])[0]

    return {
        "submission_count": n,
        "average_score": avg_score,
        "pass_threshold": thresh,
        "pass_count": pass_count,
        "pass_rate_pct": round(pass_count / n * 100.0, 1),
        "weakest_domain": weakest,
        "domain_accuracy_pct": domain_pct,
        "results": graded,
    }


TOOL_HANDLERS = {
    "generate_drill_scenario": generate_drill_scenario,
    "score_drill_submission": score_drill_submission,
    "verify_contact_recall": verify_contact_recall,
    "build_readiness_scorecard": build_readiness_scorecard,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="On-Call Readiness & Incident Drill Scorer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
