"""Pure-stdlib deterministic JSON Schema test-fixture and negative-case generator."""

from __future__ import annotations

import argparse
import copy
import json
import random
import string
import sys
from typing import Any

PLUGIN_ID = "superai-json-fixture-gen"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_valid",
        "description": "Generate deterministic valid payload(s) matching a JSON Schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "count": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_minimal",
        "description": "Generate a minimal valid payload containing only required properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "seed": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_boundaries",
        "description": "Generate lower and upper boundary test payloads from schema constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_negatives",
        "description": "Generate targeted invalid negative test payloads with failure reasons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "seed": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "validate_instance",
        "description": "Validate a JSON instance against a JSON Schema subset offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "instance": {},
            },
            "required": ["schema", "instance"],
        },
    },
]


def _ensure_schema(schema: Any) -> dict[str, Any]:
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    return schema


def _resolve_ref(root: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    cur: Any = root
    for part in ref[2:].split("/"):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return schema
    return cur if isinstance(cur, dict) else schema


def _gen_string(schema: dict[str, Any], rng: random.Random, mode: str) -> str:
    fmt = str(schema.get("format", "")).lower()
    if fmt == "email":
        return f"user{rng.randint(1, 999)}@example.test"
    if fmt in ("uri", "url"):
        return f"https://example.com/item/{rng.randint(1, 999)}"
    if fmt == "date":
        return f"2026-01-{rng.randint(1, 28):02d}"
    if fmt == "uuid":
        return f"00000000-0000-4000-8000-{rng.randint(1, 999999):012d}"
    min_len = int(schema.get("minLength", 1 if mode != "min" else 0))
    max_len = int(schema.get("maxLength", max(min_len, 16)))
    if mode == "min":
        target = min_len
    elif mode == "max":
        target = min(max_len, 128)
    else:
        target = rng.randint(min_len, max(min_len, min(max_len, 16)))
    if target == 0:
        return ""
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(target))


def _gen_value(root: dict[str, Any], raw_schema: dict[str, Any], rng: random.Random, mode: str = "valid", depth: int = 0) -> Any:
    if depth > 6:
        return None
    schema = _resolve_ref(root, raw_schema)
    if "const" in schema:
        return copy.deepcopy(schema["const"])
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        if mode == "min":
            return copy.deepcopy(schema["enum"][0])
        if mode == "max":
            return copy.deepcopy(schema["enum"][-1])
        return copy.deepcopy(rng.choice(schema["enum"]))

    stype = schema.get("type")
    if isinstance(stype, list):
        stype = next((t for t in stype if t != "null"), stype[0] if stype else "string")
    if not stype:
        if "properties" in schema:
            stype = "object"
        elif "items" in schema:
            stype = "array"
        else:
            stype = "string"

    if stype == "null":
        return None
    if stype == "boolean":
        return False if mode == "min" else (True if mode == "max" else rng.choice([True, False]))
    if stype == "integer":
        lo = int(schema.get("minimum", 0))
        hi = int(schema.get("maximum", max(lo, 100)))
        if mode == "min":
            return lo
        if mode == "max":
            return hi
        return rng.randint(lo, hi)
    if stype == "number":
        lo = float(schema.get("minimum", 0.0))
        hi = float(schema.get("maximum", max(lo, 100.0)))
        if mode == "min":
            return lo
        if mode == "max":
            return hi
        return round(rng.uniform(lo, hi), 2)
    if stype == "string":
        return _gen_string(schema, rng, mode)
    if stype == "array":
        min_i = int(schema.get("minItems", 0 if mode == "minimal" else 1))
        max_i = int(schema.get("maxItems", max(min_i, 3)))
        count = min_i if mode in ("min", "minimal") else (min(max_i, 10) if mode == "max" else rng.randint(min_i, max(min_i, min(max_i, 3))))
        item_schema = schema.get("items") if isinstance(schema.get("items"), dict) else {"type": "string"}
        return [_gen_value(root, item_schema, rng, mode, depth + 1) for _ in range(count)]
    if stype == "object":
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        required = set(schema.get("required") or []) if isinstance(schema.get("required"), list) else set()
        out: dict[str, Any] = {}
        for key, pschema in props.items():
            if mode == "minimal" and key not in required:
                continue
            if isinstance(pschema, dict):
                out[key] = _gen_value(root, pschema, rng, mode, depth + 1)
        for key in required:
            if key not in out:
                out[key] = ""
        return out
    return None


def generate_valid(schema: dict[str, Any], count: int = 3, seed: int = 42) -> dict[str, Any]:
    """Generate deterministic valid instances for a JSON Schema."""
    root = _ensure_schema(schema)
    if count < 1 or count > 50:
        raise ValueError("count must be between 1 and 50")
    rng = random.Random(seed)
    instances = [_gen_value(root, root, rng, "valid") for _ in range(count)]
    return {"seed": seed, "count": len(instances), "instances": instances}


def generate_minimal(schema: dict[str, Any], seed: int = 42) -> dict[str, Any]:
    """Generate a minimal instance containing only required fields."""
    root = _ensure_schema(schema)
    rng = random.Random(seed)
    return {"seed": seed, "instance": _gen_value(root, root, rng, "minimal")}


def generate_boundaries(schema: dict[str, Any]) -> dict[str, Any]:
    """Generate lower and upper boundary instances from schema constraints."""
    root = _ensure_schema(schema)
    return {
        "min_boundary": _gen_value(root, root, random.Random(1), "min"),
        "max_boundary": _gen_value(root, root, random.Random(2), "max"),
    }


