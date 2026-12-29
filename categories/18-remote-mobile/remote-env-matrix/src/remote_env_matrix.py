"""Multi-Host Fleet Inventory & Drift Auditor - stdlib only.

Compares declarative host/container inventory snapshots across environments,
detects package/env/port/runtime drift against a baseline or fleet majority,
masks sensitive env values, and builds ordered remediation plans.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-remote-env-matrix"

_MASK_TOKENS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL")
_RISKY_PORTS: dict[int, str] = {
    21: "FTP (unencrypted)",
    23: "Telnet (unencrypted)",
    3306: "MySQL exposed",
    5432: "PostgreSQL exposed",
    6379: "Redis exposed",
    27017: "MongoDB exposed",
}
_SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_fleet_drift",
        "description": "Detect runtime, package, env, and port drift across host snapshots against a baseline host or fleet majority.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hosts": {"type": "array", "description": "List of declarative host inventory snapshot objects."},
                "baseline_host": {"type": "string", "description": "Optional hostname to use as authoritative baseline."},
                "baseline": {"type": "object", "description": "Optional explicit baseline snapshot dictionary."},
                "ignore_env_keys": {"type": "array", "items": {"type": "string"}, "description": "Env keys excluded from drift comparison."},
            },
            "required": ["hosts"],
        },
    },
    {
        "name": "build_env_matrix",
        "description": "Build a host-by-dimension matrix across runtimes, packages, env keys (masked if sensitive), and exposed ports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hosts": {"type": "array", "description": "List of declarative host inventory snapshot objects."},
                "mask_sensitive": {"type": "boolean", "description": "Mask secret-like env values in matrix output (default true)."},
            },
            "required": ["hosts"],
        },
    },
    {
        "name": "build_remediation_plan",
        "description": "Generate an ordered, wave-grouped remediation plan to converge drifted hosts back to baseline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hosts": {"type": "array", "description": "List of declarative host inventory snapshot objects."},
                "baseline_host": {"type": "string", "description": "Optional baseline hostname."},
                "baseline": {"type": "object", "description": "Optional explicit baseline snapshot dictionary."},
                "wave_size": {"type": "integer", "description": "Maximum hosts mutated per rollout wave (default 2)."},
            },
            "required": ["hosts"],
        },
    },
    {
        "name": "audit_port_exposure",
        "description": "Audit exposed ports across host snapshots against an optional allow-list policy and flag high-risk admin/DB ports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hosts": {"type": "array", "description": "List of declarative host inventory snapshot objects."},
                "allowed_ports": {"type": "array", "items": {"type": "integer"}, "description": "Optional allow-listed port numbers."},
            },
            "required": ["hosts"],
        },
    },
]


def _is_sensitive_key(key: str) -> bool:
    upper = key.upper()
    return any(tok in upper for tok in _MASK_TOKENS)


def _display_env_val(key: str, val: Any, mask: bool = True) -> str:
    if mask and _is_sensitive_key(key):
        return "***MASKED***"
    return str(val)


def _normalize_hosts(raw_hosts: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_hosts, list) or not raw_hosts:
        raise ValueError("hosts must be a non-empty list")

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(raw_hosts):
        if not isinstance(item, dict):
            raise ValueError(f"hosts[{idx}] must be an object")
        hostname = str(item.get("hostname") or f"host-{idx + 1}.example.test").strip()
        if hostname in seen:
            raise ValueError(f"Duplicate hostname '{hostname}'")
        seen.add(hostname)

        pkgs = item.get("packages") or {}
        if not isinstance(pkgs, dict):
            raise ValueError(f"host '{hostname}': packages must be an object")
        env_map = item.get("env") or {}
        if not isinstance(env_map, dict):
            raise ValueError(f"host '{hostname}': env must be an object")
        ports_raw = item.get("ports") or []
        if not isinstance(ports_raw, list):
            raise ValueError(f"host '{hostname}': ports must be a list")
        ports: list[int] = []
        for p in ports_raw:
            if isinstance(p, bool) or not isinstance(p, int) or not (1 <= p <= 65535):
                raise ValueError(f"host '{hostname}': invalid port {p!r}")
            ports.append(p)

        normalized.append(
            {
                "hostname": hostname,
                "env_name": str(item.get("env_name") or "default").strip(),
                "role": str(item.get("role") or "worker").strip(),
                "runtime": str(item.get("runtime") or "").strip(),
                "os": str(item.get("os") or "").strip(),
                "packages": {str(k): str(v) for k, v in sorted(pkgs.items())},
                "env": {str(k): str(v) for k, v in sorted(env_map.items())},
                "ports": sorted(set(ports)),
            }
        )
    return normalized


def _majority_value(values: list[str]) -> str:
    if not values:
        return ""
    counts = Counter(values)
    top_val, _ = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[0]
    return top_val


def _resolve_baseline(
    hosts: list[dict[str, Any]],
    baseline_host: str | None,
    baseline: dict[str, Any] | None,
) -> tuple[dict[str, Any], str]:
    if baseline is not None:
        if not isinstance(baseline, dict):
            raise ValueError("baseline must be an object")
        return (
            {
                "runtime": str(baseline.get("runtime") or "").strip(),
                "os": str(baseline.get("os") or "").strip(),
                "packages": {str(k): str(v) for k, v in (baseline.get("packages") or {}).items()},
                "env": {str(k): str(v) for k, v in (baseline.get("env") or {}).items()},
                "ports": sorted(set(int(p) for p in (baseline.get("ports") or []))),
            },
            "explicit_baseline",
        )

    if baseline_host:
        for h in hosts:
            if h["hostname"] == baseline_host:
                return (
                    {
                        "runtime": h["runtime"],
                        "os": h["os"],
                        "packages": dict(h["packages"]),
                        "env": dict(h["env"]),
                        "ports": list(h["ports"]),
                    },
                    f"host:{baseline_host}",
                )
        raise ValueError(f"baseline_host '{baseline_host}' not found in hosts")

    # Fleet majority consensus
    pkg_keys = sorted({k for h in hosts for k in h["packages"]})
    env_keys = sorted({k for h in hosts for k in h["env"]})
    port_counts = Counter(p for h in hosts for p in h["ports"])
    majority_threshold = max(1, (len(hosts) // 2) + 1) if len(hosts) >= 3 else 1
    common_ports = sorted(p for p, c in port_counts.items() if c >= majority_threshold)
    if len(hosts) == 2:
        common_ports = sorted(set(hosts[0]["ports"]) | set(hosts[1]["ports"]))

    return (
        {
            "runtime": _majority_value([h["runtime"] for h in hosts if h["runtime"]]),
            "os": _majority_value([h["os"] for h in hosts if h["os"]]),
            "packages": {
                k: _majority_value([h["packages"].get(k, "<MISSING>") for h in hosts])
                for k in pkg_keys
            },
            "env": {
                k: _majority_value([h["env"].get(k, "<MISSING>") for h in hosts])
                for k in env_keys
            },
            "ports": common_ports,
        },
        "fleet_majority",
    )


def detect_fleet_drift(
    hosts: list[dict[str, Any]],
    baseline_host: str | None = None,
    baseline: dict[str, Any] | None = None,
    ignore_env_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Detect package, env, port, and runtime drift across host snapshots."""
    norm = _normalize_hosts(hosts)
    base, base_source = _resolve_baseline(norm, baseline_host, baseline)
    ignored = set(str(k) for k in (ignore_env_keys or []))

    drift_items: list[dict[str, Any]] = []
    drifted_hosts: set[str] = set()
    total_checks = 0

    for h in norm:
        hname = h["hostname"]

        if base["runtime"]:
            total_checks += 1
            if h["runtime"] != base["runtime"]:
                drifted_hosts.add(hname)
                drift_items.append(
                    {
                        "hostname": hname,
                        "dimension": "runtime",
                        "key": "runtime",
                        "expected": base["runtime"],
                        "actual": h["runtime"] or "<MISSING>",
                        "severity": "HIGH",
                    }
                )

        if base["os"]:
            total_checks += 1
            if h["os"] != base["os"]:
                drifted_hosts.add(hname)
                drift_items.append(
                    {
                        "hostname": hname,
                        "dimension": "os",
                        "key": "os",
                        "expected": base["os"],
                        "actual": h["os"] or "<MISSING>",
                        "severity": "MEDIUM",
                    }
                )

        all_pkgs = sorted(set(base["packages"]) | set(h["packages"]))
        for pkg in all_pkgs:
            exp = base["packages"].get(pkg, "<MISSING>")
            act = h["packages"].get(pkg, "<MISSING>")
            total_checks += 1
            if exp != act:
                drifted_hosts.add(hname)
                sev = "HIGH" if act == "<MISSING>" or exp == "<MISSING>" else "MEDIUM"
                drift_items.append(
                    {
                        "hostname": hname,
                        "dimension": "package",
                        "key": pkg,
                        "expected": exp,
                        "actual": act,
                        "severity": sev,
                    }
                )

        all_env = sorted((set(base["env"]) | set(h["env"])) - ignored)
        for ekey in all_env:
            exp = base["env"].get(ekey, "<MISSING>")
            act = h["env"].get(ekey, "<MISSING>")
            total_checks += 1
            if exp != act:
                drifted_hosts.add(hname)
                drift_items.append(
                    {
                        "hostname": hname,
                        "dimension": "env",
                        "key": ekey,
                        "expected": _display_env_val(ekey, exp),
                        "actual": _display_env_val(ekey, act),
                        "severity": "HIGH" if _is_sensitive_key(ekey) else "MEDIUM",
                    }
                )

        exp_ports = set(base["ports"])
        act_ports = set(h["ports"])
        for p in sorted(exp_ports ^ act_ports):
            total_checks += 1
            drifted_hosts.add(hname)
            extra = p in act_ports
            drift_items.append(
                {
                    "hostname": hname,
                    "dimension": "port",
                    "key": str(p),
                    "expected": "open" if not extra else "closed",
                    "actual": "open" if extra else "closed",
                    "severity": "HIGH" if extra and p in _RISKY_PORTS else "MEDIUM",
                }
            )
        total_checks += len(exp_ports & act_ports)

    conformance = round(((total_checks - len(drift_items)) / total_checks) * 100.0, 2) if total_checks else 100.0
    counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for d in drift_items:
        counts[d["severity"]] += 1

    return {
        "in_sync": len(drift_items) == 0,
        "baseline_source": base_source,
        "host_count": len(norm),
        "drifted_host_count": len(drifted_hosts),
        "drifted_hosts": sorted(drifted_hosts),
        "drift_count": len(drift_items),
        "conformance_pct": conformance,
        "counts": counts,
        "drift_items": drift_items,
    }


