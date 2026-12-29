"""Pure-stdlib webhook HMAC integration contract test-vector generator and verifier."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-hmac-test"

_DIGEST_MAP = {
    "sha256": hashlib.sha256,
    "sha512": hashlib.sha512,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_contract_suite",
        "description": "Generate canonical positive and negative HMAC webhook contract test vectors using a demo key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "demo_key": {"type": "string"},
                "now_ts": {"type": "integer"},
                "tolerance_seconds": {"type": "integer", "minimum": 1},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "event_id": {"type": "string"},
            },
            "required": ["body", "demo_key", "now_ts"],
        },
    },
    {
        "name": "verify_test_vector",
        "description": "Verify a webhook test vector with constant-time HMAC, timestamp skew, and replay checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "headers": {"type": "object"},
                "active_keys": {"type": "array", "items": {"type": "string"}},
                "now_ts": {"type": "integer"},
                "tolerance_seconds": {"type": "integer", "minimum": 1},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
                "seen_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["body", "headers", "active_keys", "now_ts"],
        },
    },
    {
        "name": "build_rotation_vectors",
        "description": "Generate primary, secondary, and retired demo-key vectors for key-rotation drills.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string"},
                "primary_key": {"type": "string"},
                "secondary_key": {"type": "string"},
                "retired_key": {"type": "string"},
                "now_ts": {"type": "integer"},
                "algorithm": {"type": "string", "enum": ["sha256", "sha512"]},
            },
            "required": ["body", "primary_key", "secondary_key", "now_ts"],
        },
    },
    {
        "name": "score_verifier_results",
        "description": "Compare observed verifier allow/reject verdicts against expected contract suite outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "array", "items": {"type": "object"}},
                "observed": {"type": "object"},
            },
            "required": ["vectors", "observed"],
        },
    },
    {
        "name": "render_suite_markdown",
        "description": "Export a readable Markdown table summarizing contract test vectors and expectations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "suite": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["suite"],
        },
    },
]


def _compute_sig(signing_key: str, timestamp: int, body: str, algorithm: str) -> str:
    algo = algorithm.lower()
    if algo not in _DIGEST_MAP:
        raise ValueError(f"Unsupported algorithm: '{algorithm}'")
    message = f"{int(timestamp)}.{body}".encode("utf-8")
    return hmac.new(signing_key.encode("utf-8"), message, _DIGEST_MAP[algo]).hexdigest()


def _parse_sig_header(raw_header: str) -> tuple[int | None, list[str]]:
    ts_val: int | None = None
    sigs: list[str] = []
    for part in str(raw_header).split(","):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        key, val = piece.split("=", 1)
        k = key.strip().lower()
        v = val.strip()
        if k == "t" and v.lstrip("-").isdigit():
            ts_val = int(v)
        elif k == "v1" and v:
            sigs.append(v)
    return ts_val, sigs


def _format_sig_header(timestamp: int, sig: str) -> str:
    return f"t={int(timestamp)},v1={sig}"


def generate_contract_suite(
    body: str,
    demo_key: str,
    now_ts: int,
    tolerance_seconds: int = 300,
    algorithm: str = "sha256",
    event_id: str = "evt_demo_1001",
) -> dict[str, Any]:
    """Build deterministic positive and negative HMAC webhook contract test vectors."""
    if not isinstance(body, str) or not body:
        raise ValueError("body must be a non-empty string")
    if not isinstance(demo_key, str) or not demo_key:
        raise ValueError("demo_key must be a non-empty string")
    tol = int(tolerance_seconds)
    if tol <= 0:
        raise ValueError("tolerance_seconds must be positive")
    algo = algorithm.lower()
    now = int(now_ts)
    valid_sig = _compute_sig(demo_key, now, body, algo)
    expired_ts = now - (tol + 60)
    future_ts = now + (tol + 60)
    tampered_body = body + " "
    wrong_key_sig = _compute_sig(demo_key + "-wrong", now, body, algo)
    other_algo = "sha512" if algo == "sha256" else "sha256"

    vectors = [
        {
            "id": "valid_baseline",
            "category": "positive",
            "expected_accept": True,
            "expected_reason": "ok",
            "body": body,
            "headers": {"X-Webhook-Id": event_id, "X-Webhook-Signature": _format_sig_header(now, valid_sig)},
            "seen_ids": [],
        },
        {
            "id": "tampered_body",
            "category": "integrity",
            "expected_accept": False,
            "expected_reason": "signature_mismatch",
            "body": tampered_body,
            "headers": {"X-Webhook-Id": event_id + "_tampered", "X-Webhook-Signature": _format_sig_header(now, valid_sig)},
            "seen_ids": [],
        },
        {
            "id": "expired_timestamp",
            "category": "anti_replay",
            "expected_accept": False,
            "expected_reason": "timestamp_out_of_window",
            "body": body,
            "headers": {
                "X-Webhook-Id": event_id + "_exp",
                "X-Webhook-Signature": _format_sig_header(expired_ts, _compute_sig(demo_key, expired_ts, body, algo)),
            },
            "seen_ids": [],
        },
        {
            "id": "future_skew_timestamp",
            "category": "anti_replay",
            "expected_accept": False,
            "expected_reason": "timestamp_out_of_window",
            "body": body,
            "headers": {
                "X-Webhook-Id": event_id + "_fut",
                "X-Webhook-Signature": _format_sig_header(future_ts, _compute_sig(demo_key, future_ts, body, algo)),
            },
            "seen_ids": [],
        },
        {
            "id": "replayed_event_id",
            "category": "anti_replay",
            "expected_accept": False,
            "expected_reason": "duplicate_event_id",
            "body": body,
            "headers": {"X-Webhook-Id": event_id, "X-Webhook-Signature": _format_sig_header(now, valid_sig)},
            "seen_ids": [event_id],
        },
        {
            "id": "wrong_signing_key",
            "category": "integrity",
            "expected_accept": False,
            "expected_reason": "signature_mismatch",
            "body": body,
            "headers": {"X-Webhook-Id": event_id + "_wk", "X-Webhook-Signature": _format_sig_header(now, wrong_key_sig)},
            "seen_ids": [],
        },
        {
            "id": "wrong_algorithm_digest",
            "category": "integrity",
            "expected_accept": False,
            "expected_reason": "signature_mismatch",
            "body": body,
            "headers": {
                "X-Webhook-Id": event_id + "_alg",
                "X-Webhook-Signature": _format_sig_header(now, _compute_sig(demo_key, now, body, other_algo)),
            },
            "seen_ids": [],
        },
        {
            "id": "missing_signature_header",
            "category": "header",
            "expected_accept": False,
            "expected_reason": "missing_signature",
            "body": body,
            "headers": {"X-Webhook-Id": event_id + "_nosig"},
            "seen_ids": [],
        },
        {
            "id": "malformed_signature_header",
            "category": "header",
            "expected_accept": False,
            "expected_reason": "malformed_header",
            "body": body,
            "headers": {"X-Webhook-Id": event_id + "_bad", "X-Webhook-Signature": "invalid-format"},
            "seen_ids": [],
        },
    ]
    return {
        "algorithm": algo,
        "now_ts": now,
        "tolerance_seconds": tol,
        "vector_count": len(vectors),
        "positive_count": 1,
        "negative_count": len(vectors) - 1,
        "vectors": vectors,
    }


def verify_test_vector(
    body: str,
    headers: dict[str, Any],
    active_keys: list[str],
    now_ts: int,
    tolerance_seconds: int = 300,
    algorithm: str = "sha256",
    seen_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Verify a webhook delivery vector using constant-time HMAC comparison."""
    if not isinstance(headers, dict):
        raise ValueError("headers must be an object")
    if not isinstance(active_keys, list) or not active_keys:
        raise ValueError("active_keys must be a non-empty list")
    lower_hdrs = {str(k).lower(): str(v) for k, v in headers.items()}
    sig_hdr = lower_hdrs.get("x-webhook-signature", "").strip()
    event_id = lower_hdrs.get("x-webhook-id", "").strip()
    if not sig_hdr:
        return {"accepted": False, "reason": "missing_signature", "matched_key_index": None}

    ts_val, candidates = _parse_sig_header(sig_hdr)
    if ts_val is None or not candidates:
        return {"accepted": False, "reason": "malformed_header", "matched_key_index": None}

    if abs(int(now_ts) - ts_val) > int(tolerance_seconds):
        return {"accepted": False, "reason": "timestamp_out_of_window", "matched_key_index": None}

    seen_set = {str(x).strip() for x in (seen_ids or []) if str(x).strip()}
    if event_id and event_id in seen_set:
        return {"accepted": False, "reason": "duplicate_event_id", "matched_key_index": None}

    for idx, key in enumerate(active_keys):
        expected = _compute_sig(str(key), ts_val, body, algorithm)
        for cand in candidates:
            if hmac.compare_digest(expected, cand):
                return {"accepted": True, "reason": "ok", "matched_key_index": idx}

    return {"accepted": False, "reason": "signature_mismatch", "matched_key_index": None}


