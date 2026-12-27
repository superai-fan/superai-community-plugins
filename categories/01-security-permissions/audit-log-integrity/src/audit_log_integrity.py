"""Pure-stdlib tamper-evident SHA-256 hash-chain and Merkle audit-log verifier."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from typing import Any

PLUGIN_ID = "superai-audit-log-integrity"
GENESIS_HASH = "0" * 64

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_hash_chain",
        "description": "Build a tamper-evident SHA-256 hash chain and checkpoint from event objects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "genesis_hash": {"type": "string"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "append_event",
        "description": "Append a single event to an existing hash-chained audit log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "event": {"type": "object"},
                "genesis_hash": {"type": "string"},
            },
            "required": ["entries", "event"],
        },
    },
    {
        "name": "verify_hash_chain",
        "description": "Verify hash-chain integrity and pinpoint tampered, reordered, or deleted entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "genesis_hash": {"type": "string"},
                "expected_head_hash": {"type": "string"},
                "expected_merkle_root": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "build_merkle_proof",
        "description": "Compute Merkle root and inclusion proof path for an entry index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array"},
                "index": {"type": "integer"},
            },
            "required": ["entries", "index"],
        },
    },
    {
        "name": "verify_merkle_proof",
        "description": "Verify a Merkle inclusion proof against an expected root hash.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "leaf_hash": {"type": "string"},
                "proof": {"type": "array", "items": {"type": "object"}},
                "expected_root": {"type": "string"},
            },
            "required": ["leaf_hash", "proof", "expected_root"],
        },
    },
]


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _entry_digest(seq: int, prev_hash: str, event: dict[str, Any]) -> str:
    material = f"{seq}|{prev_hash}|{_canonical_json(event)}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def _leaf_hash(item: Any) -> str:
    if isinstance(item, dict) and isinstance(item.get("hash"), str) and len(item["hash"]) == 64:
        raw = item["hash"].lower().encode("ascii")
    elif isinstance(item, str) and len(item) == 64 and all(c in "0123456789abcdefABCDEF" for c in item):
        raw = item.lower().encode("ascii")
    else:
        raw = _canonical_json(item).encode("utf-8")
    return hashlib.sha256(b"\x00" + raw).hexdigest()


def _parent_hash(left: str, right: str) -> str:
    return hashlib.sha256(b"\x01" + bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


def _build_merkle_levels(leaves: list[str]) -> list[list[str]]:
    if not leaves:
        return [[GENESIS_HASH]]
    levels: list[list[str]] = [list(leaves)]
    curr = list(leaves)
    while len(curr) > 1:
        nxt: list[str] = []
        for i in range(0, len(curr), 2):
            left = curr[i]
            right = curr[i + 1] if i + 1 < len(curr) else curr[i]
            nxt.append(_parent_hash(left, right))
        levels.append(nxt)
        curr = nxt
    return levels


def _make_checkpoint(entries: list[dict[str, Any]], genesis: str) -> dict[str, Any]:
    leaves = [_leaf_hash(e) for e in entries]
    levels = _build_merkle_levels(leaves)
    root = levels[-1][0]
    head = entries[-1]["hash"] if entries else genesis
    return {
        "length": len(entries),
        "genesis_hash": genesis,
        "head_hash": head,
        "merkle_root": root,
    }


def build_hash_chain(events: list[dict[str, Any]], genesis_hash: str = GENESIS_HASH) -> dict[str, Any]:
    """Build a sequential SHA-256 hash-chained log from event dictionaries."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    genesis = str(genesis_hash).strip().lower()
    if len(genesis) != 64 or not all(c in "0123456789abcdef" for c in genesis):
        raise ValueError("genesis_hash must be a 64-character hex string")

    entries: list[dict[str, Any]] = []
    prev = genesis
    for seq, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"Event at index {seq} must be a JSON object")
        digest = _entry_digest(seq, prev, event)
        entries.append({
            "seq": seq,
            "prev_hash": prev,
            "event": event,
            "hash": digest,
        })
        prev = digest

    checkpoint = _make_checkpoint(entries, genesis)
    return {"entries": entries, "checkpoint": checkpoint}


