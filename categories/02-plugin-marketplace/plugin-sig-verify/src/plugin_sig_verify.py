"""Pure-stdlib offline plugin package SHA-256 tree-manifest and release-receipt verifier."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sig-verify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_tree_manifest",
        "description": "Build a canonical SHA-256 tree manifest from a mapping of relative paths to content.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "plugin_id": {"type": "string"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "verify_tree_manifest",
        "description": "Verify a tree manifest against a snapshot of files to detect tampering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "files": {"type": "object"},
            },
            "required": ["manifest", "files"],
        },
    },
    {
        "name": "diff_tree_manifests",
        "description": "Compare old and new tree manifests for added, removed, modified files, and byte delta.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_manifest": {"type": "object"},
                "new_manifest": {"type": "object"},
            },
            "required": ["old_manifest", "new_manifest"],
        },
    },
    {
        "name": "issue_release_receipt",
        "description": "Generate a deterministic SHA-256 sealed release receipt for a tree manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_id": {"type": "string"},
                "version": {"type": "string"},
                "manifest": {"type": "object"},
                "released_at": {"type": "string"},
            },
            "required": ["plugin_id", "version", "manifest"],
        },
    },
    {
        "name": "verify_release_receipt",
        "description": "Verify a release receipt's SHA-256 seal against a tree manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "receipt": {"type": "object"},
                "manifest": {"type": "object"},
            },
            "required": ["receipt", "manifest"],
        },
    },
]


def _norm_relpath(raw: str) -> str:
    path = str(raw).replace("\\", "/").removeprefix("./").strip()
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError(f"Unsafe or invalid relative path: {raw!r}")
    return path


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compute_root_digest(entries: list[dict[str, Any]]) -> str:
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256-{_sha256_bytes(canonical)}"


def build_tree_manifest(files: dict[str, str], plugin_id: str = "plugin") -> dict[str, Any]:
    """Build a canonical SHA-256 tree manifest from relative paths."""
    if not isinstance(files, dict):
        raise ValueError("files must be an object mapping relative paths to contents")
    entries: list[dict[str, Any]] = []
    total_bytes = 0
    seen: set[str] = set()

    for raw_path, content in files.items():
        rel = _norm_relpath(raw_path)
        if rel in seen:
            raise ValueError(f"Duplicate normalized path: {rel!r}")
        seen.add(rel)
        data = str(content).encode("utf-8")
        sz = len(data)
        total_bytes += sz
        entries.append({
            "path": rel,
            "sha256": _sha256_bytes(data),
            "size_bytes": sz,
        })

    entries.sort(key=lambda e: e["path"])
    root_digest = _compute_root_digest(entries)
    return {
        "schema_version": 1,
        "plugin_id": str(plugin_id),
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "root_digest": root_digest,
        "entries": entries,
    }


def verify_tree_manifest(manifest: dict[str, Any], files: dict[str, str]) -> dict[str, Any]:
    """Verify a tree manifest against a snapshot of files."""
    if not isinstance(manifest, dict) or not isinstance(manifest.get("entries"), list):
        raise ValueError("manifest must be an object with 'entries' list")
    if not isinstance(files, dict):
        raise ValueError("files must be an object mapping relative paths to contents")

    expected_map = {str(e["path"]): e for e in manifest["entries"]}
    actual_map: dict[str, dict[str, Any]] = {}
    for raw_path, content in files.items():
        rel = _norm_relpath(raw_path)
        data = str(content).encode("utf-8")
        actual_map[rel] = {"path": rel, "sha256": _sha256_bytes(data), "size_bytes": len(data)}

    missing = sorted(set(expected_map) - set(actual_map))
    extra = sorted(set(actual_map) - set(expected_map))
    modified: list[dict[str, str]] = []
    verified: list[str] = []

    for path in sorted(set(expected_map) & set(actual_map)):
        exp_h = str(expected_map[path].get("sha256", ""))
        act_h = actual_map[path]["sha256"]
        if exp_h == act_h:
            verified.append(path)
        else:
            modified.append({"path": path, "expected": exp_h, "actual": act_h})

    recomputed_root = _compute_root_digest(sorted(actual_map.values(), key=lambda e: e["path"]))
    root_match = recomputed_root == str(manifest.get("root_digest", ""))
    valid = not missing and not extra and not modified and root_match

    return {
        "valid": valid,
        "root_digest_match": root_match,
        "expected_root": str(manifest.get("root_digest", "")),
        "actual_root": recomputed_root,
        "verified_count": len(verified),
        "modified": modified,
        "missing": missing,
        "extra": extra,
    }


def diff_tree_manifests(old_manifest: dict[str, Any], new_manifest: dict[str, Any]) -> dict[str, Any]:
    """Compare two tree manifests."""
    if not isinstance(old_manifest, dict) or not isinstance(new_manifest, dict):
        raise ValueError("Both manifests must be objects")
    old_map = {str(e["path"]): e for e in (old_manifest.get("entries") or [])}
    new_map = {str(e["path"]): e for e in (new_manifest.get("entries") or [])}

    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))
    modified = [
        p for p in sorted(set(old_map) & set(new_map))
        if old_map[p].get("sha256") != new_map[p].get("sha256")
    ]
    unchanged = [
        p for p in sorted(set(old_map) & set(new_map))
        if old_map[p].get("sha256") == new_map[p].get("sha256")
    ]
    old_bytes = sum(int(e.get("size_bytes", 0)) for e in old_map.values())
    new_bytes = sum(int(e.get("size_bytes", 0)) for e in new_map.values())

    return {
        "has_changes": bool(added or removed or modified),
        "added": added,
        "removed": removed,
        "modified": modified,
        "unchanged_count": len(unchanged),
        "byte_delta": new_bytes - old_bytes,
    }


def _receipt_seal(body: dict[str, Any]) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256-{_sha256_bytes(raw)}"


def issue_release_receipt(
    plugin_id: str,
    version: str,
    manifest: dict[str, Any],
    released_at: str = "2026-12-26",
) -> dict[str, Any]:
    """Issue a deterministic SHA-256 sealed release receipt."""
    if not isinstance(manifest, dict) or not manifest.get("root_digest"):
        raise ValueError("manifest must contain 'root_digest'")
    body = {
        "plugin_id": str(plugin_id).strip(),
        "version": str(version).strip(),
        "file_count": int(manifest.get("file_count", len(manifest.get("entries") or []))),
        "total_bytes": int(manifest.get("total_bytes", 0)),
        "root_digest": str(manifest["root_digest"]),
        "released_at": str(released_at).strip(),
    }
    seal = _receipt_seal(body)
    md = "\n".join([
        f"# Release Receipt: {body['plugin_id']} {body['version']}",
        "",
        f"- Root Digest: `{body['root_digest']}`",
        f"- Receipt Seal: `{seal}`",
        f"- Files: {body['file_count']} | Total Bytes: {body['total_bytes']} | Date: {body['released_at']}",
    ])
    return {"receipt": {**body, "seal": seal}, "markdown": md}


def verify_release_receipt(receipt: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    """Verify a release receipt seal and root digest against a tree manifest."""
    if not isinstance(receipt, dict) or not isinstance(manifest, dict):
        raise ValueError("receipt and manifest must be objects")
    given_seal = str(receipt.get("seal", ""))
    body = {k: v for k, v in receipt.items() if k != "seal"}
    expected_seal = _receipt_seal(body)
    seal_ok = given_seal == expected_seal
    root_ok = str(receipt.get("root_digest", "")) == str(manifest.get("root_digest", ""))
    errors: list[str] = []
    if not seal_ok:
        errors.append("Receipt seal mismatch (metadata may be tampered)")
    if not root_ok:
        errors.append("Receipt root_digest does not match manifest root_digest")
    return {
        "valid": seal_ok and root_ok,
        "seal_valid": seal_ok,
        "root_digest_match": root_ok,
        "errors": errors,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_tree_manifest":
            res = build_tree_manifest(args["files"], plugin_id=str(args.get("plugin_id", "plugin")))
        elif tool_name == "verify_tree_manifest":
            res = verify_tree_manifest(args["manifest"], args["files"])
        elif tool_name == "diff_tree_manifests":
            res = diff_tree_manifests(args["old_manifest"], args["new_manifest"])
        elif tool_name == "issue_release_receipt":
            res = issue_release_receipt(
                str(args["plugin_id"]),
                str(args["version"]),
                args["manifest"],
                released_at=str(args.get("released_at", "2026-12-26")),
            )
        elif tool_name == "verify_release_receipt":
            res = verify_release_receipt(args["receipt"], args["manifest"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin SHA-256 tree-manifest verifier")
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
