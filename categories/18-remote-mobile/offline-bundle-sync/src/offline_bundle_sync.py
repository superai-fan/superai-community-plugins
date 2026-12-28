"""Air-Gapped Delta Bundle Sync Kit - stdlib only.

Builds canonical SHA-256 tree manifests, computes delta sync plans with 3-way
conflict detection, verifies bundle checksums safely with path-traversal checks,
and estimates transfer times across constrained and air-gapped media profiles.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import pathlib
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-offline-bundle-sync"
MANIFEST_VERSION = "1.0"
DEFAULT_MAX_FILES = 5000
DEFAULT_MAX_DEPTH = 12
HASH_CHUNK_BYTES = 65536

LINK_PROFILES: dict[str, dict[str, Any]] = {
    "qr_chunk_stream": {
        "label": "Animated QR Chunk Stream",
        "bandwidth_mbps": 0.08,
        "overhead_pct": 32.0,
        "chunk_bytes": 1024,
        "retry_factor": 1.15,
        "media_handling_sec": 30,
    },
    "narrowband_radio": {
        "label": "Narrowband Packet Radio",
        "bandwidth_mbps": 0.256,
        "overhead_pct": 22.0,
        "chunk_bytes": 4096,
        "retry_factor": 1.12,
        "media_handling_sec": 10,
    },
    "satcom_low": {
        "label": "Low-Rate Satellite Link",
        "bandwidth_mbps": 2.0,
        "overhead_pct": 16.0,
        "chunk_bytes": 65536,
        "retry_factor": 1.08,
        "media_handling_sec": 5,
    },
    "lan_100m": {
        "label": "Fast Ethernet 100 Mbps",
        "bandwidth_mbps": 100.0,
        "overhead_pct": 8.0,
        "chunk_bytes": 1048576,
        "retry_factor": 1.01,
        "media_handling_sec": 1,
    },
    "lan_1g": {
        "label": "Gigabit Ethernet 1 Gbps",
        "bandwidth_mbps": 1000.0,
        "overhead_pct": 6.0,
        "chunk_bytes": 4194304,
        "retry_factor": 1.01,
        "media_handling_sec": 1,
    },
    "usb2_flash": {
        "label": "USB 2.0 Flash Sneakernet",
        "bandwidth_mbps": 160.0,
        "overhead_pct": 10.0,
        "chunk_bytes": 4194304,
        "retry_factor": 1.02,
        "media_handling_sec": 180,
    },
    "sneakernet_usb3": {
        "label": "USB 3.2 Encrypted SSD Sneakernet",
        "bandwidth_mbps": 2400.0,
        "overhead_pct": 8.0,
        "chunk_bytes": 16777216,
        "retry_factor": 1.01,
        "media_handling_sec": 180,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_tree_manifest",
        "description": "Build a deterministic canonical SHA-256 manifest from a local directory or virtual file entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root_dir": {"type": "string", "description": "Directory path to scan (mutually exclusive with virtual_files)."},
                "virtual_files": {"type": "array", "description": "List of {path, content|sha256, size} objects for stateless runs."},
                "include_globs": {"type": "array", "items": {"type": "string"}, "description": "Optional include glob patterns."},
                "exclude_globs": {"type": "array", "items": {"type": "string"}, "description": "Optional exclude glob patterns."},
                "max_depth": {"type": "integer", "description": "Maximum directory recursion depth (default 12)."},
                "max_files": {"type": "integer", "description": "Maximum number of indexed files (default 5000)."},
                "bundle_id": {"type": "string", "description": "Optional logical bundle identifier."},
            },
        },
    },
    {
        "name": "compute_delta_plan",
        "description": "Compute delta sync actions between source and target manifests with optional 3-way conflict detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_manifest": {"type": "object", "description": "Source SHA-256 manifest."},
                "target_manifest": {"type": "object", "description": "Target SHA-256 manifest."},
                "base_manifest": {"type": "object", "description": "Optional common ancestor manifest for 3-way conflict detection."},
                "delete_extraneous": {"type": "boolean", "description": "Plan deletes for files only on target (default true)."},
            },
            "required": ["source_manifest", "target_manifest"],
        },
    },
    {
        "name": "verify_bundle_checksums",
        "description": "Verify manifest root digest integrity and file checksums against a root directory or an in-memory map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object", "description": "Canonical manifest dictionary."},
                "root_dir": {"type": "string", "description": "Directory containing bundle files."},
                "content_map": {"type": "object", "description": "Optional mapping of relative path -> UTF-8 string content."},
                "digest_map": {"type": "object", "description": "Optional mapping of relative path -> {sha256, size}."},
                "strict": {"type": "boolean", "description": "Report unexpected extra files when scanning root_dir (default true)."},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "estimate_transfer_time",
        "description": "Estimate transfer duration, effective throughput, and chunk count across air-gapped/constrained links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_bytes": {"type": "integer", "description": "Payload size in bytes."},
                "profile": {"type": "string", "enum": list(LINK_PROFILES.keys()), "description": "Named transfer link profile."},
                "bandwidth_mbps": {"type": "number", "description": "Optional custom link bandwidth in Mbps."},
                "overhead_pct": {"type": "number", "description": "Optional protocol/encryption overhead percentage."},
                "chunk_bytes": {"type": "integer", "description": "Optional chunk size in bytes."},
                "retry_factor": {"type": "number", "description": "Optional retransmission multiplier (>= 1.0)."},
                "include_comparison": {"type": "boolean", "description": "Include comparative estimates across all profiles (default true)."},
            },
            "required": ["total_bytes"],
        },
    },
]


def _normalize_rel_path(raw_path: str) -> str:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Relative file path must be a non-empty string")
    if "\x00" in raw_path or "\n" in raw_path or "\r" in raw_path:
        raise ValueError(f"Unsafe control character in path: {raw_path!r}")
    normalized = raw_path.replace("\\", "/").strip()
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":" and normalized[0].isalpha()):
        raise ValueError(f"Absolute path not permitted in manifest: {raw_path}")
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError(f"Path traversal not permitted in manifest: {raw_path}")
    return "/".join(parts)


def _is_hex_sha256(value: str) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(ch in "0123456789abcdefABCDEF" for ch in value)


def _matches_globs(rel_path: str, includes: list[str] | None, excludes: list[str] | None) -> bool:
    if includes:
        if not any(fnmatch.fnmatch(rel_path, pat) for pat in includes):
            return False
    if excludes:
        if any(fnmatch.fnmatch(rel_path, pat) for pat in excludes):
            return False
    return True


def _sha256_file(path: pathlib.Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(HASH_CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest(), total


def _compute_root_digest(files: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for entry in sorted(files, key=lambda item: item["path"]):
        line = f"{entry['path']}\t{int(entry['size'])}\t{str(entry['sha256']).lower()}\n"
        digest.update(line.encode("utf-8"))
    return digest.hexdigest()


def _index_manifest(manifest: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(manifest, dict):
        raise ValueError(f"{label} must be a manifest object")
    raw_files = manifest.get("files")
    if not isinstance(raw_files, list):
        raise ValueError(f"{label}.files must be a list")
    indexed: dict[str, dict[str, Any]] = {}
    for item in raw_files:
        if not isinstance(item, dict):
            raise ValueError(f"{label}.files entries must be objects")
        rel = _normalize_rel_path(str(item.get("path", "")))
        sha = str(item.get("sha256", "")).lower()
        if not _is_hex_sha256(sha):
            raise ValueError(f"{label} entry '{rel}' has invalid sha256")
        size = item.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError(f"{label} entry '{rel}' has invalid size")
        if rel in indexed:
            raise ValueError(f"{label} contains duplicate path '{rel}'")
        indexed[rel] = {"path": rel, "size": size, "sha256": sha}
    return indexed


def build_tree_manifest(
    root_dir: str | None = None,
    virtual_files: list[dict[str, Any]] | None = None,
    include_globs: list[str] | None = None,
    exclude_globs: list[str] | None = None,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_files: int = DEFAULT_MAX_FILES,
    bundle_id: str | None = None,
) -> dict[str, Any]:
    """Build a deterministic canonical SHA-256 manifest from disk or virtual files."""
    if bool(root_dir) == (virtual_files is not None):
        raise ValueError("Provide exactly one of root_dir or virtual_files")

    depth_cap = max(0, min(32, int(max_depth)))
    file_cap = max(1, min(50000, int(max_files)))
    entries: list[dict[str, Any]] = []
    skipped_symlinks: list[str] = []

    if virtual_files is not None:
        if not isinstance(virtual_files, list):
            raise ValueError("virtual_files must be a list")
        seen: set[str] = set()
        for item in virtual_files:
            if not isinstance(item, dict):
                raise ValueError("Each virtual_files entry must be an object")
            rel = _normalize_rel_path(str(item.get("path", "")))
            if rel in seen:
                raise ValueError(f"Duplicate path in virtual_files: {rel}")
            seen.add(rel)
            if not _matches_globs(rel, include_globs, exclude_globs):
                continue
            if rel.count("/") > depth_cap:
                continue
            if "content" in item and item["content"] is not None:
                raw_bytes = str(item["content"]).encode("utf-8")
                sha = hashlib.sha256(raw_bytes).hexdigest()
                size = len(raw_bytes)
            else:
                sha = str(item.get("sha256", "")).lower()
                if not _is_hex_sha256(sha):
                    raise ValueError(f"virtual_files entry '{rel}' needs content or valid sha256")
                size = int(item.get("size", 0))
                if size < 0:
                    raise ValueError(f"virtual_files entry '{rel}' has negative size")
            entries.append({"path": rel, "size": size, "sha256": sha})
            if len(entries) > file_cap:
                raise ValueError(f"Manifest exceeds max_files limit ({file_cap})")
    else:
        root_path = pathlib.Path(str(root_dir)).resolve()
        if not root_path.exists() or not root_path.is_dir():
            raise ValueError("root_dir must be an existing directory")
        for current in sorted(root_path.rglob("*")):
            if current.is_symlink():
                skipped_symlinks.append(current.name)
                continue
            if not current.is_file():
                continue
            resolved = current.resolve()
            if not resolved.is_relative_to(root_path):
                skipped_symlinks.append(current.name)
                continue
            rel = resolved.relative_to(root_path).as_posix()
            if rel.count("/") > depth_cap:
                continue
            if not _matches_globs(rel, include_globs, exclude_globs):
                continue
            sha, size = _sha256_file(resolved)
            entries.append({"path": rel, "size": size, "sha256": sha})
            if len(entries) > file_cap:
                raise ValueError(f"Manifest exceeds max_files limit ({file_cap})")

    entries.sort(key=lambda item: item["path"])
    total_bytes = sum(e["size"] for e in entries)
    root_digest = _compute_root_digest(entries)
    return {
        "manifest_version": MANIFEST_VERSION,
        "bundle_id": str(bundle_id or f"bundle-{root_digest[:12]}").strip()[:64],
        "algorithm": "sha256",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "root_digest": root_digest,
        "skipped_symlinks": skipped_symlinks,
        "files": entries,
    }


def _same_entry(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return a["sha256"] == b["sha256"] and a["size"] == b["size"]


def compute_delta_plan(
    source_manifest: dict[str, Any],
    target_manifest: dict[str, Any],
    base_manifest: dict[str, Any] | None = None,
    delete_extraneous: bool = True,
) -> dict[str, Any]:
    """Compute a delta sync plan and optional 3-way conflict classifications."""
    src = _index_manifest(source_manifest, "source_manifest")
    tgt = _index_manifest(target_manifest, "target_manifest")
    base = _index_manifest(base_manifest, "base_manifest") if base_manifest is not None else None

    all_paths = sorted(set(src) | set(tgt) | (set(base) if base is not None else set()))
    actions: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    counts: dict[str, int] = {
        "add": 0,
        "update": 0,
        "delete": 0,
        "unchanged": 0,
        "convergent": 0,
        "conflict": 0,
    }
    transfer_bytes = 0
    skipped_bytes = 0

    for rel in all_paths:
        s = src.get(rel)
        t = tgt.get(rel)
        b = base.get(rel) if base is not None else None

        if base is None:
            if s is not None and t is None:
                counts["add"] += 1
                transfer_bytes += s["size"]
                actions.append({"path": rel, "op": "add", "size": s["size"], "source_sha256": s["sha256"], "target_sha256": None})
            elif s is not None and t is not None:
                if _same_entry(s, t):
                    counts["unchanged"] += 1
                    skipped_bytes += s["size"]
                else:
                    counts["update"] += 1
                    transfer_bytes += s["size"]
                    actions.append({"path": rel, "op": "update", "size": s["size"], "source_sha256": s["sha256"], "target_sha256": t["sha256"]})
            elif s is None and t is not None and delete_extraneous:
                counts["delete"] += 1
                actions.append({"path": rel, "op": "delete", "size": t["size"], "source_sha256": None, "target_sha256": t["sha256"]})
            continue

        # 3-way reconciliation
        src_changed = not _same_entry(b, s)
        tgt_changed = not _same_entry(b, t)

        if not src_changed and not tgt_changed:
            if s is not None:
                counts["unchanged"] += 1
                skipped_bytes += s["size"]
        elif src_changed and not tgt_changed:
            if s is not None and t is None:
                counts["add"] += 1
                transfer_bytes += s["size"]
                actions.append({"path": rel, "op": "add", "size": s["size"], "source_sha256": s["sha256"], "target_sha256": None})
            elif s is not None and t is not None:
                counts["update"] += 1
                transfer_bytes += s["size"]
                actions.append({"path": rel, "op": "update", "size": s["size"], "source_sha256": s["sha256"], "target_sha256": t["sha256"]})
            elif s is None and t is not None and delete_extraneous:
                counts["delete"] += 1
                actions.append({"path": rel, "op": "delete", "size": t["size"], "source_sha256": None, "target_sha256": t["sha256"]})
        elif not src_changed and tgt_changed:
            if t is not None:
                counts["unchanged"] += 1
                skipped_bytes += t["size"]
        else:
            if _same_entry(s, t):
                counts["convergent"] += 1
                if s is not None:
                    skipped_bytes += s["size"]
            else:
                if b is None and s is not None and t is not None:
                    ctype = "add_add_divergent"
                elif s is None and t is not None:
                    ctype = "delete_modify"
                elif s is not None and t is None:
                    ctype = "modify_delete"
                else:
                    ctype = "modify_modify"
                counts["conflict"] += 1
                conflicts.append(
                    {
                        "path": rel,
                        "conflict_type": ctype,
                        "base_sha256": b["sha256"] if b else None,
                        "source_sha256": s["sha256"] if s else None,
                        "target_sha256": t["sha256"] if t else None,
                    }
                )

    total_source_bytes = sum(entry["size"] for entry in src.values())
    savings_ratio = round(skipped_bytes / total_source_bytes, 4) if total_source_bytes > 0 else 0.0
    return {
        "mode": "three_way" if base is not None else "two_way",
        "has_conflicts": len(conflicts) > 0,
        "counts": counts,
        "transfer_bytes": transfer_bytes,
        "skipped_bytes": skipped_bytes,
        "total_source_bytes": total_source_bytes,
        "savings_ratio": savings_ratio,
        "actions": actions,
        "conflicts": conflicts,
    }


def verify_bundle_checksums(
    manifest: dict[str, Any],
    root_dir: str | None = None,
    content_map: dict[str, str] | None = None,
    digest_map: dict[str, dict[str, Any]] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Verify canonical manifest root digest and actual file checksums safely."""
    indexed = _index_manifest(manifest, "manifest")
    expected_root = str(manifest.get("root_digest", "")).lower()
    computed_root = _compute_root_digest(list(indexed.values()))
    root_digest_ok = _is_hex_sha256(expected_root) and (expected_root == computed_root)

    missing: list[str] = []
    size_mismatches: list[dict[str, Any]] = []
    hash_mismatches: list[dict[str, Any]] = []
    extra_files: list[str] = []
    verified_count = 0

    modes_provided = sum(x is not None for x in (root_dir, content_map, digest_map))
    if modes_provided > 1:
        raise ValueError("Provide at most one of root_dir, content_map, or digest_map")

    if root_dir is not None:
        root_path = pathlib.Path(str(root_dir)).resolve()
        if not root_path.exists() or not root_path.is_dir():
            raise ValueError("root_dir must be an existing directory")
        disk_paths: set[str] = set()
        for current in root_path.rglob("*"):
            if current.is_symlink() or not current.is_file():
                continue
            resolved = current.resolve()
            if resolved.is_relative_to(root_path):
                disk_paths.add(resolved.relative_to(root_path).as_posix())
        for rel, entry in sorted(indexed.items()):
            candidate = (root_path / rel).resolve()
            if not candidate.is_relative_to(root_path) or not candidate.is_file():
                missing.append(rel)
                continue
            actual_sha, actual_size = _sha256_file(candidate)
            if actual_size != entry["size"]:
                size_mismatches.append({"path": rel, "expected": entry["size"], "actual": actual_size})
            elif actual_sha != entry["sha256"]:
                hash_mismatches.append({"path": rel, "expected": entry["sha256"], "actual": actual_sha})
            else:
                verified_count += 1
        if strict:
            extra_files = sorted(disk_paths - set(indexed.keys()))
    elif content_map is not None:
        norm_map = {_normalize_rel_path(k): str(v).encode("utf-8") for k, v in content_map.items()}
        for rel, entry in sorted(indexed.items()):
            if rel not in norm_map:
                missing.append(rel)
                continue
            raw_b = norm_map[rel]
            actual_sha = hashlib.sha256(raw_b).hexdigest()
            actual_size = len(raw_b)
            if actual_size != entry["size"]:
                size_mismatches.append({"path": rel, "expected": entry["size"], "actual": actual_size})
            elif actual_sha != entry["sha256"]:
                hash_mismatches.append({"path": rel, "expected": entry["sha256"], "actual": actual_sha})
            else:
                verified_count += 1
        if strict:
            extra_files = sorted(set(norm_map.keys()) - set(indexed.keys()))
    elif digest_map is not None:
        norm_digests = {_normalize_rel_path(k): v for k, v in digest_map.items()}
        for rel, entry in sorted(indexed.items()):
            actual = norm_digests.get(rel)
            if not isinstance(actual, dict):
                missing.append(rel)
                continue
            actual_size = int(actual.get("size", -1))
            actual_sha = str(actual.get("sha256", "")).lower()
            if actual_size != entry["size"]:
                size_mismatches.append({"path": rel, "expected": entry["size"], "actual": actual_size})
            elif actual_sha != entry["sha256"]:
                hash_mismatches.append({"path": rel, "expected": entry["sha256"], "actual": actual_sha})
            else:
                verified_count += 1
        if strict:
            extra_files = sorted(set(norm_digests.keys()) - set(indexed.keys()))

    ok = (
        root_digest_ok
        and not missing
        and not size_mismatches
        and not hash_mismatches
        and (not extra_files if strict else True)
    )
    return {
        "valid": ok,
        "root_digest_ok": root_digest_ok,
        "expected_root_digest": expected_root,
        "computed_root_digest": computed_root,
        "checked_files": len(indexed) if modes_provided == 1 else 0,
        "verified_files": verified_count,
        "missing": missing,
        "size_mismatches": size_mismatches,
        "hash_mismatches": hash_mismatches,
        "extra_files": extra_files,
    }


