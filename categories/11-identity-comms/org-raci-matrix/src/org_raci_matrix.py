"""Pure-stdlib RACI responsibility matrix validator, balancer, differ, and exporter."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-org-raci-matrix"

VALID_LETTERS = frozenset({"R", "A", "C", "I"})
DEFAULT_WEIGHTS: dict[str, float] = {"A": 3.0, "R": 2.5, "C": 1.0, "I": 0.5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_matrix",
        "description": "Validate RACI invariants (exactly one A, >=1 R), orphans, unused roles, and overloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "string"}},
                "tasks": {"type": "array", "items": {"type": "object"}},
                "strict_single_responsible": {"type": "boolean"},
                "max_a_per_role": {"type": "integer"},
                "max_r_per_role": {"type": "integer"},
            },
            "required": ["roles", "tasks"],
        },
    },
    {
        "name": "analyze_workload",
        "description": "Compute weighted R/A/C/I workload per role, dispersion stats, bottlenecks, and SPOF tasks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "string"}},
                "tasks": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
            },
            "required": ["roles", "tasks"],
        },
    },
    {
        "name": "diff_matrices",
        "description": "Compare two RACI matrix revisions including accountability (A) ownership transfers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "object"},
                "target": {"type": "object"},
            },
            "required": ["base", "target"],
        },
    },
    {
        "name": "suggest_rebalancing",
        "description": "Generate concrete recommendations to fix RACI gaps and reduce overloaded roles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "string"}},
                "tasks": {"type": "array", "items": {"type": "object"}},
                "max_a_per_role": {"type": "integer"},
                "max_r_per_role": {"type": "integer"},
                "weights": {"type": "object"},
            },
            "required": ["roles", "tasks"],
        },
    },
    {
        "name": "export_matrix",
        "description": "Export a RACI matrix as a clean Markdown or CSV table with optional summary rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "string"}},
                "tasks": {"type": "array", "items": {"type": "object"}},
                "fmt": {"type": "string", "enum": ["markdown", "csv"]},
                "include_summary": {"type": "boolean"},
            },
            "required": ["roles", "tasks"],
        },
    },
]


def _normalize_roles(roles: list[str]) -> list[str]:
    if not isinstance(roles, list) or not roles:
        raise ValueError("roles must be a non-empty list of role names")
    clean: list[str] = []
    seen: set[str] = set()
    for role in roles:
        if not isinstance(role, str) or not role.strip():
            raise ValueError(f"Invalid role name: {role!r}")
        name = role.strip()
        if name in seen:
            raise ValueError(f"Duplicate role name: {name!r}")
        seen.add(name)
        clean.append(name)
    return clean


def _normalize_cell(raw_val: Any) -> tuple[str, list[str]]:
    if raw_val is None:
        return "", []
    text = str(raw_val).strip().upper()
    if not text or text == "-":
        return "", []
    invalid: list[str] = []
    letters: list[str] = []
    for ch in text:
        if ch in (",", "/", " ", "+"):
            continue
        if ch in VALID_LETTERS:
            if ch not in letters:
                letters.append(ch)
        else:
            invalid.append(ch)
    ordered = "".join(ch for ch in ("A", "R", "C", "I") if ch in letters)
    return ordered, invalid


def _normalize_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tasks, list):
        raise ValueError("tasks must be a list of task objects")
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, task in enumerate(tasks):
        if not isinstance(task, dict):
            raise ValueError(f"Task at index {idx} must be an object")
        name = str(task.get("name", task.get("id", f"Task-{idx + 1}"))).strip()
        tid = str(task.get("id", f"T{idx + 1}")).strip()
        if not tid or not name:
            raise ValueError(f"Task at index {idx} must have non-empty id and name")
        if tid in seen_ids:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen_ids.add(tid)
        weight_raw = task.get("weight", 1.0)
        try:
            weight = float(weight_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid weight for task {tid}: {weight_raw!r}") from exc
        if weight <= 0:
            raise ValueError(f"Task weight must be positive for {tid}")
        assignments = task.get("assignments", {})
        if not isinstance(assignments, dict):
            raise ValueError(f"assignments for task {tid} must be an object")
        out.append({
            "id": tid,
            "name": name,
            "category": str(task.get("category", "")).strip(),
            "weight": weight,
            "assignments": {str(k).strip(): v for k, v in assignments.items()},
        })
    return out


def _resolve_weights(weights: dict[str, float] | None) -> dict[str, float]:
    resolved = dict(DEFAULT_WEIGHTS)
    if weights is None:
        return resolved
    if not isinstance(weights, dict):
        raise ValueError("weights must be an object mapping R/A/C/I to numbers")
    for k, v in weights.items():
        key = str(k).strip().upper()
        if key not in VALID_LETTERS:
            raise ValueError(f"Invalid RACI weight key: {k!r}")
        num = float(v)
        if num < 0:
            raise ValueError(f"Weight for {key} cannot be negative")
        resolved[key] = num
    return resolved


def _make_issue(severity: str, code: str, message: str, task_id: str | None = None, role: str | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"severity": severity, "code": code, "message": message}
    if task_id is not None:
        item["task_id"] = task_id
    if role is not None:
        item["role"] = role
    return item


def validate_matrix(
    roles: list[str],
    tasks: list[dict[str, Any]],
    strict_single_responsible: bool = False,
    max_a_per_role: int = 3,
    max_r_per_role: int = 4,
) -> dict[str, Any]:
    """Validate RACI invariants, orphan tasks, unused roles, and role overload."""
    role_list = _normalize_roles(roles)
    task_list = _normalize_tasks(tasks)
    role_set = set(role_list)

    issues: list[dict[str, Any]] = []
    role_counts: dict[str, dict[str, int]] = {r: {"R": 0, "A": 0, "C": 0, "I": 0} for r in role_list}
    orphan_tasks: list[str] = []
    valid_tasks = 0

    for task in task_list:
        tid = task["id"]
        a_owners: list[str] = []
        r_owners: list[str] = []
        c_owners: list[str] = []
        i_owners: list[str] = []
        task_errors = False

        for role, raw_val in task["assignments"].items():
            if role not in role_set:
                issues.append(_make_issue("medium", "UNKNOWN_ROLE", f"Task '{tid}' references undeclared role '{role}'", task_id=tid, role=role))
                continue
            norm, invalid = _normalize_cell(raw_val)
            if invalid:
                issues.append(_make_issue("high", "INVALID_CODE", f"Invalid RACI character(s) {invalid} for '{role}' on '{tid}'", task_id=tid, role=role))
                task_errors = True
            for ch in norm:
                role_counts[role][ch] += 1
                if ch == "A":
                    a_owners.append(role)
                elif ch == "R":
                    r_owners.append(role)
                elif ch == "C":
                    c_owners.append(role)
                elif ch == "I":
                    i_owners.append(role)

        if not (a_owners or r_owners or c_owners or i_owners):
            orphan_tasks.append(tid)
            issues.append(_make_issue("critical", "ORPHAN_TASK", f"Task '{tid}' has no role assignments", task_id=tid))
            task_errors = True
        else:
            if len(a_owners) == 0:
                issues.append(_make_issue("critical", "MISSING_ACCOUNTABLE", f"Task '{tid}' has no Accountable (A) owner", task_id=tid))
                task_errors = True
            elif len(a_owners) > 1:
                issues.append(_make_issue("critical", "MULTIPLE_ACCOUNTABLE", f"Task '{tid}' has multiple A owners: {', '.join(a_owners)}", task_id=tid))
                task_errors = True
            if len(r_owners) == 0:
                issues.append(_make_issue("critical", "MISSING_RESPONSIBLE", f"Task '{tid}' has no Responsible (R) owner", task_id=tid))
                task_errors = True
            elif strict_single_responsible and len(r_owners) > 1:
                issues.append(_make_issue("medium", "MULTIPLE_RESPONSIBLE", f"Task '{tid}' has multiple R owners: {', '.join(r_owners)}", task_id=tid))
            if len(c_owners) + len(i_owners) == len(role_list) - len(set(a_owners) | set(r_owners)) and len(c_owners) >= 3:
                issues.append(_make_issue("low", "EXCESS_CONSULTATION", f"Task '{tid}' consults {len(c_owners)} roles; consider shifting some to I", task_id=tid))

        if not task_errors:
            valid_tasks += 1

    unused_roles: list[str] = []
    overloaded_roles: list[dict[str, Any]] = []
    for role in role_list:
        cnt = role_counts[role]
        if sum(cnt.values()) == 0:
            unused_roles.append(role)
            issues.append(_make_issue("low", "UNUSED_ROLE", f"Role '{role}' has no assignments in this matrix", role=role))
        if cnt["A"] > max_a_per_role:
            overloaded_roles.append({"role": role, "kind": "A", "count": cnt["A"], "limit": max_a_per_role})
            issues.append(_make_issue("high", "OVERLOADED_A", f"Role '{role}' is Accountable for {cnt['A']} tasks (limit {max_a_per_role})", role=role))
        if cnt["R"] > max_r_per_role:
            overloaded_roles.append({"role": role, "kind": "R", "count": cnt["R"], "limit": max_r_per_role})
            issues.append(_make_issue("medium", "OVERLOADED_R", f"Role '{role}' is Responsible for {cnt['R']} tasks (limit {max_r_per_role})", role=role))

    penalties = {"critical": 25, "high": 15, "medium": 8, "low": 3}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in issues))
    severities = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in severities or "high" in severities) else ("warn" if severities else "pass")

    return {
        "total_roles": len(role_list),
        "total_tasks": len(task_list),
        "valid_tasks": valid_tasks,
        "orphan_tasks": orphan_tasks,
        "unused_roles": unused_roles,
        "overloaded_roles": overloaded_roles,
        "role_counts": role_counts,
        "issues": issues,
        "health_score": score,
        "verdict": verdict,
    }


def analyze_workload(
    roles: list[str],
    tasks: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute weighted R/A/C/I workload metrics and identify bottlenecks."""
    role_list = _normalize_roles(roles)
    task_list = _normalize_tasks(tasks)
    w_map = _resolve_weights(weights)

    stats: dict[str, dict[str, Any]] = {
        r: {"R": 0, "A": 0, "C": 0, "I": 0, "weighted_load": 0.0, "task_count": 0}
        for r in role_list
    }
    spof_tasks: list[dict[str, str]] = []

    for task in task_list:
        weight = task["weight"]
        a_set: set[str] = set()
        r_set: set[str] = set()
        for role in role_list:
            norm, _ = _normalize_cell(task["assignments"].get(role, ""))
            if not norm:
                continue
            stats[role]["task_count"] += 1
            for ch in norm:
                stats[role][ch] += 1
                stats[role]["weighted_load"] += w_map[ch] * weight
                if ch == "A":
                    a_set.add(role)
                elif ch == "R":
                    r_set.add(role)
        if len(a_set) == 1 and a_set == r_set:
            spof_tasks.append({"id": task["id"], "name": task["name"], "owner": next(iter(a_set))})

    loads = [stats[r]["weighted_load"] for r in role_list]
    total_load = sum(loads)
    mean_load = total_load / len(loads)
    variance = sum((x - mean_load) ** 2 for x in loads) / len(loads)
    std_load = math.sqrt(variance)
    cv = (std_load / mean_load) if mean_load > 0 else 0.0

    bottlenecks: list[str] = []
    underutilized: list[str] = []
    for role in role_list:
        load = round(stats[role]["weighted_load"], 2)
        share = round((load / total_load) * 100, 1) if total_load > 0 else 0.0
        stats[role]["weighted_load"] = load
        stats[role]["load_share_pct"] = share
        if load > 0 and ((std_load > 0 and load > mean_load + std_load) or share > 40.0):
            bottlenecks.append(role)
        elif mean_load > 0 and load < mean_load * 0.4:
            underutilized.append(role)

    return {
        "weights": w_map,
        "role_stats": stats,
        "summary": {
            "total_load": round(total_load, 2),
            "mean_load": round(mean_load, 2),
            "std_dev": round(std_load, 2),
            "min_load": round(min(loads), 2),
            "max_load": round(max(loads), 2),
            "imbalance_cv": round(cv, 3),
        },
        "bottlenecks": bottlenecks,
        "underutilized": underutilized,
        "single_point_of_failure_tasks": spof_tasks,
    }


