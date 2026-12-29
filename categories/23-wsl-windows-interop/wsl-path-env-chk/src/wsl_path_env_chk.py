"""Cross-OS PYTHONPATH & Virtualenv Auditor plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-wsl-path-env-chk"

BS = chr(92)
WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[/]")
WSL_MNT_RE = re.compile(r"^/mnt/[a-zA-Z](?:/|$)")
STDLIB_NAMES: frozenset[str] = frozenset(sys.stdlib_module_names)
RUNTIMES = ("wsl", "linux", "windows")
SEVERITY_PENALTY = {"error": 22, "warning": 8, "info": 2}


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_python_env",
        "description": "Audit a declarative Python env snapshot (runtime_os, venv_path, python_path, sys_path) for cross-OS contamination.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "runtime_os": {
                    "type": "string",
                    "enum": ["wsl", "linux", "windows"],
                    "description": "Target runtime environment (default wsl).",
                },
                "venv_path": {
                    "type": "string",
                    "description": "Optional active virtualenv root path.",
                },
                "python_path": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional PYTHONPATH directory entries.",
                },
                "sys_path": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional sys.path entries snapshot.",
                },
                "local_modules": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional local module filenames to check for stdlib shadowing.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "detect_stdlib_shadows",
        "description": "Detect local Python filenames or module names that shadow Python 3.12 standard library modules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modules": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of local filenames or module names.",
                },
            },
            "required": ["modules"],
        },
    },
    {
        "name": "compare_py_envs",
        "description": "Compare two Python environment snapshots (e.g. Windows host vs WSL) for version drift and shared-venv hazards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "env_a": {
                    "type": "object",
                    "description": "First environment snapshot.",
                },
                "env_b": {
                    "type": "object",
                    "description": "Second environment snapshot.",
                },
            },
            "required": ["env_a", "env_b"],
        },
    },
    {
        "name": "suggest_clean_pythonpath",
        "description": "Build a deduplicated, native-first PYTHONPATH export value removing empty, relative, or cross-OS entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Candidate PYTHONPATH entries.",
                },
                "runtime_os": {
                    "type": "string",
                    "enum": ["wsl", "linux", "windows"],
                    "description": "Target runtime environment (default wsl).",
                },
            },
            "required": ["entries"],
        },
    },
]


def _norm(raw: str) -> str:
    return re.sub(r"/+", "/", raw.strip().replace(BS, "/")).rstrip("/") or ("/" if raw.strip().startswith("/") else "")


def _is_win_path(norm: str) -> bool:
    return bool(WIN_DRIVE_RE.match(norm))


def _is_drvfs(norm: str) -> bool:
    return bool(WSL_MNT_RE.match(norm))


def _venv_layout_hint(norm: str) -> str:
    low = norm.lower()
    if "/scripts/" in low or low.endswith("/scripts"):
        return "windows"
    if "/bin/" in low or low.endswith("/bin"):
        return "posix"
    return "neutral"


def _module_stem(raw: str) -> str:
    norm = raw.strip().replace(BS, "/")
    base = norm.rsplit("/", 1)[-1]
    if base.endswith(".py"):
        base = base[:-3]
    if "." in base:
        base = base.split(".", 1)[0]
    return base


def detect_stdlib_shadows(modules: list[str]) -> dict[str, Any]:
    """Check candidate local module names against sys.stdlib_module_names."""
    if not isinstance(modules, list) or not all(isinstance(m, str) for m in modules):
        raise ValueError("modules must be a list of strings")

    shadowed: list[dict[str, str]] = []
    safe: list[str] = []
    for raw in modules:
        stem = _module_stem(raw)
        if not stem or stem == "__init__":
            continue
        if stem in STDLIB_NAMES:
            shadowed.append({"input": raw, "module": stem})
        else:
            safe.append(raw)

    return {
        "checked_count": len(shadowed) + len(safe),
        "shadow_count": len(shadowed),
        "shadowed": shadowed,
        "safe": safe,
        "status": "pass" if not shadowed else "fail",
    }


def _audit_entry_list(
    entries: list[str],
    label: str,
    runtime_os: str,
    findings: list[dict[str, str]],
) -> None:
    seen: dict[str, int] = {}
    for idx, raw in enumerate(entries):
        if not isinstance(raw, str):
            raise ValueError(f"{label} entries must be strings")
        if not raw.strip():
            findings.append(
                {
                    "code": "EMPTY_PATH_ENTRY",
                    "severity": "warning",
                    "target": f"{label}[{idx}]",
                    "message": f"Empty entry in {label} imports from current working directory.",
                }
            )
            continue
        norm = _norm(raw)
        if runtime_os in {"wsl", "linux"}:
            if _is_win_path(norm):
                findings.append(
                    {
                        "code": "CROSS_OS_PATH_LEAK",
                        "severity": "error",
                        "target": f"{label}[{idx}]",
                        "message": f"Windows path '{norm}' leaked into {runtime_os} {label}.",
                    }
                )
            elif _is_drvfs(norm):
                findings.append(
                    {
                        "code": "DRVFS_IMPORT_PATH",
                        "severity": "warning",
                        "target": f"{label}[{idx}]",
                        "message": f"DrvFs path '{norm}' in {label} degrades Python import performance.",
                    }
                )
            if not norm.startswith("/"):
                findings.append(
                    {
                        "code": "RELATIVE_IMPORT_PATH",
                        "severity": "warning",
                        "target": f"{label}[{idx}]",
                        "message": f"Relative path '{raw}' in {label} behaves inconsistently across working dirs.",
                    }
                )
        else:
            if norm.startswith("/") and not norm.startswith("//"):
                findings.append(
                    {
                        "code": "CROSS_OS_PATH_LEAK",
                        "severity": "error",
                        "target": f"{label}[{idx}]",
                        "message": f"POSIX path '{norm}' leaked into Windows {label}.",
                    }
                )
            if not (_is_win_path(norm) or norm.startswith("/")):
                findings.append(
                    {
                        "code": "RELATIVE_IMPORT_PATH",
                        "severity": "warning",
                        "target": f"{label}[{idx}]",
                        "message": f"Relative path '{raw}' in {label} behaves inconsistently across working dirs.",
                    }
                )
        if BS in raw:
            findings.append(
                {
                    "code": "BACKSLASH_SEPARATOR",
                    "severity": "info",
                    "target": f"{label}[{idx}]",
                    "message": f"Backslash separator found in {label} entry.",
                }
            )
        canon = norm.lower() if runtime_os == "windows" or _is_drvfs(norm) else norm
        if canon in seen:
            findings.append(
                {
                    "code": "DUPLICATE_PATH_ENTRY",
                    "severity": "info",
                    "target": f"{label}[{idx}]",
                    "message": f"Duplicate entry '{norm}' already present at index {seen[canon]}.",
                }
            )
        else:
            seen[canon] = idx


def audit_python_env(
    runtime_os: str = "wsl",
    venv_path: str | None = None,
    python_path: list[str] | None = None,
    sys_path: list[str] | None = None,
    local_modules: list[str] | None = None,
) -> dict[str, Any]:
    """Audit a declarative Python runtime snapshot for cross-OS issues."""
    rt = runtime_os.strip().lower() if isinstance(runtime_os, str) else ""
    if rt not in RUNTIMES:
        raise ValueError(f"runtime_os must be one of {RUNTIMES}")

    findings: list[dict[str, str]] = []
    if venv_path is not None and str(venv_path).strip():
        vn = _norm(str(venv_path))
        if rt in {"wsl", "linux"} and _is_win_path(vn):
            findings.append(
                {
                    "code": "CROSS_OS_VENV",
                    "severity": "error",
                    "target": "venv_path",
                    "message": f"Windows venv '{vn}' cannot be used inside {rt}.",
                }
            )
        elif rt in {"wsl", "linux"} and _is_drvfs(vn):
            findings.append(
                {
                    "code": "VENV_ON_DRVFS",
                    "severity": "warning",
                    "target": "venv_path",
                    "message": f"Virtualenv '{vn}' on /mnt DrvFs is slow and risks symlink issues.",
                }
            )
        elif rt == "windows" and vn.startswith("/"):
            findings.append(
                {
                    "code": "CROSS_OS_VENV",
                    "severity": "error",
                    "target": "venv_path",
                    "message": f"POSIX venv '{vn}' cannot be used inside native Windows.",
                }
            )
        layout = _venv_layout_hint(vn)
        if rt in {"wsl", "linux"} and layout == "windows":
            findings.append(
                {
                    "code": "VENV_LAYOUT_MISMATCH",
                    "severity": "error",
                    "target": "venv_path",
                    "message": "Windows 'Scripts/' layout detected inside POSIX runtime.",
                }
            )
        elif rt == "windows" and layout == "posix":
            findings.append(
                {
                    "code": "VENV_LAYOUT_MISMATCH",
                    "severity": "error",
                    "target": "venv_path",
                    "message": "POSIX 'bin/' layout detected inside Windows runtime.",
                }
            )

    if python_path is not None:
        if not isinstance(python_path, list):
            raise ValueError("python_path must be a list of strings")
        _audit_entry_list(python_path, "python_path", rt, findings)
    if sys_path is not None:
        if not isinstance(sys_path, list):
            raise ValueError("sys_path must be a list of strings")
        _audit_entry_list(sys_path, "sys_path", rt, findings)
    if local_modules is not None:
        shadow = detect_stdlib_shadows(local_modules)
        for item in shadow["shadowed"]:
            findings.append(
                {
                    "code": "STDLIB_MODULE_SHADOW",
                    "severity": "error",
                    "target": item["input"],
                    "message": f"Local module '{item['input']}' shadows stdlib module '{item['module']}'.",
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
        "runtime_os": rt,
        "score": score,
        "status": "pass" if counts["error"] == 0 else "fail",
        "counts": counts,
        "findings": findings,
    }


def compare_py_envs(env_a: dict[str, Any], env_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two Python runtime snapshots for version drift and shared-venv collisions."""
    if not isinstance(env_a, dict) or not isinstance(env_b, dict):
        raise ValueError("env_a and env_b must be JSON objects")

    issues: list[dict[str, str]] = []
    va = str(env_a.get("python_version", "")).strip()
    vb = str(env_b.get("python_version", "")).strip()
    if va and vb:
        ma = ".".join(va.split(".")[:2])
        mb = ".".join(vb.split(".")[:2])
        if ma != mb:
            issues.append(
                {
                    "code": "PYTHON_MINOR_MISMATCH",
                    "severity": "error",
                    "message": f"Minor Python version mismatch: {va} vs {vb}.",
                }
            )
        elif va != vb:
            issues.append(
                {
                    "code": "PYTHON_PATCH_DRIFT",
                    "severity": "info",
                    "message": f"Patch version drift: {va} vs {vb}.",
                }
            )

    os_a = str(env_a.get("runtime_os", "wsl")).strip().lower()
    os_b = str(env_b.get("runtime_os", "windows")).strip().lower()
    raw_va = str(env_a.get("venv_path", "")).strip()
    raw_vb = str(env_b.get("venv_path", "")).strip()
    if raw_va and raw_vb:
        na, nb = _norm(raw_va).lower(), _norm(raw_vb).lower()
        if na == nb and os_a != os_b:
            issues.append(
                {
                    "code": "SHARED_VENV_ACROSS_OS",
                    "severity": "error",
                    "message": "Both runtimes share the same venv_path; keep separate host and WSL venvs.",
                }
            )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "env_a_os": os_a,
        "env_b_os": os_b,
        "status": "pass" if errors == 0 else "fail",
        "issues": issues,
    }