def append_event(
    entries: list[dict[str, Any]],
    event: dict[str, Any],
    genesis_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Append a single event to an existing hash-chained log."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    if not isinstance(event, dict):
        raise ValueError("event must be a JSON object")
    genesis = str(genesis_hash).strip().lower()
    if entries:
        last = entries[-1]
        if not isinstance(last, dict) or "seq" not in last or "hash" not in last:
            raise ValueError("Last entry must contain 'seq' and 'hash'")
        next_seq = int(last["seq"]) + 1
        prev = str(last["hash"]).strip().lower()
    else:
        next_seq = 0
        prev = genesis

    digest = _entry_digest(next_seq, prev, event)
    new_entry = {"seq": next_seq, "prev_hash": prev, "event": event, "hash": digest}
    updated = list(entries) + [new_entry]
    return {
        "appended": new_entry,
        "entries": updated,
        "checkpoint": _make_checkpoint(updated, genesis),
    }


def verify_hash_chain(
    entries: list[dict[str, Any]],
    genesis_hash: str = GENESIS_HASH,
    expected_head_hash: str | None = None,
    expected_merkle_root: str | None = None,
) -> dict[str, Any]:
    """Verify hash-chain continuity and pinpoint tampered, reordered, or deleted entries."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    genesis = str(genesis_hash).strip().lower()
    anomalies: list[dict[str, Any]] = []
    expected_prev = genesis

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            anomalies.append({"index": idx, "type": "invalid_entry", "message": "Entry is not a JSON object."})
            continue
        seq = entry.get("seq")
        prev_hash = str(entry.get("prev_hash", "")).strip().lower()
        event = entry.get("event")
        recorded_hash = str(entry.get("hash", "")).strip().lower()

        if seq != idx:
            anomalies.append({
                "index": idx,
                "type": "sequence_gap_or_reorder",
                "expected_seq": idx,
                "actual_seq": seq,
                "message": f"Expected seq={idx}, found seq={seq} (possible deletion or reordering).",
            })
        if not hmac.compare_digest(prev_hash, expected_prev):
            anomalies.append({
                "index": idx,
                "type": "broken_prev_link",
                "expected_prev": expected_prev,
                "actual_prev": prev_hash,
                "message": f"prev_hash mismatch at index {idx}.",
            })
        if not isinstance(event, dict):
            anomalies.append({"index": idx, "type": "invalid_event", "message": "Missing or non-object event payload."})
        else:
            recomputed = _entry_digest(int(seq) if isinstance(seq, int) else idx, prev_hash, event)
            if not hmac.compare_digest(recomputed, recorded_hash):
                anomalies.append({
                    "index": idx,
                    "type": "payload_tampered",
                    "expected_hash": recomputed,
                    "actual_hash": recorded_hash,
                    "message": f"Entry hash mismatch at index {idx} (event payload or metadata altered).",
                })
        expected_prev = recorded_hash if len(recorded_hash) == 64 else expected_prev

    checkpoint = _make_checkpoint(
        [e for e in entries if isinstance(e, dict) and isinstance(e.get("hash"), str) and len(e["hash"]) == 64],
        genesis,
    )
    if expected_head_hash is not None:
        exp_h = str(expected_head_hash).strip().lower()
        if not hmac.compare_digest(checkpoint["head_hash"], exp_h):
            anomalies.append({
                "index": len(entries) - 1,
                "type": "head_checkpoint_mismatch",
                "expected_hash": exp_h,
                "actual_hash": checkpoint["head_hash"],
                "message": "Chain head hash does not match expected checkpoint.",
            })
    if expected_merkle_root is not None:
        exp_r = str(expected_merkle_root).strip().lower()
        if not hmac.compare_digest(checkpoint["merkle_root"], exp_r):
            anomalies.append({
                "index": -1,
                "type": "merkle_root_mismatch",
                "expected_root": exp_r,
                "actual_root": checkpoint["merkle_root"],
                "message": "Merkle root does not match expected checkpoint.",
            })

    return {
        "valid": len(anomalies) == 0,
        "verdict": "pass" if not anomalies else "fail",
        "checked_entries": len(entries),
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
        "checkpoint": checkpoint,
    }


def build_merkle_proof(entries: list[Any], index: int) -> dict[str, Any]:
    """Compute Merkle root and inclusion proof for the entry at `index`."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("entries must be a non-empty list")
    if not isinstance(index, int) or isinstance(index, bool) or not (0 <= index < len(entries)):
        raise ValueError(f"index must be between 0 and {len(entries) - 1}")

    leaves = [_leaf_hash(e) for e in entries]
    levels = _build_merkle_levels(leaves)
    proof: list[dict[str, str]] = []
    pos = index
    for level in levels[:-1]:
        if pos % 2 == 0:
            sibling_pos = pos + 1 if pos + 1 < len(level) else pos
            direction = "right"
        else:
            sibling_pos = pos - 1
            direction = "left"
        proof.append({"position": direction, "hash": level[sibling_pos]})
        pos //= 2

    return {
        "index": index,
        "leaf_count": len(leaves),
        "leaf_hash": leaves[index],
        "merkle_root": levels[-1][0],
        "proof": proof,
    }


def verify_merkle_proof(
    leaf_hash: str,
    proof: list[dict[str, str]],
    expected_root: str,
) -> dict[str, Any]:
    """Verify a Merkle inclusion proof against an expected root hash."""
    if not isinstance(leaf_hash, str) or len(leaf_hash.strip()) != 64:
        raise ValueError("leaf_hash must be a 64-character hex string")
    if not isinstance(expected_root, str) or len(expected_root.strip()) != 64:
        raise ValueError("expected_root must be a 64-character hex string")
    if not isinstance(proof, list):
        raise ValueError("proof must be a list of sibling objects")

    curr = leaf_hash.strip().lower()
    for step in proof:
        if not isinstance(step, dict):
            raise ValueError("Each proof step must be an object")
        pos = str(step.get("position", "")).lower()
        sib = str(step.get("hash", "")).strip().lower()
        if pos not in ("left", "right") or len(sib) != 64:
            raise ValueError("Each proof step requires position ('left'|'right') and 64-hex hash")
        curr = _parent_hash(sib, curr) if pos == "left" else _parent_hash(curr, sib)

    exp = expected_root.strip().lower()
    valid = hmac.compare_digest(curr, exp)
    return {
        "valid": valid,
        "verdict": "pass" if valid else "fail",
        "computed_root": curr,
        "expected_root": exp,
        "proof_depth": len(proof),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_hash_chain":
            result = build_hash_chain(args["events"], genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)))
        elif tool_name == "append_event":
            result = append_event(args["entries"], args["event"], genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)))
        elif tool_name == "verify_hash_chain":
            result = verify_hash_chain(
                args["entries"],
                genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)),
                expected_head_hash=args.get("expected_head_hash"),
                expected_merkle_root=args.get("expected_merkle_root"),
            )
        elif tool_name == "build_merkle_proof":
            result = build_merkle_proof(args["entries"], int(args["index"]))
        elif tool_name == "verify_merkle_proof":
            result = verify_merkle_proof(args["leaf_hash"], args["proof"], args["expected_root"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Audit log hash-chain & Merkle verifier")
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