def build_env_matrix(
    hosts: list[dict[str, Any]],
    mask_sensitive: bool = True,
) -> dict[str, Any]:
    """Build a host-by-dimension comparison matrix across the fleet."""
    norm = _normalize_hosts(hosts)
    hostnames = [h["hostname"] for h in norm]
    pkg_keys = sorted({k for h in norm for k in h["packages"]})
    env_keys = sorted({k for h in norm for k in h["env"]})
    all_ports = sorted({p for h in norm for p in h["ports"]})

    return {
        "hosts": hostnames,
        "runtimes": {h["hostname"]: h["runtime"] or "<MISSING>" for h in norm},
        "packages": {
            pkg: {h["hostname"]: h["packages"].get(pkg, "<MISSING>") for h in norm}
            for pkg in pkg_keys
        },
        "env": {
            key: {
                h["hostname"]: _display_env_val(key, h["env"][key], mask=mask_sensitive)
                if key in h["env"]
                else "<MISSING>"
                for h in norm
            }
            for key in env_keys
        },
        "ports": {
            str(port): {h["hostname"]: ("open" if port in h["ports"] else "closed") for h in norm}
            for port in all_ports
        },
    }


def build_remediation_plan(
    hosts: list[dict[str, Any]],
    baseline_host: str | None = None,
    baseline: dict[str, Any] | None = None,
    wave_size: int = 2,
) -> dict[str, Any]:
    """Group drift findings into wave-ordered remediation steps."""
    report = detect_fleet_drift(hosts, baseline_host=baseline_host, baseline=baseline)
    w_size = max(1, min(50, int(wave_size)))

    by_host: dict[str, list[dict[str, Any]]] = {}
    for item in report["drift_items"]:
        by_host.setdefault(item["hostname"], []).append(item)

    ordered_hosts = sorted(
        by_host.keys(),
        key=lambda hn: (
            -max(_SEVERITY_RANK[i["severity"]] for i in by_host[hn]),
            -len(by_host[hn]),
            hn,
        ),
    )

    waves: list[dict[str, Any]] = []
    for idx in range(0, len(ordered_hosts), w_size):
        chunk = ordered_hosts[idx : idx + w_size]
        actions: list[dict[str, Any]] = []
        for hn in chunk:
            items = sorted(by_host[hn], key=lambda x: (-_SEVERITY_RANK[x["severity"]], x["dimension"], x["key"]))
            for it in items:
                if it["dimension"] == "package":
                    action = (
                        f"Remove unexpected package '{it['key']}'"
                        if it["expected"] == "<MISSING>"
                        else f"Pin package '{it['key']}' to version {it['expected']}"
                    )
                elif it["dimension"] == "env":
                    action = (
                        f"Unset extraneous env key '{it['key']}'"
                        if it["expected"] == "<MISSING>"
                        else f"Set env '{it['key']}' to baseline value ({it['expected']})"
                    )
                elif it["dimension"] == "port":
                    action = (
                        f"Close unexpected port {it['key']}/tcp"
                        if it["actual"] == "open"
                        else f"Ensure service listens on port {it['key']}/tcp"
                    )
                else:
                    action = f"Align {it['dimension']} to '{it['expected']}'"
                actions.append(
                    {
                        "hostname": hn,
                        "severity": it["severity"],
                        "dimension": it["dimension"],
                        "key": it["key"],
                        "action": action,
                    }
                )
        waves.append(
            {
                "wave": (idx // w_size) + 1,
                "hosts": chunk,
                "step_count": len(actions),
                "actions": actions,
                "verification": "Re-snapshot hosts in wave and confirm conformance_pct improves before advancing.",
            }
        )

    return {
        "baseline_source": report["baseline_source"],
        "in_sync": report["in_sync"],
        "wave_count": len(waves),
        "total_steps": sum(w["step_count"] for w in waves),
        "waves": waves,
    }


def audit_port_exposure(
    hosts: list[dict[str, Any]],
    allowed_ports: list[int] | None = None,
) -> dict[str, Any]:
    """Audit exposed ports against an allow-list and flag risky DB/admin services."""
    norm = _normalize_hosts(hosts)
    allow_set = {int(p) for p in allowed_ports} if allowed_ports is not None else None
    findings: list[dict[str, Any]] = []

    for h in norm:
        for port in h["ports"]:
            if port in _RISKY_PORTS:
                findings.append(
                    {
                        "hostname": h["hostname"],
                        "port": port,
                        "severity": "HIGH",
                        "reason": _RISKY_PORTS[port],
                    }
                )
            if allow_set is not None and port not in allow_set:
                findings.append(
                    {
                        "hostname": h["hostname"],
                        "port": port,
                        "severity": "MEDIUM",
                        "reason": f"Port {port} is outside allow-listed policy.",
                    }
                )

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0 and len(findings) == 0,
        "host_count": len(norm),
        "finding_count": len(findings),
        "high_count": high_count,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "detect_fleet_drift":
        return detect_fleet_drift(
            hosts=args["hosts"],
            baseline_host=args.get("baseline_host"),
            baseline=args.get("baseline"),
            ignore_env_keys=args.get("ignore_env_keys"),
        )
    if name == "build_env_matrix":
        return build_env_matrix(
            hosts=args["hosts"],
            mask_sensitive=args.get("mask_sensitive", True),
        )
    if name == "build_remediation_plan":
        return build_remediation_plan(
            hosts=args["hosts"],
            baseline_host=args.get("baseline_host"),
            baseline=args.get("baseline"),
            wave_size=args.get("wave_size", 2),
        )
    if name == "audit_port_exposure":
        return audit_port_exposure(
            hosts=args["hosts"],
            allowed_ports=args.get("allowed_ports"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Host Fleet Inventory & Drift Auditor CLI")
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