def _format_duration(seconds: float) -> str:
    sec = max(0, int(math.ceil(seconds)))
    hours, rem = divmod(sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _calc_link_estimate(
    total_bytes: int,
    label: str,
    bandwidth_mbps: float,
    overhead_pct: float,
    chunk_bytes: int,
    retry_factor: float,
    media_handling_sec: int,
) -> dict[str, Any]:
    bw_bps = bandwidth_mbps * 1_000_000.0
    effective_bytes = total_bytes * (1.0 + overhead_pct / 100.0) * retry_factor
    wire_bits = effective_bytes * 8.0
    wire_seconds = wire_bits / bw_bps if bw_bps > 0 else 0.0
    total_seconds = wire_seconds + media_handling_sec
    chunk_count = int(math.ceil(total_bytes / chunk_bytes)) if total_bytes > 0 else 0
    effective_mbps = (total_bytes * 8.0 / wire_seconds / 1_000_000.0) if wire_seconds > 0 else 0.0
    return {
        "label": label,
        "bandwidth_mbps": bandwidth_mbps,
        "overhead_pct": overhead_pct,
        "retry_factor": retry_factor,
        "media_handling_sec": media_handling_sec,
        "chunk_bytes": chunk_bytes,
        "chunk_count": chunk_count,
        "effective_bytes": int(math.ceil(effective_bytes)),
        "effective_mbps": round(effective_mbps, 4),
        "wire_seconds": round(wire_seconds, 2),
        "total_seconds": round(total_seconds, 2),
        "formatted_duration": _format_duration(total_seconds),
    }


def estimate_transfer_time(
    total_bytes: int,
    profile: str = "satcom_low",
    bandwidth_mbps: float | None = None,
    overhead_pct: float | None = None,
    chunk_bytes: int | None = None,
    retry_factor: float | None = None,
    include_comparison: bool = True,
) -> dict[str, Any]:
    """Estimate air-gapped or constrained-link transfer time for a bundle size."""
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes < 0:
        raise ValueError("total_bytes must be a non-negative integer")

    if profile not in LINK_PROFILES:
        raise ValueError(f"Unsupported profile '{profile}' (expected one of {', '.join(LINK_PROFILES)})")
    base_cfg = LINK_PROFILES[profile]

    eff_bw = float(base_cfg["bandwidth_mbps"] if bandwidth_mbps is None else bandwidth_mbps)
    eff_ov = float(base_cfg["overhead_pct"] if overhead_pct is None else overhead_pct)
    eff_chunk = int(base_cfg["chunk_bytes"] if chunk_bytes is None else chunk_bytes)
    eff_retry = float(base_cfg["retry_factor"] if retry_factor is None else retry_factor)

    if eff_bw <= 0 or not math.isfinite(eff_bw):
        raise ValueError("bandwidth_mbps must be positive and finite")
    if eff_ov < 0 or eff_ov > 200:
        raise ValueError("overhead_pct must be between 0 and 200")
    if eff_chunk < 64:
        raise ValueError("chunk_bytes must be >= 64")
    if eff_retry < 1.0 or eff_retry > 5.0:
        raise ValueError("retry_factor must be between 1.0 and 5.0")

    primary = _calc_link_estimate(
        total_bytes=total_bytes,
        label=base_cfg["label"],
        bandwidth_mbps=eff_bw,
        overhead_pct=eff_ov,
        chunk_bytes=eff_chunk,
        retry_factor=eff_retry,
        media_handling_sec=int(base_cfg["media_handling_sec"]),
    )

    result: dict[str, Any] = {
        "total_bytes": total_bytes,
        "selected_profile": profile,
        "estimate": primary,
    }
    if include_comparison:
        comparison: dict[str, dict[str, Any]] = {}
        for key, cfg in LINK_PROFILES.items():
            comparison[key] = _calc_link_estimate(
                total_bytes=total_bytes,
                label=cfg["label"],
                bandwidth_mbps=float(cfg["bandwidth_mbps"]),
                overhead_pct=float(cfg["overhead_pct"]),
                chunk_bytes=int(cfg["chunk_bytes"]),
                retry_factor=float(cfg["retry_factor"]),
                media_handling_sec=int(cfg["media_handling_sec"]),
            )
        result["comparison"] = comparison
    return result


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "build_tree_manifest":
        return build_tree_manifest(
            root_dir=args.get("root_dir"),
            virtual_files=args.get("virtual_files"),
            include_globs=args.get("include_globs"),
            exclude_globs=args.get("exclude_globs"),
            max_depth=args.get("max_depth", DEFAULT_MAX_DEPTH),
            max_files=args.get("max_files", DEFAULT_MAX_FILES),
            bundle_id=args.get("bundle_id"),
        )
    if name == "compute_delta_plan":
        return compute_delta_plan(
            source_manifest=args["source_manifest"],
            target_manifest=args["target_manifest"],
            base_manifest=args.get("base_manifest"),
            delete_extraneous=args.get("delete_extraneous", True),
        )
    if name == "verify_bundle_checksums":
        return verify_bundle_checksums(
            manifest=args["manifest"],
            root_dir=args.get("root_dir"),
            content_map=args.get("content_map"),
            digest_map=args.get("digest_map"),
            strict=args.get("strict", True),
        )
    if name == "estimate_transfer_time":
        return estimate_transfer_time(
            total_bytes=args["total_bytes"],
            profile=args.get("profile", "satcom_low"),
            bandwidth_mbps=args.get("bandwidth_mbps"),
            overhead_pct=args.get("overhead_pct"),
            chunk_bytes=args.get("chunk_bytes"),
            retry_factor=args.get("retry_factor"),
            include_comparison=args.get("include_comparison", True),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Air-Gapped Delta Bundle Sync Kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
