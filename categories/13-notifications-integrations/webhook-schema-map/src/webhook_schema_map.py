"""Cross-Platform Event Payload Mapper (superai-webhook-schema-map).

Pure Python 3.12 standard-library declarative JSON payload mapper supporting
dot-path extraction, safe transforms, default fallbacks, mapping linting,
draft inference, and batch event transformations.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-schema-map"
SIMPLE_TRANSFORMS = frozenset({"upper", "lower", "strip", "title", "int", "float", "bool", "str", "safe_url", "length"})
PARAM_TRANSFORMS = ("prefix:", "suffix:", "join:", "truncate:")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_mapping_spec",
        "description": "Validate declarative webhook field-mapping rules for duplicate targets, unknown transforms, and empty paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "apply_payload_mapping",
        "description": "Transform a source webhook JSON payload into a target schema using dot-path rules and safe transforms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "rules": {"type": "array", "items": {"type": "object"}},
                "strict": {"type": "boolean", "default": False},
            },
            "required": ["payload", "rules"],
        },
    },
    {
        "name": "infer_mapping_draft",
        "description": "Compare sample source and target JSON objects to propose candidate dot-path field mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_sample": {"type": "object"},
                "target_sample": {"type": "object"},
            },
            "required": ["source_sample", "target_sample"],
        },
    },
    {
        "name": "batch_transform_events",
        "description": "Apply a mapping specification across a batch of events and report errors and missing required fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events", "rules"],
        },
    },
]


def _is_valid_transform(spec: str) -> bool:
    name = str(spec).strip()
    if name.lower() in SIMPLE_TRANSFORMS:
        return True
    low = name.lower()
    return any(low.startswith(prefix) for prefix in PARAM_TRANSFORMS)


def _get_dot_path(data: dict[str, Any], path: str) -> tuple[bool, Any]:
    cur: Any = data
    for segment in path.split("."):
        key = segment.strip()
        if not key:
            return False, None
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        elif isinstance(cur, list) and key.isdigit():
            idx = int(key)
            if 0 <= idx < len(cur):
                cur = cur[idx]
            else:
                return False, None
        else:
            return False, None
    return True, cur


def _set_dot_path(target: dict[str, Any], path: str, value: Any) -> None:
    parts = [p.strip() for p in path.split(".") if p.strip()]
    if not parts:
        raise ValueError(f"Invalid empty target path: {path!r}")
    cur = target
    for key in parts[:-1]:
        existing = cur.get(key)
        if not isinstance(existing, dict):
            existing = {}
            cur[key] = existing
        cur = existing
    cur[parts[-1]] = value


def _apply_transform(value: Any, spec: str) -> Any:
    raw = str(spec).strip()
    low = raw.lower()
    if low == "upper":
        return str(value).upper()
    if low == "lower":
        return str(value).lower()
    if low == "strip":
        return str(value).strip()
    if low == "title":
        return str(value).title()
    if low == "str":
        return str(value)
    if low == "int":
        return int(float(value))
    if low == "float":
        return float(value)
    if low == "bool":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if low == "length":
        return len(value) if hasattr(value, "__len__") else len(str(value))
    if low == "safe_url":
        url = str(value).strip()
        ul = url.lower()
        if not (ul.startswith("https://") or ul.startswith("http://")):
            raise ValueError(f"Unsafe URL scheme rejected: {url!r}")
        return url
    if low.startswith("prefix:"):
        return raw[7:] + str(value)
    if low.startswith("suffix:"):
        return str(value) + raw[7:]
    if low.startswith("join:"):
        sep = raw[5:]
        if isinstance(value, list):
            return sep.join(str(x) for x in value)
        return str(value)
    if low.startswith("truncate:"):
        limit = int(raw[9:])
        text = str(value)
        if limit <= 0:
            return ""
        return text if len(text) <= limit else text[: max(0, limit - 3)] + "..."
    raise ValueError(f"Unknown transform: {raw!r}")


def lint_mapping_spec(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative field-mapping rules."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")

    errors: list[str] = []
    warnings: list[str] = []
    seen_targets: set[str] = set()

    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"rules[{idx}] must be an object")
            continue
        src = str(rule.get("source", "")).strip()
        tgt = str(rule.get("target", "")).strip()
        has_default = "default" in rule
        if not tgt:
            errors.append(f"rules[{idx}] missing target path")
        elif tgt in seen_targets:
            errors.append(f"rules[{idx}] duplicate target path {tgt!r}")
        else:
            seen_targets.add(tgt)
        if not src and not has_default:
            errors.append(f"rules[{idx}] must define source path or default value")
        if rule.get("required") and has_default:
            warnings.append(f"rules[{idx}] ({tgt}) is marked required with a fallback default")
        for tr in rule.get("transforms") or []:
            if not _is_valid_transform(str(tr)):
                errors.append(f"rules[{idx}] unknown transform {tr!r}")

    return {
        "valid": len(errors) == 0,
        "rule_count": len(rules),
        "unique_targets": len(seen_targets),
        "errors": errors,
        "warnings": warnings,
    }


def apply_payload_mapping(
    payload: dict[str, Any],
    rules: list[dict[str, Any]],
    strict: bool = False,
) -> dict[str, Any]:
    """Transform a source webhook JSON payload using mapping rules."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    lint = lint_mapping_spec(rules)
    if not lint["valid"]:
        raise ValueError(f"Invalid mapping spec: {'; '.join(lint['errors'])}")

    output: dict[str, Any] = {}
    missing_required: list[str] = []
    defaults_used: list[str] = []
    transform_errors: list[str] = []
    mapped_fields = 0

    for rule in rules:
        src = str(rule.get("source", "")).strip()
        tgt = str(rule["target"]).strip()
        required = bool(rule.get("required", False))
        found, value = _get_dot_path(payload, src) if src else (False, None)

        if not found or value is None:
            if "default" in rule:
                value = rule["default"]
                defaults_used.append(tgt)
            elif required:
                missing_required.append(tgt)
                continue
            else:
                continue

        ok = True
        for tr in rule.get("transforms") or []:
            try:
                value = _apply_transform(value, str(tr))
            except (ValueError, TypeError) as exc:
                transform_errors.append(f"{tgt} ({tr}): {exc}")
                ok = False
                break
        if ok:
            _set_dot_path(output, tgt, value)
            mapped_fields += 1

    if strict and (missing_required or transform_errors):
        raise ValueError(f"Strict mapping failed: missing={missing_required}, errors={transform_errors}")

    return {
        "mapped_count": mapped_fields,
        "missing_required": missing_required,
        "defaults_used": defaults_used,
        "transform_errors": transform_errors,
        "ok": len(missing_required) == 0 and len(transform_errors) == 0,
        "output": output,
    }


