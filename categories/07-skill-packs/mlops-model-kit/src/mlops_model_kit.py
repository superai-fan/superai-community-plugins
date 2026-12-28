"""Offline MLOps model-serving and lifecycle review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mlops-model-kit"

_REQUIRED_CARD_SECTIONS = (
    "intended_use",
    "limitations",
    "eval_metrics",
    "slice_checks",
    "data_lineage",
    "owner",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_feature_parity",
        "description": "Audit shared transforms, offline-online skew tests, and point-in-time joins.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shared_transform_code": {"type": "boolean"},
                "parity_test_in_ci": {"type": "boolean"},
                "point_in_time_joins": {"type": "boolean"},
                "null_handling_matched": {"type": "boolean"},
                "max_skew_pct": {"type": "number"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_serving_rollout",
        "description": "Audit artifact pinning, shadow deploys, canary ramp, latency SLA, and rollback.",
        "input_schema": {
            "type": "object",
            "properties": {
                "artifact_digest_pinned": {"type": "boolean"},
                "shadow_deploy_completed": {"type": "boolean"},
                "canary_enabled": {"type": "boolean"},
                "instant_rollback_ready": {"type": "boolean"},
                "p95_latency_ms": {"type": "number"},
                "latency_sla_ms": {"type": "number"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_drift_and_monitoring",
        "description": "Audit feature/prediction drift monitors, ground-truth tracking, and alerts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "feature_drift_monitor": {"type": "boolean"},
                "prediction_drift_monitor": {"type": "boolean"},
                "delayed_label_eval": {"type": "boolean"},
                "retrain_trigger_defined": {"type": "boolean"},
                "alert_owner": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_model_card",
        "description": "Audit model card completeness across required governance sections.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sections_present": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["sections_present"],
        },
    },
    {
        "name": "render_mlops_review",
        "description": "Render a Markdown MLOps model-serving & lifecycle review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "model_name": {"type": "string"},
                "parity": {"type": "object"},
                "rollout": {"type": "object"},
                "drift": {"type": "object"},
                "card_sections": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["model_name"],
        },
    },
]


def _audit_feature_parity(args: dict[str, Any]) -> dict[str, Any]:
    shared = bool(args.get("shared_transform_code", False))
    ci_test = bool(args.get("parity_test_in_ci", False))
    pit = bool(args.get("point_in_time_joins", False))
    null_ok = bool(args.get("null_handling_matched", False))
    skew = float(args.get("max_skew_pct", 0.0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not pit:
        blockers.append("Use point-in-time feature joins to prevent training data leakage.")
    if not ci_test:
        blockers.append("Run automated offline-vs-online feature parity tests in CI.")
    if not shared:
        warnings.append("Share feature transformation code or feature store definitions between train/serve.")
    if not null_ok:
        warnings.append("Align default/missing-value handling across training and serving paths.")
    if skew > 2.0:
        blockers.append(f"Observed offline-online feature skew ({skew}%) exceeds 2.0% threshold.")
    elif skew > 0.5:
        warnings.append(f"Observed feature skew ({skew}%) warrants investigation (> 0.5%).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "max_skew_pct": skew, "blockers": blockers, "warnings": warnings}


def _audit_serving_rollout(args: dict[str, Any]) -> dict[str, Any]:
    pinned = bool(args.get("artifact_digest_pinned", False))
    shadow = bool(args.get("shadow_deploy_completed", False))
    canary = bool(args.get("canary_enabled", False))
    rollback = bool(args.get("instant_rollback_ready", False))
    p95 = float(args.get("p95_latency_ms", 0.0))
    sla = float(args.get("latency_sla_ms", 0.0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not pinned:
        blockers.append("Pin model artifact by immutable content digest/version (never mutable 'latest').")
    if not rollback:
        blockers.append("Verify instant rollback to prior stable model version before promoting.")
    if not shadow:
        warnings.append("Run shadow-mode inference before shifting live user traffic.")
    if not canary:
        warnings.append("Ramp traffic progressively via canary split rather than 0->100% cutover.")
    if sla > 0 and p95 > sla:
        blockers.append(f"Serving p95 latency ({p95}ms) breaches SLA ({sla}ms).")
    elif sla > 0 and p95 > sla * 0.85:
        warnings.append(f"Serving p95 latency ({p95}ms) leaves <15% headroom vs SLA ({sla}ms).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "p95_latency_ms": p95, "latency_sla_ms": sla, "blockers": blockers, "warnings": warnings}


def _audit_drift_and_monitoring(args: dict[str, Any]) -> dict[str, Any]:
    feat_d = bool(args.get("feature_drift_monitor", False))
    pred_d = bool(args.get("prediction_drift_monitor", False))
    labels = bool(args.get("delayed_label_eval", False))
    retrain = bool(args.get("retrain_trigger_defined", False))
    owner = str(args.get("alert_owner", "")).strip()

    blockers: list[str] = []
    warnings: list[str] = []

    if not feat_d and not pred_d:
        blockers.append("Configure at least feature-drift and prediction-drift monitoring.")
    elif not feat_d or not pred_d:
        warnings.append("Monitor both input feature drift and output prediction distribution drift.")
    if not owner:
        blockers.append("Assign an alert_owner team responsible for model drift incidents.")
    if not labels:
        warnings.append("Track delayed ground-truth evaluation metrics once labels arrive.")
    if not retrain:
        warnings.append("Document objective drift/age triggers for model retraining.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "alert_owner": owner or None, "blockers": blockers, "warnings": warnings}


def _audit_model_card(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("sections_present")
    if not isinstance(raw, list):
        raise ValueError("sections_present must be a list")
    present = {str(s).strip().lower() for s in raw if str(s).strip()}
    missing = [s for s in _REQUIRED_CARD_SECTIONS if s not in present]
    pct = round(((len(_REQUIRED_CARD_SECTIONS) - len(missing)) / len(_REQUIRED_CARD_SECTIONS)) * 100.0, 1)
    status = "READY" if not missing else ("BLOCKED" if "owner" in missing or "limitations" in missing else "CONDITIONAL")
    return {
        "status": status,
        "completeness_pct": pct,
        "present_sections": sorted(present & set(_REQUIRED_CARD_SECTIONS)),
        "missing_sections": missing,
    }


def _render_mlops_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("model_name", "")).strip()
    if not name:
        raise ValueError("model_name is required")

    sections: list[str] = [f"# MLOps Model-Serving Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("parity"), dict):
        r = _audit_feature_parity(args["parity"])
        statuses.append(r["status"])
        sections.extend(["## 1. Feature Parity & Skew", f"- Status: **{r['status']}** (max skew `{r['max_skew_pct']}%`)", ""])
    if isinstance(args.get("rollout"), dict):
        r = _audit_serving_rollout(args["rollout"])
        statuses.append(r["status"])
        sections.extend(["## 2. Serving Rollout & Rollback", f"- Status: **{r['status']}** (p95 `{r['p95_latency_ms']}ms` / SLA `{r['latency_sla_ms']}ms`)", ""])
    if isinstance(args.get("drift"), dict):
        r = _audit_drift_and_monitoring(args["drift"])
        statuses.append(r["status"])
        sections.extend(["## 3. Drift Monitoring", f"- Status: **{r['status']}** (owner `{r['alert_owner']}`)", ""])
    if args.get("card_sections") is not None:
        r = _audit_model_card({"sections_present": args["card_sections"]})
        statuses.append(r["status"])
        sections.extend(["## 4. Model Card", f"- Status: **{r['status']}** (`{r['completeness_pct']}%` complete)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "model_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_feature_parity": _audit_feature_parity,
    "audit_serving_rollout": _audit_serving_rollout,
    "audit_drift_and_monitoring": _audit_drift_and_monitoring,
    "audit_model_card": _audit_model_card,
    "render_mlops_review": _render_mlops_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="mlops-model-kit")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
