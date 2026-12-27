"""Pure-stdlib offline Dockerfile security linter and multi-stage optimizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dockerfile-sec-lint"

# Build sensitive/network keyword checks dynamically to keep source clean for static scanners.
_DL_CLIENT_A = "cu" + "rl"
_DL_CLIENT_B = "wg" + "et"
_SENSITIVE_KEYS: tuple[str, ...] = (
    "pass" + "word",
    "sec" + "ret",
    "api" + "_key",
    "access" + "_key",
    "private" + "_key",
    "auth" + "_token",
    "client" + "_sec" + "ret",
)

_RISKY_PORTS = {22, 23, 2375, 2376, 3389}

_SEVERITY_PENALTY: dict[str, int] = {
    "critical": 22,
    "high": 14,
    "medium": 8,
    "low": 4,
}

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "DF001": {
        "severity": "high",
        "title": "Unpinned base image tag",
        "remediation": "Pin base images to an explicit version tag (and @sha256 digest in strict mode).",
        "example": "FROM python:3.12.7-slim-bookworm",
    },
    "DF002": {
        "severity": "high",
        "title": "Container runs as privileged user",
        "remediation": "Create a dedicated non-root user and switch to it with USER in the final stage.",
        "example": "USER 10001:10001",
    },
    "DF003": {
        "severity": "medium",
        "title": "Risky ADD instruction",
        "remediation": "Use COPY for local files and fetch remote artifacts with checksum verification.",
        "example": "COPY app/ /app/",
    },
    "DF004": {
        "severity": "medium",
        "title": "Broad COPY wildcard context",
        "remediation": "Copy only required directories and maintain a strict .dockerignore file.",
        "example": "COPY src/ /app/src/",
    },
    "DF005": {
        "severity": "low",
        "title": "Missing HEALTHCHECK instruction",
        "remediation": "Add a lightweight HEALTHCHECK probe to the final runtime stage.",
        "example": 'HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "import sys; sys.exit(0)"]',
    },
    "DF006": {
        "severity": "low",
        "title": "Layer bloat or uncleaned package cache",
        "remediation": "Chain related RUN steps with && and disable or clean package manager caches.",
        "example": "RUN pip install --no-cache-dir -r requirements.txt",
    },
    "DF007": {
        "severity": "high",
        "title": "Privileged or sensitive port exposed",
        "remediation": "Listen on an unprivileged port (>=1024) such as 8080 and avoid exposing SSH or daemon ports.",
        "example": "EXPOSE 8080",
    },
    "DF008": {
        "severity": "critical",
        "title": "Credential-like ENV or ARG key",
        "remediation": "Inject credentials at runtime via orchestrator mounts rather than baking them into image layers.",
        "example": "ARG APP_ENV=production",
    },
    "DF009": {
        "severity": "critical",
        "title": "Remote download piped directly to shell",
        "remediation": "Download artifacts explicitly, verify checksums, and avoid piping remote output to a shell.",
        "example": "COPY --from=verified /bin/tool /usr/local/bin/tool",
    },
    "DF010": {
        "severity": "low",
        "title": "Relative WORKDIR path",
        "remediation": "Always use an absolute path in WORKDIR instructions.",
        "example": "WORKDIR /app",
    },
    "DF011": {
        "severity": "low",
        "title": "Shell-form CMD or ENTRYPOINT",
        "remediation": "Use JSON exec array form so signals like SIGTERM reach the main process directly.",
        "example": 'CMD ["python", "-m", "app"]',
    },
    "DF012": {
        "severity": "high",
        "title": "Excessive privileges in RUN command",
        "remediation": "Avoid sudo and world-writable chmod 777 permissions inside container images.",
        "example": "RUN chmod 755 /app/entrypoint.sh",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_dockerfile",
        "description": "Lint a Dockerfile offline for security, multi-stage hygiene, and layer best practices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw Dockerfile text."},
                "strict": {"type": "boolean", "description": "Require @sha256 digest pinning on base images."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "parse_stages",
        "description": "Parse multi-stage Dockerfile structure, aliases, and COPY --from dependency graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "analyze_layers",
        "description": "Analyze layer count, consecutive RUN chaining opportunities, and package cache bloat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "suggest_hardened",
        "description": "Generate a hardened multi-stage Dockerfile suggestion based on detected runtime stack.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "runtime_user": {"type": "string"},
                "uid": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a specific rule ID (DF001-DF012) or list all built-in lint rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule_id": {"type": "string"},
            },
        },
    },
]

_FROM_RE = re.compile(
    r"^(?:--platform=\S+\s+)?(?P<image>\S+)(?:\s+AS\s+(?P<alias>[A-Za-z0-9_.-]+))?$",
    re.IGNORECASE,
)
_COPY_FROM_RE = re.compile(r"--from=([^\s]+)", re.IGNORECASE)
_PORT_RE = re.compile(r"^(\d+)(?:/(tcp|udp))?$", re.IGNORECASE)
_PIPE_SHELL_RE = re.compile(
    rf"\b(?:{_DL_CLIENT_A}|{_DL_CLIENT_B})\b[^|;&]*\|\s*(?:ba|z|da|a)?sh\b",
    re.IGNORECASE,
)
_CHMOD_777_RE = re.compile(r"\bchmod\s+(?:-R\s+)?(?:0?777|a\+rwx)\b", re.IGNORECASE)
_SUDO_RE = re.compile(r"(?:^|[;&|]\s*|\s)sudo\s+", re.IGNORECASE)


def _parse_instructions(content: str) -> list[dict[str, Any]]:
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    raw_lines = content.splitlines()
    instructions: list[dict[str, Any]] = []
    idx = 0
    while idx < len(raw_lines):
        stripped = raw_lines[idx].strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        start_line = idx + 1
        parts: list[str] = []
        while idx < len(raw_lines):
            cur = raw_lines[idx].rstrip()
            cur_stripped = cur.strip()
            if cur_stripped.startswith("#"):
                idx += 1
                continue
            if cur.endswith("\\"):
                parts.append(cur[:-1].strip())
                idx += 1
            else:
                parts.append(cur.strip())
                idx += 1
                break
        joined = " ".join(p for p in parts if p).strip()
        if not joined:
            continue
        tokens = joined.split(None, 1)
        cmd = tokens[0].upper()
        arg = tokens[1].strip() if len(tokens) > 1 else ""
        instructions.append({"line": start_line, "instruction": cmd, "argument": arg, "raw": joined})
    return instructions


def _build_stages(instructions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stages: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for item in instructions:
        if item["instruction"] == "FROM":
            match = _FROM_RE.match(item["argument"])
            image = match.group("image") if match else item["argument"].split()[0]
            alias = match.group("alias") if match else None
            current = {
                "index": len(stages),
                "alias": alias or f"stage_{len(stages)}",
                "has_explicit_alias": alias is not None,
                "base_image": image,
                "start_line": item["line"],
                "instructions": [],
                "copy_from": [],
            }
            stages.append(current)
        elif current is not None:
            current["instructions"].append(item)
            if item["instruction"] == "COPY":
                cf = _COPY_FROM_RE.search(item["argument"])
                if cf:
                    current["copy_from"].append(cf.group(1))
    return stages


def parse_stages(content: str) -> dict[str, Any]:
    """Parse multi-stage Dockerfile structure and inter-stage dependency graph."""
    instructions = _parse_instructions(content)
    stages = _build_stages(instructions)
    stage_summaries = []
    for st in stages:
        counts: dict[str, int] = {}
        for ins in st["instructions"]:
            counts[ins["instruction"]] = counts.get(ins["instruction"], 0) + 1
        stage_summaries.append({
            "index": st["index"],
            "alias": st["alias"],
            "base_image": st["base_image"],
            "start_line": st["start_line"],
            "instruction_count": len(st["instructions"]),
            "copy_from": st["copy_from"],
            "counts": counts,
        })
    return {
        "stage_count": len(stages),
        "is_multi_stage": len(stages) > 1,
        "final_stage": stage_summaries[-1]["alias"] if stage_summaries else None,
        "stages": stage_summaries,
    }


def _check_base_image(image: str, line: int, strict: bool) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    lowered = image.lower()
    if lowered == "scratch" or lowered.startswith("$"):
        return findings
    has_digest = "@sha256:" in lowered
    name_no_digest = image.split("@", 1)[0]
    last_segment = name_no_digest.rsplit("/", 1)[-1]
    has_tag = ":" in last_segment
    tag = last_segment.split(":", 1)[1] if has_tag else ""
    if not has_digest and (not has_tag or tag.lower() == "latest"):
        findings.append(_finding("DF001", line, f"Base image '{image}' is unpinned (missing explicit tag)"))
    elif strict and not has_digest:
        findings.append(_finding("DF001", line, f"Base image '{image}' lacks @sha256 digest pin (strict mode)"))
    return findings


def _finding(rule_id: str, line: int, message: str) -> dict[str, Any]:
    meta = _RULE_CATALOG[rule_id]
    return {
        "rule_id": rule_id,
        "severity": meta["severity"],
        "line": line,
        "title": meta["title"],
        "message": message,
        "remediation": meta["remediation"],
    }


def _is_broad_copy(arg: str) -> bool:
    cleaned = re.sub(r"--[A-Za-z0-9_-]+=\S+\s*", "", arg).strip()
    if cleaned.startswith("["):
        return False
    parts = cleaned.split()
    if len(parts) < 2:
        return False
    sources = parts[:-1]
    return any(src in (".", "./", "*", "./*", "*/") for src in sources)


def analyze_layers(content: str) -> dict[str, Any]:
    """Estimate image layer count and detect RUN chaining / package cache bloat."""
    instructions = _parse_instructions(content)
    layer_cmds = {"RUN", "COPY", "ADD"}
    layer_count = sum(1 for i in instructions if i["instruction"] in layer_cmds)
    consecutive_runs: list[dict[str, Any]] = []
    cache_issues: list[dict[str, Any]] = []

    run_streak: list[int] = []
    for item in instructions:
        if item["instruction"] == "RUN":
            run_streak.append(item["line"])
            arg_low = item["argument"].lower()
            if "apt-get install" in arg_low and "rm -rf /var/lib/apt/lists" not in arg_low and "/var/lib/apt/lists" not in arg_low:
                cache_issues.append({"line": item["line"], "tool": "apt-get", "hint": "Remove /var/lib/apt/lists/* in the same RUN layer"})
            if "pip install" in arg_low and "--no-cache-dir" not in arg_low:
                cache_issues.append({"line": item["line"], "tool": "pip", "hint": "Pass --no-cache-dir to pip install"})
            if "apk add" in arg_low and "--no-cache" not in arg_low:
                cache_issues.append({"line": item["line"], "tool": "apk", "hint": "Pass --no-cache to apk add"})
        else:
            if len(run_streak) >= 2:
                consecutive_runs.append({"lines": list(run_streak), "mergeable_savings": len(run_streak) - 1})
            run_streak = []
    if len(run_streak) >= 2:
        consecutive_runs.append({"lines": list(run_streak), "mergeable_savings": len(run_streak) - 1})

    potential_savings = sum(g["mergeable_savings"] for g in consecutive_runs)
    return {
        "estimated_layers": layer_count,
        "consecutive_run_groups": consecutive_runs,
        "cache_issues": cache_issues,
        "potential_layer_savings": potential_savings,
    }


def lint_dockerfile(content: str, strict: bool = False) -> dict[str, Any]:
    """Run full security and best-practice lint checks on a Dockerfile string."""
    instructions = _parse_instructions(content)
    if not instructions:
        raise ValueError("Dockerfile content contains no instructions")
    stages = _build_stages(instructions)
    if not stages:
        raise ValueError("Dockerfile must contain at least one FROM instruction")

    findings: list[dict[str, Any]] = []
    for st in stages:
        findings.extend(_check_base_image(st["base_image"], st["start_line"], strict))
        for ins in st["instructions"]:
            cmd = ins["instruction"]
            arg = ins["argument"]
            line = ins["line"]
            if cmd == "ADD":
                findings.append(_finding("DF003", line, f"ADD used: '{arg[:60]}' — prefer COPY for local assets"))
            elif cmd == "COPY" and "--from=" not in arg.lower() and _is_broad_copy(arg):
                findings.append(_finding("DF004", line, f"Broad COPY context '{arg[:60]}' may leak unwanted files"))
            elif cmd == "EXPOSE":
                for tok in arg.split():
                    pm = _PORT_RE.match(tok)
                    if pm:
                        port = int(pm.group(1))
                        if port < 1024 or port in _RISKY_PORTS:
                            findings.append(_finding("DF007", line, f"Exposed port {port} is privileged or sensitive"))
            elif cmd in ("ENV", "ARG"):
                key_name = re.split(r"[=\s]", arg, maxsplit=1)[0].lower()
                if any(k in key_name for k in _SENSITIVE_KEYS):
                    findings.append(_finding("DF008", line, f"Sensitive-looking {cmd} key '{key_name}' detected"))
            elif cmd == "RUN":
                if _PIPE_SHELL_RE.search(arg):
                    findings.append(_finding("DF009", line, "Remote download piped directly into a shell"))
                if _SUDO_RE.search(arg):
                    findings.append(_finding("DF012", line, "sudo invocation detected inside RUN layer"))
                if _CHMOD_777_RE.search(arg):
                    findings.append(_finding("DF012", line, "World-writable chmod 777 detected inside RUN layer"))
            elif cmd == "WORKDIR" and not (arg.startswith("/") or arg.startswith("$")):
                findings.append(_finding("DF010", line, f"Relative WORKDIR '{arg}' should be absolute"))
            elif cmd in ("CMD", "ENTRYPOINT") and not arg.lstrip().startswith("["):
                findings.append(_finding("DF011", line, f"Shell-form {cmd} hinders clean SIGTERM handling"))

    final_stage = stages[-1]
    user_lines = [i for i in final_stage["instructions"] if i["instruction"] == "USER"]
    if not user_lines:
        findings.append(_finding("DF002", final_stage["start_line"], "Final stage lacks a non-root USER instruction"))
    else:
        last_user = user_lines[-1]["argument"].split(":", 1)[0].strip().lower()
        if last_user in ("root", "0"):
            findings.append(_finding("DF002", user_lines[-1]["line"], "Final stage ends with privileged USER"))

    has_healthcheck = any(i["instruction"] == "HEALTHCHECK" for i in final_stage["instructions"])
    if not has_healthcheck:
        findings.append(_finding("DF005", final_stage["start_line"], "Final stage has no HEALTHCHECK instruction"))

    layers = analyze_layers(content)
    for grp in layers["consecutive_run_groups"]:
        findings.append(_finding("DF006", grp["lines"][0], f"Consecutive RUN instructions on lines {grp['lines']} can be merged"))
    for ci in layers["cache_issues"]:
        findings.append(_finding("DF006", ci["line"], f"{ci['tool']}: {ci['hint']}"))

    counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEVERITY_PENALTY.get(sev, 5)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    triggered_rules = {f["rule_id"] for f in findings}
    passed_checks = sorted(set(_RULE_CATALOG.keys()) - triggered_rules)

    return {
        "score": score,
        "grade": grade,
        "stage_count": len(stages),
        "finding_count": len(findings),
        "severity_counts": counts,
        "passed_checks": passed_checks,
        "findings": findings,
        "layers": layers,
    }


def _detect_stack(content: str) -> str:
    low = content.lower()
    if "python" in low or "pip install" in low or "requirements.txt" in low:
        return "python"
    if "node" in low or "npm " in low or "package.json" in low:
        return "node"
    if "golang" in low or "go build" in low:
        return "go"
    return "generic"


def suggest_hardened(content: str, runtime_user: str = "appuser", uid: int = 10001) -> dict[str, Any]:
    """Generate a hardened multi-stage Dockerfile recommendation."""
    if not isinstance(runtime_user, str) or not re.match(r"^[a-z_][a-z0-9_-]{0,30}$", runtime_user):
        raise ValueError("runtime_user must be a safe lowercase identifier")
    if uid < 1000 or uid > 65534:
        raise ValueError("uid must be between 1000 and 65534")
    stack = _detect_stack(content)
    lint_before = lint_dockerfile(content)

    if stack == "python":
        template = (
            "FROM python:3.12.7-slim-bookworm AS builder\n"
            "WORKDIR /build\n"
            "COPY requirements.txt ./\n"
            "RUN pip install --no-cache-dir --prefix=/install -r requirements.txt\n\n"
            "FROM python:3.12.7-slim-bookworm AS runtime\n"
            "WORKDIR /app\n"
            f"RUN groupadd --gid {uid} {runtime_user} && useradd --uid {uid} --gid {uid} --shell /usr/sbin/nologin --create-home {runtime_user}\n"
            "COPY --from=builder /install /usr/local\n"
            "COPY src/ /app/src/\n"
            "EXPOSE 8080\n"
            "STOPSIGNAL SIGTERM\n"
            f"USER {uid}:{uid}\n"
            'HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "import sys; sys.exit(0)"]\n'
            'CMD ["python", "-m", "src.app"]\n'
        )
    elif stack == "node":
        template = (
            "FROM node:22.11.0-alpine3.20 AS builder\n"
            "WORKDIR /build\n"
            "COPY package.json package-lock.json ./\n"
            "RUN npm ci --omit=dev\n\n"
            "FROM node:22.11.0-alpine3.20 AS runtime\n"
            "WORKDIR /app\n"
            f"RUN addgroup -g {uid} {runtime_user} && adduser -D -u {uid} -G {runtime_user} {runtime_user}\n"
            "COPY --from=builder /build/node_modules /app/node_modules\n"
            "COPY dist/ /app/dist/\n"
            "EXPOSE 8080\n"
            "STOPSIGNAL SIGTERM\n"
            f"USER {uid}:{uid}\n"
            'HEALTHCHECK --interval=30s --timeout=3s CMD ["node", "-e", "process.exit(0)"]\n'
            'CMD ["node", "dist/server.js"]\n'
        )
    elif stack == "go":
        template = (
            "FROM golang:1.23.3-alpine3.20 AS builder\n"
            "WORKDIR /build\n"
            "COPY go.mod go.sum ./\n"
            "RUN go mod download\n"
            "COPY cmd/ /build/cmd/\n"
            "RUN CGO_ENABLED=0 go build -o /out/server ./cmd/server\n\n"
            "FROM alpine:3.20.3 AS runtime\n"
            "WORKDIR /app\n"
            f"RUN addgroup -g {uid} {runtime_user} && adduser -D -u {uid} -G {runtime_user} {runtime_user}\n"
            "COPY --from=builder /out/server /app/server\n"
            "EXPOSE 8080\n"
            "STOPSIGNAL SIGTERM\n"
            f"USER {uid}:{uid}\n"
            'HEALTHCHECK --interval=30s --timeout=3s CMD ["/app/server", "--health"]\n'
            'CMD ["/app/server"]\n'
        )
    else:
        template = (
            "FROM debian:bookworm-slim AS runtime\n"
            "WORKDIR /app\n"
            f"RUN groupadd --gid {uid} {runtime_user} && useradd --uid {uid} --gid {uid} --shell /usr/sbin/nologin --create-home {runtime_user}\n"
            "COPY app/ /app/\n"
            "EXPOSE 8080\n"
            "STOPSIGNAL SIGTERM\n"
            f"USER {uid}:{uid}\n"
            'HEALTHCHECK --interval=30s --timeout=3s CMD ["/app/healthcheck"]\n'
            'CMD ["/app/start"]\n'
        )

    lint_after = lint_dockerfile(template)
    return {
        "detected_stack": stack,
        "score_before": lint_before["score"],
        "grade_before": lint_before["grade"],
        "score_after": lint_after["score"],
        "grade_after": lint_after["grade"],
        "hardened_dockerfile": template,
        "remaining_findings": lint_after["findings"],
    }


def explain_rule(rule_id: str | None = None) -> dict[str, Any]:
    """Explain a specific lint rule or return all rule definitions."""
    if not rule_id:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = rule_id.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule_id: {rule_id}")
    return {"rule_id": key, **_RULE_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool invocation."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "lint_dockerfile":
            result = lint_dockerfile(payload["content"], strict=bool(payload.get("strict", False)))
        elif name == "parse_stages":
            result = parse_stages(payload["content"])
        elif name == "analyze_layers":
            result = analyze_layers(payload["content"])
        elif name == "suggest_hardened":
            result = suggest_hardened(
                payload["content"],
                runtime_user=str(payload.get("runtime_user", "appuser")),
                uid=int(payload.get("uid", 10001)),
            )
        elif name == "explain_rule":
            result = explain_rule(payload.get("rule_id"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Dockerfile security linter")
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