def generate_negatives(schema: dict[str, Any], seed: int = 42) -> dict[str, Any]:
    """Generate targeted invalid negative payloads with mutation explanations."""
    root = _ensure_schema(schema)
    rng = random.Random(seed)
    base = _gen_value(root, root, rng, "valid")
    cases: list[dict[str, Any]] = []

    if root.get("type") == "object" or "properties" in root:
        props = root.get("properties") if isinstance(root.get("properties"), dict) else {}
        required = list(root.get("required") or []) if isinstance(root.get("required"), list) else []
        for req_key in required:
            mutated = copy.deepcopy(base)
            mutated.pop(req_key, None)
            cases.append({"mutation": f"missing_required:{req_key}", "payload": mutated})
        for key, pschema in props.items():
            if not isinstance(pschema, dict):
                continue
            ptype = pschema.get("type")
            if ptype == "string":
                if "minLength" in pschema and int(pschema["minLength"]) > 0:
                    m = copy.deepcopy(base); m[key] = ""
                    cases.append({"mutation": f"below_minLength:{key}", "payload": m})
                m = copy.deepcopy(base); m[key] = 12345
                cases.append({"mutation": f"wrong_type:{key}", "payload": m})
            elif ptype in ("integer", "number"):
                if "minimum" in pschema:
                    m = copy.deepcopy(base); m[key] = pschema["minimum"] - 1
                    cases.append({"mutation": f"below_minimum:{key}", "payload": m})
                if "maximum" in pschema:
                    m = copy.deepcopy(base); m[key] = pschema["maximum"] + 1
                    cases.append({"mutation": f"above_maximum:{key}", "payload": m})
                m = copy.deepcopy(base); m[key] = "not-a-number"
                cases.append({"mutation": f"wrong_type:{key}", "payload": m})
            elif isinstance(pschema.get("enum"), list) and pschema["enum"]:
                m = copy.deepcopy(base); m[key] = "__INVALID_ENUM__"
                cases.append({"mutation": f"invalid_enum:{key}", "payload": m})
        if root.get("additionalProperties") is False:
            m = copy.deepcopy(base); m["__unexpected__"] = True
            cases.append({"mutation": "unexpected_additional_property", "payload": m})
    else:
        cases.append({"mutation": "root_wrong_type", "payload": [] if root.get("type") != "array" else "bad"})

    return {"seed": seed, "count": len(cases), "cases": cases}


def _check_instance(root: dict[str, Any], raw_schema: dict[str, Any], val: Any, path: str, errors: list[str]) -> None:
    schema = _resolve_ref(root, raw_schema)
    if "const" in schema and val != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if isinstance(schema.get("enum"), list) and val not in schema["enum"]:
        errors.append(f"{path}: value {val!r} not in enum")
    stype = schema.get("type")
    type_ok = True
    if stype == "string":
        type_ok = isinstance(val, str)
    elif stype == "integer":
        type_ok = isinstance(val, int) and not isinstance(val, bool)
    elif stype == "number":
        type_ok = isinstance(val, (int, float)) and not isinstance(val, bool)
    elif stype == "boolean":
        type_ok = isinstance(val, bool)
    elif stype == "array":
        type_ok = isinstance(val, list)
    elif stype == "object":
        type_ok = isinstance(val, dict)
    elif stype == "null":
        type_ok = val is None
    if not type_ok:
        errors.append(f"{path}: expected type {stype}")
        return
    if isinstance(val, str):
        if "minLength" in schema and len(val) < int(schema["minLength"]):
            errors.append(f"{path}: length < minLength")
        if "maxLength" in schema and len(val) > int(schema["maxLength"]):
            errors.append(f"{path}: length > maxLength")
    elif isinstance(val, (int, float)) and not isinstance(val, bool):
        if "minimum" in schema and val < schema["minimum"]:
            errors.append(f"{path}: value < minimum")
        if "maximum" in schema and val > schema["maximum"]:
            errors.append(f"{path}: value > maximum")
    elif isinstance(val, list) and isinstance(schema.get("items"), dict):
        if "minItems" in schema and len(val) < int(schema["minItems"]):
            errors.append(f"{path}: len < minItems")
        for idx, elt in enumerate(val):
            _check_instance(root, schema["items"], elt, f"{path}[{idx}]", errors)
    elif isinstance(val, dict):
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for rk in schema.get("required") or []:
            if rk not in val:
                errors.append(f"{path}: missing required '{rk}'")
        if schema.get("additionalProperties") is False:
            for extra in set(val) - set(props):
                errors.append(f"{path}: unexpected property '{extra}'")
        for k, v in val.items():
            if k in props and isinstance(props[k], dict):
                _check_instance(root, props[k], v, f"{path}.{k}", errors)


def validate_instance(schema: dict[str, Any], instance: Any) -> dict[str, Any]:
    """Validate a JSON instance against a JSON Schema subset."""
    root = _ensure_schema(schema)
    errors: list[str] = []
    _check_instance(root, root, instance, "$", errors)
    return {"valid": len(errors) == 0, "error_count": len(errors), "errors": errors}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "generate_valid":
            result = generate_valid(payload["schema"], count=int(payload.get("count", 3)), seed=int(payload.get("seed", 42)))
        elif name == "generate_minimal":
            result = generate_minimal(payload["schema"], seed=int(payload.get("seed", 42)))
        elif name == "generate_boundaries":
            result = generate_boundaries(payload["schema"])
        elif name == "generate_negatives":
            result = generate_negatives(payload["schema"], seed=int(payload.get("seed", 42)))
        elif name == "validate_instance":
            result = validate_instance(payload["schema"], payload["instance"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline JSON Schema fixture generator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
