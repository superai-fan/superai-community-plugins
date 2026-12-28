#!/usr/bin/env python3
"""Cross-OS Build Artifact & Lock-Contention (pure Python 3.12 stdlib).

Offline analyzer for parallel build jobs detecting write-write/read-write races,
case-insensitive artifact clashes, shared lock contention, and safe waves.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from typing import Any

PLUGIN_ID = "superai-win-file-lock-qa"

BS = chr(92)
MNT_RE = re.compile(r"^/mnt/[A-Za-z](?:/|$)")
WIN_DRIVE_RE = re.compile(r"^[A-Za-z][:]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_build_races",
        "description": (
            "Audit parallel build jobs for overlapping write targets, read-write "
            "races, case-insensitive collisions, and nested directory races."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "detect_lock_contention",
        "description": (
            "Identify shared lockfiles across parallel jobs and flag lockfiles "
            "placed on /mnt cross-FS mounts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "plan_safe_waves",
        "description": (
            "Partition jobs into safe parallel execution waves avoiding shared "
            "writes, read-write hazards, and lock contention."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "summarize_artifact_owners",
        "description": (
            "Return an inverted map from normalized artifact path to writing jobs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                },
            },
            "required": ["jobs"],
        },
    },
]


def _norm(raw: str) -> str:
    text = raw.replace(BS, "/").strip()
    if not text:
        return ""
    if WIN_DRIVE_RE.match(text):
        return text.rstrip("/")
    return posixpath.normpath(text)


def _is_cross_fs(path: str) -> bool:
    return bool(MNT_RE.match(path) or WIN_DRIVE_RE.match(path))


def _paths_overlap(a: str, b: str) -> tuple[bool, str]:
    al = a.lower()
    bl = b.lower()
    if a == b:
        return True, "exact"
    if al == bl:
        return True, "case_collision"
    if al.startswith(bl.rstrip("/") + "/") or bl.startswith(al.rstrip("/") + "/"):
        return True, "nested_dir"
    return False, "none"


def _normalize_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list of objects")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(jobs):
        if not isinstance(raw, dict):
            raise ValueError(f"Job at index {idx} must be an object")
        name = str(raw.get("name", f"job-{idx}")).strip() or f"job-{idx}"
        out.append({
            "name": name,
            "reads": [_norm(str(p)) for p in (raw.get("reads") or []) if str(p).strip()],
            "writes": [_norm(str(p)) for p in (raw.get("writes") or []) if str(p).strip()],
            "locks": [_norm(str(p)) for p in (raw.get("locks") or []) if str(p).strip()],
            "depends_on": [str(d).strip() for d in (raw.get("depends_on") or []) if str(d).strip()],
        })
    return out


def _reachable_deps(jobs: list[dict[str, Any]]) -> dict[str, set[str]]:
    direct = {j["name"]: set(j["depends_on"]) for j in jobs}
    reach: dict[str, set[str]] = {}
    for name in direct:
        seen: set[str] = set()
        stack = list(direct[name])
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(direct.get(cur, ()))
        reach[name] = seen
    return reach


def _are_ordered(a: str, b: str, reach: dict[str, set[str]]) -> bool:
    return b in reach.get(a, set()) or a in reach.get(b, set())


def audit_build_races(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect write-write, read-write, and case-collision races."""
    norm = _normalize_jobs(jobs)
    reach = _reachable_deps(norm)
    findings: list[dict[str, Any]] = []

    for i in range(len(norm)):
        ja = norm[i]
        for j in range(i + 1, len(norm)):
            jb = norm[j]
            if _are_ordered(ja["name"], jb["name"], reach):
                continue

            for wa in ja["writes"]:
                for wb in jb["writes"]:
                    overlaps, kind = _paths_overlap(wa, wb)
                    if overlaps:
                        code = (
                            "CASE_COLLISION_WRITE_RACE"
                            if kind == "case_collision"
                            else ("NESTED_WRITE_RACE" if kind == "nested_dir" else "WRITE_WRITE_RACE")
                        )
                        findings.append({
                            "code": code,
                            "severity": "error",
                            "jobs": [ja["name"], jb["name"]],
                            "paths": [wa, wb],
                            "message": f"Concurrent write conflict ({kind}) between {ja['name']} and {jb['name']}.",
                        })

            for wa in ja["writes"]:
                for rb in jb["reads"]:
                    overlaps, _ = _paths_overlap(wa, rb)
                    if overlaps:
                        findings.append({
                            "code": "READ_WRITE_RACE",
                            "severity": "warning",
                            "jobs": [ja["name"], jb["name"]],
                            "paths": [wa, rb],
                            "message": f"Unordered read/write between {ja['name']} (write) and {jb['name']} (read).",
                        })

            for wb in jb["writes"]:
                for ra in ja["reads"]:
                    overlaps, _ = _paths_overlap(wb, ra)
                    if overlaps:
                        findings.append({
                            "code": "READ_WRITE_RACE",
                            "severity": "warning",
                            "jobs": [jb["name"], ja["name"]],
                            "paths": [wb, ra],
                            "message": f"Unordered read/write between {jb['name']} (write) and {ja['name']} (read).",
                        })

    return {
        "job_count": len(norm),
        "safe": not any(f["severity"] == "error" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def detect_lock_contention(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify shared lockfiles across unordered jobs and /mnt locking risks."""
    norm = _normalize_jobs(jobs)
    reach = _reachable_deps(norm)
    findings: list[dict[str, Any]] = []
    lock_owners: dict[str, list[str]] = {}

    for job in norm:
        for lk in job["locks"]:
            key = lk.lower()
            lock_owners.setdefault(key, []).append(job["name"])
            if _is_cross_fs(lk):
                findings.append({
                    "code": "CROSS_FS_LOCKFILE_RISK",
                    "severity": "warning",
                    "lockfile": lk,
                    "job": job["name"],
                    "message": f"Lockfile {lk!r} on /mnt DrvFs has unreliable cross-OS semantics.",
                })

    for key, owners in sorted(lock_owners.items()):
        uniq = sorted(set(owners))
        if len(uniq) < 2:
            continue
        for i in range(len(uniq)):
            for j in range(i + 1, len(uniq)):
                if not _are_ordered(uniq[i], uniq[j], reach):
                    findings.append({
                        "code": "SHARED_LOCK_CONTENTION",
                        "severity": "warning",
                        "lockfile": key,
                        "jobs": [uniq[i], uniq[j]],
                        "message": f"Concurrent jobs {uniq[i]} and {uniq[j]} contend on lock {key!r}.",
                    })

    return {
        "lock_count": len(lock_owners),
        "finding_count": len(findings),
        "findings": findings,
    }


def _jobs_conflict(ja: dict[str, Any], jb: dict[str, Any]) -> bool:
    for wa in ja["writes"]:
        for wb in jb["writes"]:
            if _paths_overlap(wa, wb)[0]:
                return True
        for rb in jb["reads"]:
            if _paths_overlap(wa, rb)[0]:
                return True
    for wb in jb["writes"]:
        for ra in ja["reads"]:
            if _paths_overlap(wb, ra)[0]:
                return True
    locks_a = {lk.lower() for lk in ja["locks"]}
    locks_b = {lk.lower() for lk in jb["locks"]}
    return bool(locks_a & locks_b)


def plan_safe_waves(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Partition jobs into conflict-free parallel execution waves."""
    norm = _normalize_jobs(jobs)
    by_name = {j["name"]: j for j in norm}
    remaining = [j["name"] for j in norm]
    completed: set[str] = set()
    waves: list[list[str]] = []

    while remaining:
        ready = [name for name in remaining if all(d in completed for d in by_name[name]["depends_on"] if d in by_name)]
        if not ready:
            raise ValueError("Dependency cycle detected among build jobs")
        wave: list[str] = []
        for candidate in sorted(ready):
            cand_job = by_name[candidate]
            if any(_jobs_conflict(cand_job, by_name[other]) for other in wave):
                continue
            wave.append(candidate)
        waves.append(wave)
        completed.update(wave)
        remaining = [name for name in remaining if name not in completed]

    return {
        "job_count": len(norm),
        "wave_count": len(waves),
        "waves": waves,
    }


def summarize_artifact_owners(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Map each normalized artifact path to its writing jobs."""
    norm = _normalize_jobs(jobs)
    owners: dict[str, list[str]] = {}
    for job in norm:
        for w in job["writes"]:
            owners.setdefault(w, []).append(job["name"])

    shared = {k: sorted(set(v)) for k, v in sorted(owners.items()) if len(set(v)) > 1}
    return {
        "artifact_count": len(owners),
        "shared_artifact_count": len(shared),
        "owners": {k: sorted(set(v)) for k, v in sorted(owners.items())},
        "shared_artifacts": shared,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the file-lock QA tool."""
    args = arguments or {}
    if name == "audit_build_races":
        return audit_build_races(jobs=args["jobs"])
    if name == "detect_lock_contention":
        return detect_lock_contention(jobs=args["jobs"])
    if name == "plan_safe_waves":
        return plan_safe_waves(jobs=args["jobs"])
    if name == "summarize_artifact_owners":
        return summarize_artifact_owners(jobs=args["jobs"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Build Artifact & Lock-Contention")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