def build_rotation_vectors(
    body: str,
    primary_key: str,
    secondary_key: str,
    retired_key: str = "demo-retired-key-only",
    now_ts: int = 1767225600,
    algorithm: str = "sha256",
) -> dict[str, Any]:
    """Emit dual-key rotation vectors covering primary, secondary, combined, and retired keys."""
    now = int(now_ts)
    algo = algorithm.lower()
    p_sig = _compute_sig(primary_key, now, body, algo)
    s_sig = _compute_sig(secondary_key, now, body, algo)
    r_sig = _compute_sig(retired_key, now, body, algo)
    vectors = [
        {
            "id": "primary_only",
            "expected_accept": True,
            "body": body,
            "headers": {"X-Webhook-Id": "rot_1", "X-Webhook-Signature": _format_sig_header(now, p_sig)},
        },
        {
            "id": "secondary_only",
            "expected_accept": True,
            "body": body,
            "headers": {"X-Webhook-Id": "rot_2", "X-Webhook-Signature": _format_sig_header(now, s_sig)},
        },
        {
            "id": "dual_header_transition",
            "expected_accept": True,
            "body": body,
            "headers": {"X-Webhook-Id": "rot_3", "X-Webhook-Signature": f"t={now},v1={p_sig},v1={s_sig}"},
        },
        {
            "id": "retired_key_rejected",
            "expected_accept": False,
            "body": body,
            "headers": {"X-Webhook-Id": "rot_4", "X-Webhook-Signature": _format_sig_header(now, r_sig)},
        },
    ]
    return {"algorithm": algo, "now_ts": now, "vector_count": len(vectors), "vectors": vectors}