def diff_matrices(base: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """Compare two RACI matrix revisions and highlight accountability transfers."""
    if not isinstance(base, dict) or not isinstance(target, dict):
        raise ValueError("base and target must be matrix objects with 'roles' and 'tasks'")
    base_roles = _normalize_roles(base["roles"])
    target_roles = _normalize_roles(target["roles"])
    base_tasks = {t["id"]: t for t in _normalize_tasks(base["tasks"])}
    target_tasks = {t["id"]: t for t in _normalize_tasks(target["tasks"])}

    added_roles = [r for r in target_roles if r not in base_roles]
    removed_roles = [r for r in base_roles if r not in target_roles]
    common_roles = [r for r in target_roles if r in base_roles]

    added_tasks = [target_tasks[tid]["id"] for tid in target_tasks if tid not in base_tasks]
    removed_tasks = [base_tasks[tid]["id"] for tid in base_tasks if tid not in target_tasks]
    cell_changes: list[dict[str, str]] = []
    a_transfers: list[dict[str, Any]] = []

    for tid in target_tasks:
        if tid not in base_tasks:
            continue
        bt = base_tasks[tid]
        tt = target_tasks[tid]
        all_roles = sorted(set(base_roles) | set(target_roles))
        old_a: list[str] = []
        new_a: list[str] = []
        for role in all_roles:
            b_val, _ = _normalize_cell(bt["assignments"].get(role, ""))
            t_val, _ = _normalize_cell(tt["assignments"].get(role, ""))
            if "A" in b_val:
                old_a.append(role)
            if "A" in t_val:
                new_a.append(role)
            if b_val != t_val and role in common_roles:
                cell_changes.append({"task_id": tid, "role": role, "from": b_val or "-", "to": t_val or "-"})
        if sorted(old_a) != sorted(new_a):
            a_transfers.append({"task_id": tid, "task_name": tt["name"], "from_a": old_a, "to_a": new_a})

    return {
        "added_roles": added_roles,
        "removed_roles": removed_roles,
        "added_tasks": added_tasks,
        "removed_tasks": removed_tasks,
        "cell_changes": cell_changes,
        "accountability_transfers": a_transfers,
        "total_changes": len(added_roles) + len(removed_roles) + len(added_tasks) + len(removed_tasks) + len(cell_changes),
    }


def suggest_rebalancing(
    roles: list[str],
    tasks: list[dict[str, Any]],
    max_a_per_role: int = 3,
    max_r_per_role: int = 4,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Propose concrete reassignments to fix gaps and rebalance overloaded roles."""
    role_list = _normalize_roles(roles)
    task_list = _normalize_tasks(tasks)
    w_map = _resolve_weights(weights)
    before = analyze_workload(role_list, task_list, weights=w_map)

    loads = {r: float(before["role_stats"][r]["weighted_load"]) for r in role_list}
    a_counts = {r: int(before["role_stats"][r]["A"]) for r in role_list}
    r_counts = {r: int(before["role_stats"][r]["R"]) for r in role_list}
    suggestions: list[dict[str, Any]] = []

    def _pick_least_loaded(exclude: set[str]) -> str | None:
        candidates = [r for r in role_list if r not in exclude]
        if not candidates:
            return None
        return min(candidates, key=lambda r: (loads[r], a_counts[r], r_counts[r]))

    for task in task_list:
        tid = task["id"]
        a_owners: list[str] = []
        r_owners: list[str] = []
        for role in role_list:
            norm, _ = _normalize_cell(task["assignments"].get(role, ""))
            if "A" in norm:
                a_owners.append(role)
            if "R" in norm:
                r_owners.append(role)
        if not a_owners:
            target = _pick_least_loaded(set())
            if target:
                suggestions.append({"action": "assign_a", "task_id": tid, "from_role": None, "to_role": target, "reason": "Task missing Accountable (A)"})
                loads[target] += w_map["A"] * task["weight"]
                a_counts[target] += 1
        elif len(a_owners) > 1:
            keeper = min(a_owners, key=lambda r: loads[r])
            for extra in a_owners:
                if extra != keeper:
                    suggestions.append({"action": "downgrade_a_to_c", "task_id": tid, "from_role": extra, "to_role": keeper, "reason": "Resolve duplicate Accountable (A)"})
                    loads[extra] = max(0.0, loads[extra] - (w_map["A"] - w_map["C"]) * task["weight"])
                    a_counts[extra] = max(0, a_counts[extra] - 1)
        if not r_owners:
            target = _pick_least_loaded(set())
            if target:
                suggestions.append({"action": "assign_r", "task_id": tid, "from_role": None, "to_role": target, "reason": "Task missing Responsible (R)"})
                loads[target] += w_map["R"] * task["weight"]
                r_counts[target] += 1

    for role in role_list:
        while r_counts[role] > max_r_per_role:
            candidate_task = next(
                (t for t in task_list if "R" in _normalize_cell(t["assignments"].get(role, ""))[0]),
                None,
            )
            target = _pick_least_loaded({role})
            if not candidate_task or not target or loads[target] >= loads[role]:
                break
            tid = candidate_task["id"]
            suggestions.append({
                "action": "reassign_r",
                "task_id": tid,
                "from_role": role,
                "to_role": target,
                "reason": f"Role '{role}' exceeds max_r_per_role ({max_r_per_role})",
            })
            delta = w_map["R"] * candidate_task["weight"]
            loads[role] = max(0.0, loads[role] - delta)
            loads[target] += delta
            r_counts[role] -= 1
            r_counts[target] += 1

    for role in role_list:
        while a_counts[role] > max_a_per_role:
            candidate_task = next(
                (t for t in task_list if "A" in _normalize_cell(t["assignments"].get(role, ""))[0]),
                None,
            )
            target = _pick_least_loaded({role})
            if not candidate_task or not target or loads[target] >= loads[role]:
                break
            tid = candidate_task["id"]
            suggestions.append({
                "action": "reassign_a",
                "task_id": tid,
                "from_role": role,
                "to_role": target,
                "reason": f"Role '{role}' exceeds max_a_per_role ({max_a_per_role})",
            })
            delta = w_map["A"] * candidate_task["weight"]
            loads[role] = max(0.0, loads[role] - delta)
            loads[target] += delta
            a_counts[role] -= 1
            a_counts[target] += 1

    mean_after = sum(loads.values()) / len(loads)
    std_after = math.sqrt(sum((v - mean_after) ** 2 for v in loads.values()) / len(loads))
    cv_after = round((std_after / mean_after) if mean_after > 0 else 0.0, 3)

    return {
        "suggestions": suggestions,
        "suggestion_count": len(suggestions),
        "projected_imbalance_cv": {"before": before["summary"]["imbalance_cv"], "after": cv_after},
        "projected_loads": {r: round(v, 2) for r, v in loads.items()},
    }


def export_matrix(
    roles: list[str],
    tasks: list[dict[str, Any]],
    fmt: str = "markdown",
    include_summary: bool = True,
) -> dict[str, Any]:
    """Export a RACI matrix as a clean Markdown or RFC-4180 CSV table."""
    role_list = _normalize_roles(roles)
    task_list = _normalize_tasks(tasks)
    out_fmt = (fmt or "markdown").strip().lower()
    if out_fmt not in ("markdown", "csv"):
        raise ValueError("fmt must be 'markdown' or 'csv'")

    counts: dict[str, dict[str, int]] = {r: {"R": 0, "A": 0, "C": 0, "I": 0} for r in role_list}
    rows: list[list[str]] = []
    for task in task_list:
        row = [task["id"], task["name"]]
        for role in role_list:
            norm, _ = _normalize_cell(task["assignments"].get(role, ""))
            row.append(norm or "-")
            for ch in norm:
                counts[role][ch] += 1
        rows.append(row)

    headers = ["ID", "Task", *role_list]
    summary_rows: list[list[str]] = []
    if include_summary:
        for letter in ("A", "R", "C", "I"):
            summary_rows.append(["", f"Total {letter}", *[str(counts[r][letter]) for r in role_list]])

    if out_fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)
        writer.writerows(summary_rows)
        content = buf.getvalue()
    else:
        def _esc(text: str) -> str:
            return text.replace("|", "\\|").replace("\n", " ")

        lines = [
            "| " + " | ".join(_esc(h) for h in headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ]
        for row in rows + summary_rows:
            lines.append("| " + " | ".join(_esc(c) for c in row) + " |")
        content = "\n".join(lines) + "\n"

    return {
        "format": out_fmt,
        "row_count": len(rows),
        "role_count": len(role_list),
        "content": content,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_matrix":
            res = validate_matrix(
                roles=args["roles"],
                tasks=args["tasks"],
                strict_single_responsible=bool(args.get("strict_single_responsible", False)),
                max_a_per_role=int(args.get("max_a_per_role", 3)),
                max_r_per_role=int(args.get("max_r_per_role", 4)),
            )
        elif tool_name == "analyze_workload":
            res = analyze_workload(args["roles"], args["tasks"], args.get("weights"))
        elif tool_name == "diff_matrices":
            res = diff_matrices(args["base"], args["target"])
        elif tool_name == "suggest_rebalancing":
            res = suggest_rebalancing(
                roles=args["roles"],
                tasks=args["tasks"],
                max_a_per_role=int(args.get("max_a_per_role", 3)),
                max_r_per_role=int(args.get("max_r_per_role", 4)),
                weights=args.get("weights"),
            )
        elif tool_name == "export_matrix":
            res = export_matrix(
                roles=args["roles"],
                tasks=args["tasks"],
                fmt=str(args.get("fmt", "markdown")),
                include_summary=bool(args.get("include_summary", True)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RACI matrix validator and workload balancer")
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
