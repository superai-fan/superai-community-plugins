"""Offline OWASP SAMM / NIST SSDF secure-SDLC maturity and release-gate auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ssdlc-gate-audit"

STAGES = ("design", "build", "test", "deploy", "incident")

PRACTICES: tuple[dict[str, Any], ...] = (
    {"id": "DES-1", "stage": "design", "ssdf": "PO.1", "weight": 5, "effort": "medium", "title": "Security requirements and abuse cases captured during design"},
    {"id": "DES-2", "stage": "design", "ssdf": "PW.1", "weight": 5, "effort": "medium", "title": "Threat modeling performed for material architecture changes"},
    {"id": "DES-3", "stage": "design", "ssdf": "PW.2", "weight": 4, "effort": "low", "title": "Design peer review verifies trust boundaries and authz"},
    {"id": "BLD-1", "stage": "build", "ssdf": "PS.1", "weight": 5, "effort": "low", "title": "Version-controlled protected branches with mandatory peer review"},
    {"id": "BLD-2", "stage": "build", "ssdf": "PW.4", "weight": 5, "effort": "medium", "title": "Pinned dependencies, lockfiles, and generated SBOM"},
    {"id": "BLD-3", "stage": "build", "ssdf": "PS.2", "weight": 5, "effort": "medium", "title": "Isolated ephemeral builds with signed provenance"},
    {"id": "TST-1", "stage": "test", "ssdf": "PW.7", "weight": 5, "effort": "low", "title": "Automated SAST and SCA checks block high/critical findings"},
    {"id": "TST-2", "stage": "test", "ssdf": "PW.8", "weight": 4, "effort": "medium", "title": "Dynamic security testing and fuzzing for untrusted parsers"},
    {"id": "TST-3", "stage": "test", "ssdf": "PW.9", "weight": 4, "effort": "low", "title": "Credential/leak scanning runs on every pull request"},
    {"id": "DEP-1", "stage": "deploy", "ssdf": "PS.3", "weight": 5, "effort": "low", "title": "Artifact signatures and policies verified prior to deploy"},
    {"id": "DEP-2", "stage": "deploy", "ssdf": "PO.3", "weight": 4, "effort": "medium", "title": "Hardened IaC/container configs validated by policy gate"},
    {"id": "DEP-3", "stage": "deploy", "ssdf": "PO.5", "weight": 4, "effort": "low", "title": "Staged canary rollout with tested automated rollback"},
    {"id": "INC-1", "stage": "incident", "ssdf": "RV.1", "weight": 5, "effort": "low", "title": "Coordinated vulnerability disclosure and triage SLA"},
    {"id": "INC-2", "stage": "incident", "ssdf": "RV.2", "weight": 4, "effort": "medium", "title": "Automated security alerting and incident playbooks"},
    {"id": "INC-3", "stage": "incident", "ssdf": "RV.3", "weight": 4, "effort": "low", "title": "Blameless postmortems feed root-cause regression tests"},
)

RELEASE_GATES: dict[str, tuple[str, ...]] = {
    "staging": ("peer_review", "sast_clean", "sca_clean"),
    "production": ("peer_review", "sast_clean", "sca_clean", "sbom_attached", "signed_artifact", "rollback_tested"),
    "regulated": ("peer_review", "sast_clean", "sca_clean", "sbom_attached", "signed_artifact", "rollback_tested", "threat_model_current", "dast_passed"),
}

TOOL_SPEC = [
    {
        "name": "list_practices",
        "description": "List built-in OWASP SAMM / NIST SSDF practices filtered by SDLC stage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string"},
            },
        },
    },
    {
        "name": "score_ssdlc_maturity",
        "description": "Score secure-SDLC maturity (0-3) overall and per lifecycle stage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "levels": {"type": "object"},
                "team": {"type": "string"},
            },
            "required": ["levels"],
        },
    },
    {
        "name": "evaluate_release_gate",
        "description": "Evaluate release-candidate checks against staging, production, or regulated gates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string"},
                "checks": {"type": "object"},
                "waivers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["checks"],
        },
    },
    {
        "name": "compare_teams",
        "description": "Compare secure-SDLC maturity scores across multiple engineering teams.",
        "input_schema": {
            "type": "object",
            "properties": {
                "teams": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["teams"],
        },
    },
    {
        "name": "plan_maturity_upgrade",
        "description": "Generate prioritized improvement steps to raise maturity toward a target level.",
        "input_schema": {
            "type": "object",
            "properties": {
                "levels": {"type": "object"},
                "target_level": {"type": "integer"},
            },
            "required": ["levels"],
        },
    },
]


def list_practices(args: dict[str, Any]) -> dict[str, Any]:
    stage = str(args.get("stage") or "all").strip().lower()
    if stage != "all" and stage not in STAGES:
        raise ValueError(f"Unknown stage '{stage}'. Expected one of {list(STAGES)}.")
    items = [dict(p) for p in PRACTICES if stage == "all" or p["stage"] == stage]
    return {"stage": stage, "count": len(items), "practices": items}


def score_ssdlc_maturity(args: dict[str, Any]) -> dict[str, Any]:
    levels = args.get("levels")
    if not isinstance(levels, dict):
        raise ValueError("'levels' must be a JSON object mapping practice IDs to 0..3.")
    team = str(args.get("team") or "default-team").strip()
    norm = {str(k).strip().upper(): max(0, min(3, int(v))) for k, v in levels.items()}

    stage_acc: dict[str, list[tuple[float, float]]] = {s: [] for s in STAGES}
    rows = []
    for p in PRACTICES:
        lvl = norm.get(p["id"], 0)
        stage_acc[p["stage"]].append((float(lvl), float(p["weight"])))
        rows.append({"id": p["id"], "stage": p["stage"], "ssdf": p["ssdf"], "weight": p["weight"], "effort": p["effort"], "level": lvl, "title": p["title"]})

    stage_scores: dict[str, float] = {}
    tot_w = 0.0
    tot_wl = 0.0
    for st in STAGES:
        pairs = stage_acc[st]
        ws = sum(w for _, w in pairs)
        wls = sum(lv * w for lv, w in pairs)
        stage_scores[st] = round(wls / ws, 2) if ws else 0.0
        tot_w += ws
        tot_wl += wls

    overall = round(tot_wl / tot_w, 2) if tot_w else 0.0
    weakest = min(stage_scores.items(), key=lambda kv: kv[1])[0]
    return {
        "team": team,
        "overall_level": overall,
        "maturity_pct": round((overall / 3.0) * 100.0, 2),
        "weakest_stage": weakest,
        "stage_scores": stage_scores,
        "practices": rows,
    }


def evaluate_release_gate(args: dict[str, Any]) -> dict[str, Any]:
    tier = str(args.get("tier") or "production").strip().lower()
    if tier not in RELEASE_GATES:
        raise ValueError(f"Unknown tier '{tier}'. Expected one of {sorted(RELEASE_GATES)}.")
    checks = args.get("checks")
    if not isinstance(checks, dict):
        raise ValueError("'checks' must be a JSON object.")
    waivers = args.get("waivers") or []
    waived_keys = {
        str(w.get("check")).strip()
        for w in waivers
        if isinstance(w, dict) and w.get("check") and w.get("approver") and len(str(w.get("reason") or "")) >= 10
    }

    required = RELEASE_GATES[tier]
    passed = []
    waived = []
    failed = []
    for req in required:
        if checks.get(req, False):
            passed.append(req)
        elif req in waived_keys:
            waived.append(req)
        else:
            failed.append(req)

    verdict = "go" if not failed else "no_go"
    return {
        "tier": tier,
        "verdict": verdict,
        "release_approved": verdict == "go",
        "passed": passed,
        "waived": waived,
        "failed": failed,
        "required_count": len(required),
    }


def compare_teams(args: dict[str, Any]) -> dict[str, Any]:
    teams = args.get("teams")
    if not isinstance(teams, list) or not teams:
        raise ValueError("'teams' must be a non-empty list.")
    entries = []
    for idx, t in enumerate(teams):
        if not isinstance(t, dict):
            continue
        sc = score_ssdlc_maturity({"team": t.get("team") or f"team-{idx + 1}", "levels": t.get("levels") or {}})
        entries.append({"team": sc["team"], "overall_level": sc["overall_level"], "maturity_pct": sc["maturity_pct"], "weakest_stage": sc["weakest_stage"]})
    entries.sort(key=lambda e: (-e["overall_level"], e["team"]))
    avg_lvl = round(sum(e["overall_level"] for e in entries) / len(entries), 2) if entries else 0.0
    return {"team_count": len(entries), "avg_overall_level": avg_lvl, "ranking": entries}


def plan_maturity_upgrade(args: dict[str, Any]) -> dict[str, Any]:
    target = max(1, min(3, int(args.get("target_level", 2))))
    sc = score_ssdlc_maturity({"levels": args.get("levels")})
    effort_rank = {"low": 1, "medium": 2, "high": 3}

    steps = []
    for p in sc["practices"]:
        gap = target - p["level"]
        if gap > 0:
            steps.append({
                "id": p["id"],
                "stage": p["stage"],
                "ssdf": p["ssdf"],
                "current_level": p["level"],
                "target_level": target,
                "gap": gap,
                "priority_score": gap * p["weight"],
                "effort": p["effort"],
                "title": p["title"],
            })
    steps.sort(key=lambda s: (-s["priority_score"], effort_rank.get(s["effort"], 2), s["id"]))
    return {
        "current_overall_level": sc["overall_level"],
        "target_level": target,
        "step_count": len(steps),
        "steps": steps,
    }


_HANDLERS = {
    "list_practices": list_practices,
    "score_ssdlc_maturity": score_ssdlc_maturity,
    "evaluate_release_gate": evaluate_release_gate,
    "compare_teams": compare_teams,
    "plan_maturity_upgrade": plan_maturity_upgrade,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OWASP SAMM / NIST SSDF SDLC gate auditor CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
