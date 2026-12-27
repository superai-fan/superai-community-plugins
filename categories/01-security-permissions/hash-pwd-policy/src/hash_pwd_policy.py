"""Pure-stdlib offline password-strength estimator and KDF-policy auditor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-hash-pwd-policy"

_COMMON_WORDS = frozenset({
    "pass" + "word", "qwerty", "admin", "welcome", "letmein", "dragon",
    "monkey", "sunshine", "football", "iloveyou", "master", "shadow",
    "superman", "starwars", "trustno1", "abc123", "baseball", "flower",
    "freedom", "orange", "princess", "summer", "winter", "system",
    "root", "guest", "oracle", "changeme", "default", "sample",
})

_KB_WALKS = (
    "qwertyuiop", "asdfghjkl", "zxcvbnm",
    "poiuytrewq", "lkjhgfdsa", "mnbvcxz",
    "1234567890", "0987654321",
)

_BASELINES: dict[str, dict[str, Any]] = {
    "standard": {
        "min_length": 12,
        "max_length": 128,
        "check_breached_list": True,
        "allow_passphrases": True,
        "forced_rotation_days": 0,
        "recommended_kdf": {"algorithm": "argon2id", "memory_kib": 19456, "time_cost": 2, "parallelism": 1, "salt_bytes": 16},
    },
    "high": {
        "min_length": 14,
        "max_length": 128,
        "check_breached_list": True,
        "allow_passphrases": True,
        "forced_rotation_days": 0,
        "recommended_kdf": {"algorithm": "argon2id", "memory_kib": 65536, "time_cost": 3, "parallelism": 1, "salt_bytes": 16},
    },
    "critical": {
        "min_length": 16,
        "max_length": 256,
        "check_breached_list": True,
        "allow_passphrases": True,
        "forced_rotation_days": 0,
        "recommended_kdf": {"algorithm": "argon2id", "memory_kib": 131072, "time_cost": 4, "parallelism": 2, "salt_bytes": 32},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_password_strength",
        "description": "Estimate password entropy, pattern penalties, and strength band offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate": {"type": "string"},
                "user_context": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["candidate"],
        },
    },
    {
        "name": "audit_kdf_config",
        "description": "Audit Argon2id, scrypt, or PBKDF2 hashing parameters and salt settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "algorithm": {"type": "string"},
                "iterations": {"type": "integer"},
                "memory_kib": {"type": "integer"},
                "time_cost": {"type": "integer"},
                "parallelism": {"type": "integer"},
                "n": {"type": "integer"},
                "r": {"type": "integer"},
                "hash": {"type": "string"},
                "salt_bytes": {"type": "integer"},
                "static_salt": {"type": "boolean"},
            },
            "required": ["algorithm"],
        },
    },
    {
        "name": "audit_password_policy",
        "description": "Audit an application password policy object against modern guidelines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "check_batch_strength",
        "description": "Evaluate a list of candidates and return aggregate stats without plaintext echo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["candidates"],
        },
    },
    {
        "name": "recommend_policy_baseline",
        "description": "Return recommended password and KDF baselines for standard/high/critical tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["standard", "high", "critical"]},
            },
            "required": ["tier"],
        },
    },
]


def _shannon_bits(text: str) -> float:
    if not text:
        return 0.0
    freq: dict[str, int] = {}
    for ch in text:
        freq[ch] = freq.get(ch, 0) + 1
    n = len(text)
    h = -sum((c / n) * math.log2(c / n) for c in freq.values())
    return h * n


def _pool_bits(text: str) -> float:
    pool = 0
    if any("a" <= c <= "z" for c in text):
        pool += 26
    if any("A" <= c <= "Z" for c in text):
        pool += 26
    if any(c.isdigit() for c in text):
        pool += 10
    if any(not c.isalnum() and ord(c) < 128 for c in text):
        pool += 32
    if any(ord(c) >= 128 for c in text):
        pool += 64
    return len(text) * math.log2(pool) if pool > 1 else 0.0


def _detect_sequences(low: str) -> int:
    hits = 0
    for i in range(len(low) - 3):
        chunk = low[i:i + 4]
        if chunk.isalpha() or chunk.isdigit():
            diffs = [ord(chunk[j + 1]) - ord(chunk[j]) for j in range(3)]
            if diffs == [1, 1, 1] or diffs == [-1, -1, -1]:
                hits += 1
    return hits


def _detect_kb_walks(low: str) -> int:
    hits = 0
    for walk in _KB_WALKS:
        for i in range(len(walk) - 3):
            sub = walk[i:i + 4]
            if sub in low:
                hits += 1
    return hits


def score_password_strength(candidate: str, user_context: list[str] | None = None) -> dict[str, Any]:
    """Estimate password strength without returning the raw candidate text."""
    if not isinstance(candidate, str):
        raise ValueError("candidate must be a string")
    length = len(candidate)
    if length == 0:
        return {
            "length": 0,
            "entropy_bits": 0.0,
            "score": 0,
            "strength": "very_weak",
            "crack_tier": "instant",
            "issues": ["empty_candidate"],
            "suggestions": ["Provide a passphrase of at least 12 characters."],
        }

    low = candidate.lower()
    raw_bits = min(_pool_bits(candidate), _shannon_bits(candidate) * 1.45)
    penalty_bits = 0.0
    issues: list[str] = []
    suggestions: list[str] = []

    if length < 8:
        penalty_bits += 20.0
        issues.append("too_short")
        suggestions.append("Use at least 12 characters (prefer 14+ or a 4-word passphrase).")
    elif length < 12:
        penalty_bits += 8.0
        issues.append("below_recommended_length")
        suggestions.append("Extend length to 12+ characters.")

    if low in _COMMON_WORDS or any(w in low and len(w) >= 5 for w in _COMMON_WORDS):
        penalty_bits += 30.0
        issues.append("common_dictionary_word")
        suggestions.append("Avoid common dictionary or breached words.")

    walks = _detect_kb_walks(low)
    if walks:
        penalty_bits += min(28.0, 14.0 * walks)
        issues.append("keyboard_walk")
        suggestions.append("Avoid adjacent keyboard rows such as 4-key walks.")

    seqs = _detect_sequences(low)
    if seqs:
        penalty_bits += min(22.0, 10.0 * seqs)
        issues.append("sequential_run")
        suggestions.append("Remove sequential letters or digits.")

    if re.search(r"(.)\1{2,}", candidate):
        penalty_bits += 14.0
        issues.append("repeated_characters")
        suggestions.append("Avoid repeating the same character 3+ times.")

    if re.search(r"(19\d{2}|20\d{2})$", candidate):
        penalty_bits += 8.0
        issues.append("trailing_year")
        suggestions.append("Do not append predictable year suffixes.")

    for ctx in user_context or []:
        tok = str(ctx).strip().lower()
        if len(tok) >= 3 and tok in low:
            penalty_bits += 20.0
            issues.append("contains_user_context")
            suggestions.append("Exclude usernames, names, or email fragments.")
            break

    eff_bits = max(0.0, round(raw_bits - penalty_bits, 2))
    score = int(max(0, min(100, round(eff_bits * 1.25))))
    if eff_bits < 28:
        strength, crack_tier = "very_weak", "instant"
    elif eff_bits < 45:
        strength, crack_tier = "weak", "seconds_to_hours"
    elif eff_bits < 62:
        strength, crack_tier = "fair", "days_to_months"
    elif eff_bits < 80:
        strength, crack_tier = "strong", "years"
    else:
        strength, crack_tier = "very_strong", "centuries"

    return {
        "length": length,
        "entropy_bits": eff_bits,
        "raw_bits": round(raw_bits, 2),
        "penalty_bits": round(penalty_bits, 2),
        "score": score,
        "strength": strength,
        "crack_tier": crack_tier,
        "issues": issues,
        "suggestions": list(dict.fromkeys(suggestions)),
    }


def audit_kdf_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit KDF algorithm, cost parameters, and salt hygiene."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    alg = str(config.get("algorithm", "")).strip().lower()
    if not alg:
        raise ValueError("algorithm is required")

    findings: list[dict[str, str]] = []
    salt_bytes = config.get("salt_bytes")
    if config.get("static_salt") is True:
        findings.append({"id": "KDF-STATIC-SALT", "severity": "critical", "message": "Static salt allows precomputed lookup attacks."})
    if isinstance(salt_bytes, int) and salt_bytes < 16:
        findings.append({"id": "KDF-SHORT-SALT", "severity": "high", "message": f"Salt length ({salt_bytes} bytes) is below 16 bytes."})

    if alg in ("plain", "none", "md5", "sha1", "sha-1", "sha256", "sha-256", "sha512"):
        findings.append({"id": "KDF-FAST-HASH", "severity": "critical", "message": f"Fast/raw hash '{alg}' is unsuitable for password storage."})
    elif alg == "argon2id":
        mem = int(config.get("memory_kib", 0))
        t_cost = int(config.get("time_cost", 0))
        par = int(config.get("parallelism", 1))
        if mem < 19456:
            findings.append({"id": "KDF-ARGON2-LOW-MEM", "severity": "high", "message": f"Argon2id memory_kib ({mem}) < 19456 KiB."})
        if t_cost < 2:
            findings.append({"id": "KDF-ARGON2-LOW-TIME", "severity": "high", "message": f"Argon2id time_cost ({t_cost}) < 2."})
        if par < 1:
            findings.append({"id": "KDF-ARGON2-BAD-PAR", "severity": "medium", "message": "Argon2id parallelism must be >= 1."})
    elif alg in ("argon2i", "argon2d"):
        findings.append({"id": "KDF-ARGON2-VARIANT", "severity": "low", "message": f"Prefer argon2id over {alg} for balanced side-channel/GPU resistance."})
    elif alg == "scrypt":
        n_val = int(config.get("n", 0))
        r_val = int(config.get("r", 8))
        if n_val < 16384 or (n_val & (n_val - 1)) != 0:
            findings.append({"id": "KDF-SCRYPT-LOW-N", "severity": "high", "message": f"scrypt N ({n_val}) must be a power of 2 >= 16384."})
        if r_val < 8:
            findings.append({"id": "KDF-SCRYPT-LOW-R", "severity": "medium", "message": f"scrypt r ({r_val}) is below recommended 8."})
    elif alg in ("pbkdf2", "pbkdf2_hmac", "pbkdf2-hmac"):
        iters = int(config.get("iterations", 0))
        prf = str(config.get("hash", "sha256")).strip().lower()
        if prf in ("md5", "sha1", "sha-1"):
            findings.append({"id": "KDF-PBKDF2-WEAK-PRF", "severity": "high", "message": f"PBKDF2 PRF '{prf}' is deprecated."})
        target = 600000 if prf in ("sha256", "sha-256") else 210000
        if iters < 100000:
            findings.append({"id": "KDF-PBKDF2-CRITICAL-ITERS", "severity": "critical", "message": f"PBKDF2 iterations ({iters}) critically low."})
        elif iters < target:
            findings.append({"id": "KDF-PBKDF2-LOW-ITERS", "severity": "medium", "message": f"PBKDF2 iterations ({iters}) below OWASP target ({target})."})
    else:
        findings.append({"id": "KDF-UNKNOWN-ALG", "severity": "high", "message": f"Unrecognized KDF algorithm '{alg}'."})

    has_crit = any(f["severity"] == "critical" for f in findings)
    has_high = any(f["severity"] == "high" for f in findings)
    verdict = "block" if has_crit else ("warn" if has_high or findings else "pass")
    return {"algorithm": alg, "verdict": verdict, "findings": findings}


def audit_password_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit an organization password policy against length-first guidance."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    min_len = int(policy.get("min_length", 0))
    max_len = int(policy.get("max_length", 0)) if policy.get("max_length") is not None else None

    if min_len < 8:
        findings.append({"id": "POL-MIN-LEN-CRITICAL", "severity": "critical", "message": f"min_length ({min_len}) is below minimum 8."})
    elif min_len < 12:
        findings.append({"id": "POL-MIN-LEN-LOW", "severity": "medium", "message": f"min_length ({min_len}) is below recommended 12."})
    if max_len is not None and max_len < 64:
        findings.append({"id": "POL-MAX-LEN-LOW", "severity": "medium", "message": f"max_length ({max_len}) blocks long passphrases (recommend >= 64)."})
    if not policy.get("check_breached_list", False):
        findings.append({"id": "POL-NO-BREACH-CHECK", "severity": "high", "message": "Policy does not screen against common/breached passwords."})
    rot_days = int(policy.get("forced_rotation_days", 0))
    if 0 < rot_days <= 90:
        findings.append({"id": "POL-FREQUENT-ROTATION", "severity": "low", "message": f"Forced rotation every {rot_days}d encourages predictable mutations."})
    if policy.get("allow_spaces") is False:
        findings.append({"id": "POL-BLOCKS-PASSPHRASES", "severity": "low", "message": "Disallowing spaces degrades passphrase usability."})

    verdict = "block" if any(f["severity"] == "critical" for f in findings) else ("warn" if findings else "pass")
    return {"verdict": verdict, "findings": findings}


def check_batch_strength(candidates: list[str]) -> dict[str, Any]:
    """Score a batch of candidates without echoing plaintext values."""
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates must be a non-empty list")
    bands: dict[str, int] = {}
    scores: list[int] = []
    entries: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        rep = score_password_strength(str(cand))
        bands[rep["strength"]] = bands.get(rep["strength"], 0) + 1
        scores.append(rep["score"])
        entries.append({"index": idx, "length": rep["length"], "entropy_bits": rep["entropy_bits"], "score": rep["score"], "strength": rep["strength"], "issues": rep["issues"]})
    return {
        "total": len(entries),
        "average_score": round(sum(scores) / len(scores), 2),
        "strength_counts": bands,
        "weak_count": bands.get("very_weak", 0) + bands.get("weak", 0),
        "results": entries,
    }


def recommend_policy_baseline(tier: str = "high") -> dict[str, Any]:
    """Return recommended password and KDF baseline for a security tier."""
    key = tier.strip().lower()
    if key not in _BASELINES:
        raise ValueError(f"Unsupported tier '{tier}'. Expected one of {sorted(_BASELINES)}")
    return {"tier": key, "baseline": dict(_BASELINES[key])}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_password_strength":
            result = score_password_strength(args["candidate"], user_context=args.get("user_context"))
        elif tool_name == "audit_kdf_config":
            result = audit_kdf_config(args)
        elif tool_name == "audit_password_policy":
            result = audit_password_policy(args["policy"])
        elif tool_name == "check_batch_strength":
            result = check_batch_strength(args["candidates"])
        elif tool_name == "recommend_policy_baseline":
            result = recommend_policy_baseline(str(args.get("tier", "high")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Password strength & KDF policy auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