def suggest_clean_pythonpath(
    entries: list[str],
    runtime_os: str = "wsl",
) -> dict[str, Any]:
    """Produce a deduplicated, native-first PYTHONPATH string."""
    if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
        raise ValueError("entries must be a list of strings")
    rt = runtime_os.strip().lower() if isinstance(runtime_os, str) else ""
    if rt not in RUNTIMES:
        raise ValueError(f"runtime_os must be one of {RUNTIMES}")

    native: list[str] = []
    drvfs: list[str] = []
    dropped: list[str] = []
    seen: set[str] = set()

    for raw in entries:
        if not raw.strip():
            dropped.append("<empty>")
            continue
        norm = _norm(raw)
        if rt in {"wsl", "linux"}:
            if _is_win_path(norm) or not norm.startswith("/"):
                dropped.append(raw)
                continue
        else:
            if norm.startswith("/") or not _is_win_path(norm):
                dropped.append(raw)
                continue
        key = norm.lower() if rt == "windows" or _is_drvfs(norm) else norm
        if key in seen:
            dropped.append(raw)
            continue
        seen.add(key)
        if rt in {"wsl", "linux"} and _is_drvfs(norm):
            drvfs.append(norm)
        else:
            native.append(norm)

    ordered = native + drvfs
    sep = ";" if rt == "windows" else ":"
    return {
        "runtime_os": rt,
        "entries": ordered,
        "dropped": dropped,
        "separator": sep,
        "value": sep.join(ordered),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_python_env":
        return audit_python_env(
            runtime_os=args.get("runtime_os", "wsl"),
            venv_path=args.get("venv_path"),
            python_path=args.get("python_path"),
            sys_path=args.get("sys_path"),
            local_modules=args.get("local_modules"),
        )
    if name == "detect_stdlib_shadows":
        return detect_stdlib_shadows(modules=args["modules"])
    if name == "compare_py_envs":
        return compare_py_envs(env_a=args["env_a"], env_b=args["env_b"])
    if name == "suggest_clean_pythonpath":
        return suggest_clean_pythonpath(
            entries=args["entries"],
            runtime_os=args.get("runtime_os", "wsl"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS PYTHONPATH & Virtualenv Auditor CLI")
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
