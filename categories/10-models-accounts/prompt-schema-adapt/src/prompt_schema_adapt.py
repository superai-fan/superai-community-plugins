"""Multi-provider message and tool-call payload translator with parameter clamping and validation.

Supports OpenAI-style, Anthropic-style, Gemini-style, and normalized schemas using
pure Python 3.12 stdlib only.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-schema-adapt"
VALID_FORMATS = frozenset({"openai", "anthropic", "gemini", "normalized"})

PROVIDER_LIMITS: dict[str, dict[str, Any]] = {
    "openai": {"temperature": [0.0, 2.0], "top_p": [0.0, 1.0], "max_tokens": [1, 16384], "max_stop": 4, "max_tools": 128},
    "anthropic": {"temperature": [0.0, 1.0], "top_p": [0.0, 1.0], "max_tokens": [1, 8192], "top_k": [1, 500], "max_stop": 8, "max_tools": 64},
    "gemini": {"temperature": [0.0, 2.0], "top_p": [0.0, 1.0], "max_tokens": [1, 8192], "top_k": [1, 100], "max_stop": 5, "max_tools": 64},
    "normalized": {"temperature": [0.0, 2.0], "top_p": [0.0, 1.0], "max_tokens": [1, 16384], "max_stop": 8, "max_tools": 128},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "translate_payload",
        "description": "Translate message and tool-call payloads across openai, anthropic, gemini, and normalized schemas.",
        "inputSchema": {
            "type": "object",
            "required": ["source_format", "target_format", "payload"],
            "properties": {
                "source_format": {"type": "string", "enum": ["openai", "anthropic", "gemini", "normalized"]},
                "target_format": {"type": "string", "enum": ["openai", "anthropic", "gemini", "normalized"]},
                "payload": {"type": "object"},
                "clamp_params": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "validate_payload",
        "description": "Validate a provider payload for schema structure, parameter bounds, and safety checks.",
        "inputSchema": {
            "type": "object",
            "required": ["format", "payload"],
            "properties": {
                "format": {"type": "string", "enum": ["openai", "anthropic", "gemini", "normalized"]},
                "payload": {"type": "object"},
                "max_total_chars": {"type": "integer", "minimum": 1, "default": 200000},
            },
        },
    },
    {
        "name": "list_provider_limits",
        "description": "Return parameter clamping ranges and tool limits for each supported schema format.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _safe_json_loads(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _to_normalized(source_format: str, payload: dict[str, Any]) -> dict[str, Any]:
    if source_format == "normalized":
        return {
            "model": payload.get("model"),
            "system": str(payload.get("system") or ""),
            "messages": list(payload.get("messages", [])),
            "tools": list(payload.get("tools", [])),
            "params": dict(payload.get("params", {})),
        }

    system_parts: list[str] = []
    messages: list[dict[str, Any]] = []
    tools: list[dict[str, Any]] = []
    params: dict[str, Any] = {}

    if source_format == "openai":
        for msg in payload.get("messages", []):
            role = str(msg.get("role", "user"))
            if role == "system":
                system_parts.append(str(msg.get("content") or ""))
            elif role == "tool":
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(msg.get("tool_call_id") or ""),
                        "name": str(msg.get("name") or ""),
                        "content": str(msg.get("content") or ""),
                    }
                )
            else:
                entry: dict[str, Any] = {"role": role, "content": str(msg.get("content") or "")}
                if msg.get("tool_calls"):
                    entry["tool_calls"] = [
                        {
                            "id": str(tc.get("id") or f"call_{i}"),
                            "name": str(tc.get("function", {}).get("name") or tc.get("name") or ""),
                            "arguments": _safe_json_loads(tc.get("function", {}).get("arguments", tc.get("arguments"))),
                        }
                        for i, tc in enumerate(msg["tool_calls"], start=1)
                    ]
                messages.append(entry)
        for t in payload.get("tools", []):
            fn = t.get("function", t)
            tools.append(
                {
                    "name": str(fn.get("name") or ""),
                    "description": str(fn.get("description") or ""),
                    "parameters": dict(fn.get("parameters") or {"type": "object", "properties": {}}),
                }
            )
        for k in ("temperature", "top_p", "max_tokens", "stop"):
            if k in payload and payload[k] is not None:
                params[k] = payload[k]

    elif source_format == "anthropic":
        if payload.get("system"):
            system_parts.append(str(payload["system"]))
        for msg in payload.get("messages", []):
            role = str(msg.get("role", "user"))
            content = msg.get("content", "")
            if isinstance(content, str):
                messages.append({"role": role, "content": content})
            elif isinstance(content, list):
                text_parts: list[str] = []
                tool_calls: list[dict[str, Any]] = []
                for block in content:
                    btype = block.get("type")
                    if btype == "text":
                        text_parts.append(str(block.get("text") or ""))
                    elif btype == "tool_use":
                        tool_calls.append(
                            {
                                "id": str(block.get("id") or ""),
                                "name": str(block.get("name") or ""),
                                "arguments": dict(block.get("input") or {}),
                            }
                        )
                    elif btype == "tool_result":
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": str(block.get("tool_use_id") or ""),
                                "name": str(block.get("name") or ""),
                                "content": str(block.get("content") or ""),
                            }
                        )
                if text_parts or tool_calls:
                    entry = {"role": role, "content": "\n".join(text_parts)}
                    if tool_calls:
                        entry["tool_calls"] = tool_calls
                    messages.append(entry)
        for t in payload.get("tools", []):
            tools.append(
                {
                    "name": str(t.get("name") or ""),
                    "description": str(t.get("description") or ""),
                    "parameters": dict(t.get("input_schema") or {"type": "object", "properties": {}}),
                }
            )
        for k in ("temperature", "top_p", "top_k", "max_tokens"):
            if k in payload and payload[k] is not None:
                params[k] = payload[k]
        if "stop_sequences" in payload and payload["stop_sequences"] is not None:
            params["stop"] = list(payload["stop_sequences"])

    elif source_format == "gemini":
        sys_inst = payload.get("system_instruction") or payload.get("systemInstruction")
        if isinstance(sys_inst, dict):
            system_parts.extend(str(p.get("text") or "") for p in sys_inst.get("parts", []) if "text" in p)
        elif isinstance(sys_inst, str):
            system_parts.append(sys_inst)
        for item in payload.get("contents", []):
            raw_role = str(item.get("role", "user"))
            role = "assistant" if raw_role == "model" else "user"
            text_parts = []
            tool_calls = []
            for part in item.get("parts", []):
                if "text" in part:
                    text_parts.append(str(part["text"]))
                elif "functionCall" in part:
                    fc = part["functionCall"]
                    tool_calls.append(
                        {
                            "id": str(fc.get("id") or f"call_{len(tool_calls) + 1}"),
                            "name": str(fc.get("name") or ""),
                            "arguments": dict(fc.get("args") or {}),
                        }
                    )
                elif "functionResponse" in part:
                    fr = part["functionResponse"]
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": str(fr.get("id") or ""),
                            "name": str(fr.get("name") or ""),
                            "content": json.dumps(fr.get("response", {}), ensure_ascii=False),
                        }
                    )
            if text_parts or tool_calls:
                entry = {"role": role, "content": "\n".join(text_parts)}
                if tool_calls:
                    entry["tool_calls"] = tool_calls
                messages.append(entry)
        for tgroup in payload.get("tools", []):
            for fd in tgroup.get("functionDeclarations", []):
                tools.append(
                    {
                        "name": str(fd.get("name") or ""),
                        "description": str(fd.get("description") or ""),
                        "parameters": dict(fd.get("parameters") or {"type": "object", "properties": {}}),
                    }
                )
        gen = payload.get("generationConfig", {})
        if "temperature" in gen:
            params["temperature"] = gen["temperature"]
        if "topP" in gen:
            params["top_p"] = gen["topP"]
        if "topK" in gen:
            params["top_k"] = gen["topK"]
        if "maxOutputTokens" in gen:
            params["max_tokens"] = gen["maxOutputTokens"]
        if "stopSequences" in gen:
            params["stop"] = list(gen["stopSequences"])

    return {
        "model": payload.get("model"),
        "system": "\n".join(p for p in system_parts if p),
        "messages": messages,
        "tools": tools,
        "params": params,
    }


def _clamp_params(params: dict[str, Any], target_format: str) -> tuple[dict[str, Any], list[str]]:
    limits = PROVIDER_LIMITS[target_format]
    clamped: dict[str, Any] = {}
    warnings: list[str] = []
    for key in ("temperature", "top_p", "max_tokens", "top_k"):
        if key not in params or params[key] is None:
            continue
        if key not in limits:
            warnings.append(f"dropped_unsupported_param:{key}")
            continue
        lo, hi = limits[key]
        val = float(params[key])
        if key in {"max_tokens", "top_k"}:
            new_val: int | float = int(max(lo, min(hi, round(val))))
        else:
            new_val = round(max(lo, min(hi, val)), 4)
        if new_val != params[key]:
            warnings.append(f"clamped:{key}:{params[key]}->{new_val}")
        clamped[key] = new_val
    if "stop" in params and params["stop"] is not None:
        stops = params["stop"] if isinstance(params["stop"], list) else [str(params["stop"])]
        stops = [str(s) for s in stops if str(s)]
        max_stop = int(limits["max_stop"])
        if len(stops) > max_stop:
            warnings.append(f"truncated_stop:{len(stops)}->{max_stop}")
            stops = stops[:max_stop]
        if stops:
            clamped["stop"] = stops
    return clamped, warnings


def _from_normalized(norm: dict[str, Any], target_format: str) -> dict[str, Any]:
    if target_format == "normalized":
        return norm
    params = norm.get("params", {})
    system = norm.get("system", "")
    tools = norm.get("tools", [])

    if target_format == "openai":
        out_msgs: list[dict[str, Any]] = []
        if system:
            out_msgs.append({"role": "system", "content": system})
        for msg in norm["messages"]:
            role = msg["role"]
            if role == "tool":
                out_msgs.append({"role": "tool", "tool_call_id": msg.get("tool_call_id", ""), "content": msg.get("content", "")})
            else:
                item: dict[str, Any] = {"role": role, "content": msg.get("content", "")}
                if msg.get("tool_calls"):
                    item["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {"name": tc["name"], "arguments": json.dumps(tc.get("arguments", {}), ensure_ascii=False)},
                        }
                        for tc in msg["tool_calls"]
                    ]
                out_msgs.append(item)
        res: dict[str, Any] = {"messages": out_msgs}
        if norm.get("model"):
            res["model"] = norm["model"]
        if tools:
            res["tools"] = [{"type": "function", "function": t} for t in tools]
        res.update(params)
        return res

    if target_format == "anthropic":
        out_msgs = []
        for msg in norm["messages"]:
            role = msg["role"]
            if role == "tool":
                out_msgs.append(
                    {
                        "role": "user",
                        "content": [{"type": "tool_result", "tool_use_id": msg.get("tool_call_id", ""), "content": msg.get("content", "")}],
                    }
                )
            elif msg.get("tool_calls"):
                blocks: list[dict[str, Any]] = []
                if msg.get("content"):
                    blocks.append({"type": "text", "text": msg["content"]})
                for tc in msg["tool_calls"]:
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc.get("arguments", {})})
                out_msgs.append({"role": role, "content": blocks})
            else:
                out_msgs.append({"role": role, "content": msg.get("content", "")})
        res = {"messages": out_msgs, "max_tokens": int(params.get("max_tokens", 1024))}
        if norm.get("model"):
            res["model"] = norm["model"]
        if system:
            res["system"] = system
        if tools:
            res["tools"] = [
                {"name": t["name"], "description": t.get("description", ""), "input_schema": t.get("parameters", {})}
                for t in tools
            ]
        for k in ("temperature", "top_p", "top_k"):
            if k in params:
                res[k] = params[k]
        if "stop" in params:
            res["stop_sequences"] = params["stop"]
        return res

    # Gemini format
    contents: list[dict[str, Any]] = []
    for msg in norm["messages"]:
        role = msg["role"]
        if role == "tool":
            contents.append(
                {
                    "role": "user",
                    "parts": [{"functionResponse": {"name": msg.get("name") or msg.get("tool_call_id", "tool"), "response": {"content": msg.get("content", "")}}}],
                }
            )
        else:
            parts: list[dict[str, Any]] = []
            if msg.get("content"):
                parts.append({"text": msg["content"]})
            for tc in msg.get("tool_calls", []):
                parts.append({"functionCall": {"name": tc["name"], "args": tc.get("arguments", {})}})
            contents.append({"role": "model" if role == "assistant" else "user", "parts": parts})
    res = {"contents": contents}
    if system:
        res["system_instruction"] = {"parts": [{"text": system}]}
    if tools:
        res["tools"] = [{"functionDeclarations": tools}]
    gen_cfg: dict[str, Any] = {}
    if "temperature" in params:
        gen_cfg["temperature"] = params["temperature"]
    if "top_p" in params:
        gen_cfg["topP"] = params["top_p"]
    if "top_k" in params:
        gen_cfg["topK"] = params["top_k"]
    if "max_tokens" in params:
        gen_cfg["maxOutputTokens"] = params["max_tokens"]
    if "stop" in params:
        gen_cfg["stopSequences"] = params["stop"]
    if gen_cfg:
        res["generationConfig"] = gen_cfg
    return res


def validate_payload(schema_format: str, payload: dict[str, Any], max_total_chars: int = 200000) -> dict[str, Any]:
    """Validate structure, roles, control characters, and parameter limits."""
    if schema_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported format: {schema_format!r}")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")

    norm = _to_normalized(schema_format, payload)
    errors: list[str] = []
    warnings: list[str] = []
    limits = PROVIDER_LIMITS[schema_format]

    if not norm["messages"]:
        errors.append("messages_empty")
    total_chars = len(norm["system"])
    for idx, msg in enumerate(norm["messages"]):
        if msg.get("role") not in {"user", "assistant", "tool"}:
            errors.append(f"invalid_role_at_{idx}:{msg.get('role')}")
        content = str(msg.get("content") or "")
        total_chars += len(content)
        if any(ord(ch) < 32 and ch not in "\n\r\t" for ch in content):
            warnings.append(f"control_char_in_message_{idx}")
    if total_chars > max_total_chars:
        errors.append(f"total_chars_exceeded:{total_chars}>{max_total_chars}")
    if len(norm["tools"]) > int(limits["max_tools"]):
        errors.append(f"tool_count_exceeded:{len(norm['tools'])}>{limits['max_tools']}")
    _, param_warnings = _clamp_params(norm["params"], schema_format)
    warnings.extend(param_warnings)

    return {
        "valid": len(errors) == 0,
        "format": schema_format,
        "message_count": len(norm["messages"]),
        "tool_count": len(norm["tools"]),
        "total_chars": total_chars,
        "errors": errors,
        "warnings": warnings,
    }


def translate_payload(
    source_format: str,
    target_format: str,
    payload: dict[str, Any],
    *,
    clamp_params: bool = True,
) -> dict[str, Any]:
    """Translate a payload between supported LLM provider formats."""
    if source_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported source_format: {source_format!r}")
    if target_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported target_format: {target_format!r}")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")

    norm = _to_normalized(source_format, payload)
    warnings: list[str] = []
    if clamp_params:
        norm["params"], warnings = _clamp_params(norm["params"], target_format)
    converted = _from_normalized(norm, target_format)
    return {
        "source_format": source_format,
        "target_format": target_format,
        "warnings": warnings,
        "payload": converted,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "translate_payload":
            return {
                "ok": True,
                "result": translate_payload(
                    str(args["source_format"]),
                    str(args["target_format"]),
                    args["payload"],
                    clamp_params=bool(args.get("clamp_params", True)),
                ),
            }
        if tool_name == "validate_payload":
            return {
                "ok": True,
                "result": validate_payload(
                    str(args["format"]),
                    args["payload"],
                    max_total_chars=int(args.get("max_total_chars", 200000)),
                ),
            }
        if tool_name == "list_provider_limits":
            return {"ok": True, "result": {"providers": PROVIDER_LIMITS}}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Prompt Schema Adapter")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(parsed.tool, args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