def score_verifier_results(vectors: list[dict[str, Any]], observed: dict[str, bool]) -> dict[str, Any]:
    """Compare observed receiver verdicts against expected suite outcomes."""
    if not isinstance(vectors, list) or not vectors:
        raise ValueError("vectors must be a non-empty list")
    if not isinstance(observed, dict):
        raise ValueError("observed must be an object mapping vector_id -> bool")
    passed = 0
    mismatches: list[dict[str, Any]] = []
    for vec in vectors:
        vid = str(vec["id"])
        exp = bool(vec["expected_accept"])
        got = observed.get(vid)
        if got is not None and bool(got) == exp:
            passed += 1
        else:
            mismatches.append({"id": vid, "expected": exp, "observed": got})
    pct = round((passed / len(vectors)) * 100.0, 2)
    return {
        "total": len(vectors),
        "passed": passed,
        "failed": len(mismatches),
        "pass_rate_pct": pct,
        "all_passed": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def render_suite_markdown(suite: dict[str, Any], title: str = "Webhook HMAC Contract Suite") -> dict[str, Any]:
    """Export a concise Markdown table of contract test vectors."""
    vectors = suite.get("vectors", [])
    lines = [
        f"# {title}",
        "",
        f"- Algorithm: `{suite.get('algorithm', 'sha256')}` | Tolerance: {suite.get('tolerance_seconds', 300)}s | Vectors: {len(vectors)}",
        "",
        "| ID | Category | Expected | Reason |",
        "| --- | --- | --- | --- |",
    ]
    for v in vectors:
        exp = "accept" if v.get("expected_accept") else "reject"
        lines.append(f"| `{v.get('id')}` | {v.get('category', 'general')} | {exp} | `{v.get('expected_reason', '-')}` |")
    return {"format": "markdown", "content": "\n".join(lines), "vector_count": len(vectors)}


_HANDLERS = {
    "generate_contract_suite": generate_contract_suite,
    "verify_test_vector": verify_test_vector,
    "build_rotation_vectors": build_rotation_vectors,
    "score_verifier_results": score_verifier_results,
    "render_suite_markdown": render_suite_markdown,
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
    parser = argparse.ArgumentParser(description="Webhook HMAC contract test-vector generator")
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