def _flatten_keys(obj: dict[str, Any], prefix: str = "") -> list[tuple[str, Any]]:
    pairs: list[tuple[str, Any]] = []
    for k, v in obj.items():
        path = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict) and v:
            pairs.extend(_flatten_keys(v, path))
        else:
            pairs.append((path, v))
    return pairs


def _norm_key(path: str) -> str:
    leaf = path.split(".")[-1].lower()
    return "".join(ch for ch in leaf if ch.isalnum())


def infer_mapping_draft(
    source_sample: dict[str, Any],
    target_sample: dict[str, Any],
) -> dict[str, Any]:
    """Propose candidate dot-path mappings between source and target samples."""
    if not isinstance(source_sample, dict) or not isinstance(target_sample, dict):
        raise ValueError("source_sample and target_sample must be JSON objects")

    src_flat = _flatten_keys(source_sample)
    tgt_flat = _flatten_keys(target_sample)
    src_by_norm: dict[str, str] = {}
    for path, _val in src_flat:
        src_by_norm.setdefault(_norm_key(path), path)

    draft_rules: list[dict[str, Any]] = []
    unmatched_targets: list[str] = []

    for tgt_path, tgt_val in tgt_flat:
        key = _norm_key(tgt_path)
        src_path = src_by_norm.get(key)
        if src_path:
            transforms: list[str] = []
            if isinstance(tgt_val, str) and tgt_val.lower().startswith(("https://", "http://")):
                transforms.append("safe_url")
            draft_rules.append(
                {
                    "source": src_path,
                    "target": tgt_path,
                    "required": False,
                    "transforms": transforms,
                }
            )
        else:
            unmatched_targets.append(tgt_path)

    return {
        "source_leaf_count": len(src_flat),
        "target_leaf_count": len(tgt_flat),
        "matched_count": len(draft_rules),
        "unmatched_targets": unmatched_targets,
        "draft_rules": draft_rules,
    }


def batch_transform_events(
    events: list[dict[str, Any]],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply a mapping spec across multiple events with error summary."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    outputs: list[dict[str, Any]] = []
    succeeded = 0
    failed = 0
    issues: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        res = apply_payload_mapping(ev, rules, strict=False)
        outputs.append(res["output"])
        if res["ok"]:
            succeeded += 1
        else:
            failed += 1
            issues.append(
                {
                    "index": idx,
                    "missing_required": res["missing_required"],
                    "transform_errors": res["transform_errors"],
                }
            )

    return {
        "total_events": len(events),
        "succeeded_count": succeeded,
        "failed_count": failed,
        "issues": issues,
        "outputs": outputs,
    }


TOOL_HANDLERS = {
    "lint_mapping_spec": lint_mapping_spec,
    "apply_payload_mapping": apply_payload_mapping,
    "infer_mapping_draft": infer_mapping_draft,
    "batch_transform_events": batch_transform_events,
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
    parser = argparse.ArgumentParser(description="Cross-Platform Event Payload Mapper CLI")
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
