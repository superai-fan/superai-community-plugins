"""Pure-Python 3.12 stdlib memory bundle packager with SHA-256 manifest and 3-way merge."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time
from typing import Any

PLUGIN_ID = "superai-memory-sync-pack"
SCHEMA_VERSION = "1.0"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sync_export_bundle",
        "description": "Create a portable memory sync bundle with SHA-256 integrity manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "device_id": {"type": "string", "default": "default-device"},
                "bundle_id": {"type": "string"},
                "created_at": {"type": "number"},
                "output_path": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "sync_verify_import",
        "description": "Verify SHA-256 manifest integrity of a memory bundle from dict or file path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle": {"type": "object"},
                "bundle_path": {"type": "string"},
            },
        },
    },
    {
        "name": "sync_merge_three_way",
        "description": "Deterministically 3-way merge base, local, and remote memory bundles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "local": {"type": "object"},
                "remote": {"type": "object"},
                "strategy": {
                    "type": "string",
                    "enum": ["lww", "prefer_local", "prefer_remote", "manual"],
                    "default": "lww",
                },
                "device_id": {"type": "string", "default": "merged"},
                "verify_inputs": {"type": "boolean", "default": True},
            },
            "required": ["local", "remote"],
        },
    },
]


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize_item(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("each item must be an object")
    item_id = str(raw.get("id") or "").strip()
    if not item_id:
        raise ValueError("each item must have a non-empty id")
    normalized = dict(raw)
    normalized["id"] = item_id
    normalized["updated_at"] = float(raw.get("updated_at", 0.0))
    normalized["deleted"] = bool(raw.get("deleted", False))
    return normalized


def _item_digest(item: dict[str, Any]) -> str:
    return _sha256_text(_canonical_json(item))


def _build_bundle(
    items: list[dict[str, Any]],
    device_id: str,
    bundle_id: str | None = None,
    created_at: float | None = None,
) -> dict[str, Any]:
    item_map: dict[str, dict[str, Any]] = {}
    for raw in items:
        norm = _normalize_item(raw)
        item_map[norm["id"]] = norm
    ordered = [item_map[k] for k in sorted(item_map.keys())]
    item_hashes = {item["id"]: _item_digest(item) for item in ordered}
    payload_sha = _sha256_text(_canonical_json(ordered))
    ts = float(created_at) if created_at is not None else time.time()
    bid = bundle_id.strip() if isinstance(bundle_id, str) and bundle_id.strip() else f"bnd_{payload_sha[:12]}"
    return {
        "schema_version": SCHEMA_VERSION,
        "bundle_id": bid,
        "device_id": device_id.strip() or "default-device",
        "created_at": ts,
        "items": ordered,
        "manifest": {
            "algorithm": "sha256",
            "item_count": len(ordered),
            "item_hashes": item_hashes,
            "bundle_sha256": payload_sha,
        },
    }


def _verify_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(bundle, dict):
        return {"valid": False, "errors": ["bundle must be an object"]}
    errors: list[str] = []
    manifest = bundle.get("manifest")
    items = bundle.get("items")
    if not isinstance(manifest, dict) or not isinstance(items, list):
        return {"valid": False, "errors": ["missing manifest or items list"]}
    if manifest.get("algorithm") != "sha256":
        errors.append(f"unsupported algorithm: {manifest.get('algorithm')}")
    if manifest.get("item_count") != len(items):
        errors.append(f"item_count mismatch: manifest={manifest.get('item_count')} actual={len(items)}")

    expected_hashes = manifest.get("item_hashes")
    if not isinstance(expected_hashes, dict):
        errors.append("manifest.item_hashes must be an object")
        expected_hashes = {}

    actual_ids: set[str] = set()
    normalized_items: list[dict[str, Any]] = []
    for raw in items:
        try:
            item = _normalize_item(raw)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        iid = item["id"]
        if iid in actual_ids:
            errors.append(f"duplicate item id: {iid}")
        actual_ids.add(iid)
        normalized_items.append(item)
        actual_h = _item_digest(item)
        exp_h = expected_hashes.get(iid)
        if exp_h is None:
            errors.append(f"missing manifest hash for item: {iid}")
        elif exp_h != actual_h:
            errors.append(f"hash mismatch for item: {iid}")

    for extra_id in sorted(set(expected_hashes.keys()) - actual_ids):
        errors.append(f"manifest lists missing item: {extra_id}")

    actual_bundle_sha = _sha256_text(_canonical_json(items))
    if manifest.get("bundle_sha256") != actual_bundle_sha:
        errors.append("bundle_sha256 mismatch")

    return {
        "valid": len(errors) == 0,
        "bundle_id": bundle.get("bundle_id"),
        "device_id": bundle.get("device_id"),
        "item_count": len(normalized_items),
        "errors": errors,
        "items": normalized_items if not errors else [],
    }


def _sync_export_bundle(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list):
        raise ValueError("items must be a list of objects")
    bundle = _build_bundle(
        items=items,
        device_id=str(args.get("device_id") or "default-device"),
        bundle_id=args.get("bundle_id"),
        created_at=args.get("created_at"),
    )
    out_path = args.get("output_path")
    if out_path:
        dest = Path(str(out_path))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"bundle": bundle, "written_to": str(dest)}
    return {"bundle": bundle}


def _sync_verify_import(args: dict[str, Any]) -> dict[str, Any]:
    bundle = args.get("bundle")
    bundle_path = args.get("bundle_path")
    if bundle is None and bundle_path:
        path = Path(str(bundle_path))
        if not path.exists():
            raise ValueError(f"bundle file not found: {path}")
        bundle = json.loads(path.read_text(encoding="utf-8"))
    if bundle is None:
        raise ValueError("provide either bundle or bundle_path")
    return _verify_bundle(bundle)


def _content_signature(item: dict[str, Any] | None) -> str | None:
    if item is None:
        return None
    if item.get("deleted"):
        return "__DELETED__"
    core = {k: v for k, v in item.items() if k not in ("updated_at", "device_id")}
    return _sha256_text(_canonical_json(core))


def _resolve_conflict(
    local_item: dict[str, Any],
    remote_item: dict[str, Any],
    strategy: str,
    local_dev: str,
    remote_dev: str,
) -> tuple[dict[str, Any], str]:
    if strategy == "prefer_local":
        return local_item, "prefer_local"
    if strategy == "prefer_remote":
        return remote_item, "prefer_remote"
    l_ts = float(local_item.get("updated_at", 0.0))
    r_ts = float(remote_item.get("updated_at", 0.0))
    if l_ts > r_ts:
        return local_item, "lww_local"
    if r_ts > l_ts:
        return remote_item, "lww_remote"
    l_key = (local_dev, _item_digest(local_item))
    r_key = (remote_dev, _item_digest(remote_item))
    if l_key >= r_key:
        return local_item, "tie_break_local"
    return remote_item, "tie_break_remote"


def _sync_merge_three_way(args: dict[str, Any]) -> dict[str, Any]:
    base = args.get("base") or _build_bundle([], "base")
    local = args.get("local")
    remote = args.get("remote")
    strategy = str(args.get("strategy") or "lww")
    if strategy not in ("lww", "prefer_local", "prefer_remote", "manual"):
        raise ValueError(f"invalid strategy: {strategy}")
    verify_inputs = bool(args.get("verify_inputs", True))
    if not isinstance(local, dict) or not isinstance(remote, dict):
        raise ValueError("local and remote bundles must be objects")

    if verify_inputs:
        for label, bnd in (("base", base), ("local", local), ("remote", remote)):
            check = _verify_bundle(bnd)
            if not check["valid"]:
                raise ValueError(f"{label} bundle failed integrity check: {'; '.join(check['errors'])}")

    b_map = {it["id"]: _normalize_item(it) for it in base.get("items", [])}
    l_map = {it["id"]: _normalize_item(it) for it in local.get("items", [])}
    r_map = {it["id"]: _normalize_item(it) for it in remote.get("items", [])}
    l_dev = str(local.get("device_id") or "local")
    r_dev = str(remote.get("device_id") or "remote")

    merged_items: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    stats = {"unchanged": 0, "auto_local": 0, "auto_remote": 0, "converged": 0, "conflicts": 0}

    for iid in sorted(set(b_map) | set(l_map) | set(r_map)):
        bi, li, ri = b_map.get(iid), l_map.get(iid), r_map.get(iid)
        bs, ls, rs = _content_signature(bi), _content_signature(li), _content_signature(ri)
        if ls == rs:
            chosen = li if li is not None else ri
            if chosen is not None:
                merged_items.append(chosen)
            if ls == bs:
                stats["unchanged"] += 1
            else:
                stats["converged"] += 1
        elif ls == bs:
            if ri is not None:
                merged_items.append(ri)
            stats["auto_remote"] += 1
        elif rs == bs:
            if li is not None:
                merged_items.append(li)
            stats["auto_local"] += 1
        else:
            stats["conflicts"] += 1
            local_cand = li if li is not None else {"id": iid, "deleted": True, "updated_at": 0.0}
            remote_cand = ri if ri is not None else {"id": iid, "deleted": True, "updated_at": 0.0}
            if strategy == "manual":
                conflicts.append({"id": iid, "base": bi, "local": local_cand, "remote": remote_cand, "resolution": "unresolved"})
            else:
                winner, reason = _resolve_conflict(local_cand, remote_cand, strategy, l_dev, r_dev)
                merged_items.append(winner)
                conflicts.append({"id": iid, "local": local_cand, "remote": remote_cand, "resolution": reason, "winner": winner})

    merged_bundle = _build_bundle(
        items=merged_items,
        device_id=str(args.get("device_id") or "merged"),
    )
    return {
        "strategy": strategy,
        "stats": stats,
        "conflicts": conflicts,
        "merged_bundle": merged_bundle,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    if arguments is not None and not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    handlers = {
        "sync_export_bundle": _sync_export_bundle,
        "sync_verify_import": _sync_verify_import,
        "sync_merge_three_way": _sync_merge_three_way,
    }
    fn = handlers.get(tool_name)
    if fn is None:
        return {"ok": False, "error": f"unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": fn(args)}
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Memory Sync Pack CLI.")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"invalid JSON args: {exc}"}, ensure_ascii=False))
        return 2

    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
