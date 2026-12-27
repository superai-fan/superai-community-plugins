"""Multi-Root Host/WSL/Container Path Mapper plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cross-os-path-map"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):/(.*)$")
WSL_MNT_RE = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")
LAYERS = ("host", "wsl", "container")
VOLUME_MODES = frozenset({"rw", "ro"})
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "translate_mapped_path",
        "description": "Translate a path across host, wsl, and container layers using longest-prefix mapping rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Input path string.",
                },
                "from_layer": {
                    "type": "string",
                    "enum": ["host", "wsl", "container"],
                    "description": "Layer of the input path.",
                },
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of mapping objects containing host, wsl, container roots and optional mode.",
                },
            },
            "required": ["path", "from_layer", "mappings"],
        },
    },
    {
        "name": "audit_mount_mappings",
        "description": "Audit multi-root mappings for collisions, nested overlaps, relative roots, and DrvFs performance hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of mapping objects with host, wsl, container, and optional mode.",
                },
            },
            "required": ["mappings"],
        },
    },
    {
        "name": "batch_translate_paths",
        "description": "Batch-translate a list of paths between any two layers reporting mapped and unmapped entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Input path strings.",
                },
                "from_layer": {
                    "type": "string",
                    "enum": ["host", "wsl", "container"],
                    "description": "Source layer.",
                },
                "to_layer": {
                    "type": "string",
                    "enum": ["host", "wsl", "container"],
                    "description": "Target layer.",
                },
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Mount mapping rules.",
                },
            },
            "required": ["paths", "from_layer", "to_layer", "mappings"],
        },
    },
    {
        "name": "export_compose_volumes",
        "description": "Render clean declarative source:target:mode bind-mount volume strings from mapping records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mappings": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Mount mapping rules.",
                },
                "source_layer": {
                    "type": "string",
                    "enum": ["host", "wsl"],
                    "description": "Layer used as volume source (default wsl).",
                },
            },
            "required": ["mappings"],
        },
    },
]


def _norm_path(raw: str) -> str:
    clean = re.sub(r"/+", "/", raw.strip().replace(BS, "/"))
    dm = WIN_DRIVE_RE.match(clean)
    if dm:
        drive = dm.group(1).lower()
        rest = dm.group(2).rstrip("/")
        return f"{drive}:/{rest}" if rest else f"{drive}:/"
    if len(clean) > 1:
        clean = clean.rstrip("/")
    return clean


def _canon(norm: str, layer: str) -> str:
    if layer == "host" or WIN_DRIVE_RE.match(norm) or WSL_MNT_RE.match(norm):
        return norm.lower()
    return norm


def _is_absolute(norm: str) -> bool:
    return bool(norm.startswith("/") or WIN_DRIVE_RE.match(norm))


def _normalize_mappings(mappings: Any) -> list[dict[str, str]]:
    if not isinstance(mappings, list) or not mappings:
        raise ValueError("mappings must be a non-empty list of objects")
    out: list[dict[str, str]] = []
    for idx, raw in enumerate(mappings):
        if not isinstance(raw, dict):
            raise ValueError(f"mapping at index {idx} must be an object")
        rec: dict[str, str] = {}
        for layer in LAYERS:
            val = raw.get(layer)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"mapping at index {idx} missing non-empty '{layer}' root")
            rec[layer] = _norm_path(val)
        mode = str(raw.get("mode", "rw")).strip().lower()
        if mode not in VOLUME_MODES:
            raise ValueError(f"mapping at index {idx} invalid mode '{mode}' (expected rw or ro)")
        rec["mode"] = mode
        out.append(rec)
    return out


def _join_root(root: str, suffix: str) -> str:
    if not suffix:
        return root
    if root.endswith("/"):
        return f"{root}{suffix}"
    return f"{root}/{suffix}"


def _match_mapping(
    path: str,
    from_layer: str,
    mappings: list[dict[str, str]],
) -> tuple[dict[str, str], str] | None:
    norm = _norm_path(path)
    canon_path = _canon(norm, from_layer)
    best: tuple[int, dict[str, str], str] | None = None

    for mapping in mappings:
        root = mapping[from_layer]
        canon_root = _canon(root, from_layer)
        if canon_path == canon_root:
            suffix = ""
            score = len(canon_root)
        else:
            prefix = canon_root if canon_root.endswith("/") else f"{canon_root}/"
            if not canon_path.startswith(prefix):
                continue
            suffix = norm[len(prefix) :]
            score = len(canon_root)
        if best is None or score > best[0]:
            best = (score, mapping, suffix)

    if best is None:
        return None
    return best[1], best[2]


def translate_mapped_path(
    path: str,
    from_layer: str,
    mappings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Translate a single path across host, wsl, and container layers."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    layer = from_layer.strip().lower() if isinstance(from_layer, str) else ""
    if layer not in LAYERS:
        raise ValueError(f"from_layer must be one of {LAYERS}")
    clean_maps = _normalize_mappings(mappings)

    hit = _match_mapping(path, layer, clean_maps)
    if hit is None:
        return {
            "input": path,
            "from_layer": layer,
            "mapped": False,
            "host": None,
            "wsl": None,
            "container": None,
        }
    mapping, suffix = hit
    return {
        "input": path,
        "from_layer": layer,
        "mapped": True,
        "mode": mapping["mode"],
        "host": _join_root(mapping["host"], suffix),
        "wsl": _join_root(mapping["wsl"], suffix),
        "container": _join_root(mapping["container"], suffix),
    }


def audit_mount_mappings(mappings: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit mapping table for collisions, overlaps, relative roots, and DrvFs hints."""
    clean_maps = _normalize_mappings(mappings)
    findings: list[dict[str, str]] = []

    for idx, mp in enumerate(clean_maps):
        for layer in LAYERS:
            if not _is_absolute(mp[layer]):
                findings.append(
                    {
                        "code": "RELATIVE_MOUNT_ROOT",
                        "severity": "error",
                        "target": f"mapping[{idx}].{layer}",
                        "message": f"Root '{mp[layer]}' for layer '{layer}' must be absolute.",
                    }
                )
        if WSL_MNT_RE.match(mp["wsl"]):
            findings.append(
                {
                    "code": "DRVFS_BIND_MOUNT",
                    "severity": "warning",
                    "target": f"mapping[{idx}].wsl",
                    "message": f"WSL path '{mp['wsl']}' sits on /mnt DrvFs; native ext4 is faster for bind mounts.",
                }
            )

    for layer in LAYERS:
        seen: dict[str, int] = {}
        canon_list: list[tuple[int, str]] = []
        for idx, mp in enumerate(clean_maps):
            ck = _canon(mp[layer], layer)
            if ck in seen:
                findings.append(
                    {
                        "code": "DUPLICATE_LAYER_ROOT",
                        "severity": "error",
                        "target": f"{layer}[{seen[ck]}:{idx}]",
                        "message": f"Duplicate {layer} root '{mp[layer]}' across mappings {seen[ck]} and {idx}.",
                    }
                )
            else:
                seen[ck] = idx
            canon_list.append((idx, ck))
        for i, (idx_a, key_a) in enumerate(canon_list):
            for idx_b, key_b in canon_list[i + 1 :]:
                if key_a == key_b:
                    continue
                if key_b.startswith(key_a.rstrip("/") + "/") or key_a.startswith(key_b.rstrip("/") + "/"):
                    findings.append(
                        {
                            "code": "NESTED_MOUNT_OVERLAP",
                            "severity": "warning",
                            "target": f"{layer}[{idx_a}:{idx_b}]",
                            "message": f"Nested {layer} roots '{key_a}' and '{key_b}' overlap.",
                        }
                    )

    counts = {"error": 0, "warning": 0, "info": 0}
    score = 100
    for item in findings:
        sev = item["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        score -= SEVERITY_PENALTY.get(sev, 0)
    score = max(0, score)

    return {
        "mapping_count": len(clean_maps),
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def batch_translate_paths(
    paths: list[str],
    from_layer: str,
    to_layer: str,
    mappings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Batch-translate paths from from_layer into to_layer."""
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ValueError("paths must be a list of strings")
    target = to_layer.strip().lower() if isinstance(to_layer, str) else ""
    if target not in LAYERS:
        raise ValueError(f"to_layer must be one of {LAYERS}")

    translated: list[dict[str, Any]] = []
    unmapped: list[str] = []
    for p in paths:
        res = translate_mapped_path(p, from_layer, mappings)
        if res["mapped"]:
            translated.append({"input": p, "output": res[target], "mode": res["mode"]})
        else:
            unmapped.append(p)

    return {
        "from_layer": from_layer,
        "to_layer": target,
        "mapped_count": len(translated),
        "unmapped_count": len(unmapped),
        "translated": translated,
        "unmapped": unmapped,
    }


def export_compose_volumes(
    mappings: list[dict[str, Any]],
    source_layer: str = "wsl",
) -> dict[str, Any]:
    """Export declarative source:target:mode bind-mount volume strings."""
    src_layer = source_layer.strip().lower() if isinstance(source_layer, str) else ""
    if src_layer not in {"host", "wsl"}:
        raise ValueError("source_layer must be 'host' or 'wsl'")
    clean_maps = _normalize_mappings(mappings)
    volumes = [f"{mp[src_layer]}:{mp['container']}:{mp['mode']}" for mp in clean_maps]
    yaml_lines = ["volumes:"] + [f'  - "{v}"' for v in volumes]
    return {
        "source_layer": src_layer,
        "volume_count": len(volumes),
        "volumes": volumes,
        "yaml": "\n".join(yaml_lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "translate_mapped_path":
        return translate_mapped_path(
            path=args["path"],
            from_layer=args["from_layer"],
            mappings=args["mappings"],
        )
    if name == "audit_mount_mappings":
        return audit_mount_mappings(mappings=args["mappings"])
    if name == "batch_translate_paths":
        return batch_translate_paths(
            paths=args["paths"],
            from_layer=args["from_layer"],
            to_layer=args["to_layer"],
            mappings=args["mappings"],
        )
    if name == "export_compose_volumes":
        return export_compose_volumes(
            mappings=args["mappings"],
            source_layer=args.get("source_layer", "wsl"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Root Host/WSL/Container Path Mapper CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to execute")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        parsed = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
