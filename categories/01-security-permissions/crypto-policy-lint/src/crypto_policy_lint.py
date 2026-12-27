"""Pure-stdlib offline cryptographic configuration and algorithm policy linter."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-crypto-policy-lint"

_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}
_TLS13_SUITES = frozenset({
    "TLS_AES_128_GCM_SHA256",
    "TLS_AES_256_GCM_SHA384",
    "TLS_CHACHA20_POLY1305_SHA256",
})
_STRONG_TLS_VERSIONS = frozenset({"TLSv1.2", "TLSv1.3", "TLS1.2", "TLS1.3", "1.2", "1.3"})
_WEAK_TLS_VERSIONS = frozenset({"SSLv2", "SSLv3", "TLSv1.0", "TLSv1.1", "TLS1.0", "TLS1.1", "1.0", "1.1"})
_WEAK_HASHES = frozenset({"MD2", "MD4", "MD5", "SHA1", "SHA-1", "RIPEMD128"})
_STRONG_HASHES = frozenset({"SHA256", "SHA-256", "SHA384", "SHA-384", "SHA512", "SHA-512", "SHA3-256", "SHA3-512", "BLAKE2B", "BLAKE2S", "BLAKE3"})
_MIN_KEY_SIZES = {"RSA": 2048, "DSA": 2048, "DH": 2048, "EC": 256, "ECDSA": 256, "ED25519": 256, "AES": 128, "CHACHA20": 256}

_UPGRADE_MAP: dict[str, dict[str, str]] = {
    "MD5": {"replacement": "SHA-256 / SHA-3-256 / BLAKE2b", "reason": "Collision attacks render MD5 broken for integrity and signatures."},
    "SHA1": {"replacement": "SHA-256 / SHA-384", "reason": "Practical collision attacks break SHA-1 collision resistance."},
    "SHA-1": {"replacement": "SHA-256 / SHA-384", "reason": "Practical collision attacks break SHA-1 collision resistance."},
    "RC4": {"replacement": "AES-256-GCM or ChaCha20-Poly1305", "reason": "Keystream biases make RC4 unsuitable for confidentiality."},
    "DES": {"replacement": "AES-256-GCM", "reason": "56-bit key space is trivially brute-forced."},
    "3DES": {"replacement": "AES-256-GCM", "reason": "64-bit block size is vulnerable to birthday attacks (Sweet32)."},
    "AES-ECB": {"replacement": "AES-256-GCM or AES-128-GCM", "reason": "ECB leaks plaintext block patterns and provides no authentication."},
    "ECB": {"replacement": "GCM or ChaCha20-Poly1305 AEAD mode", "reason": "ECB leaks plaintext structure and lacks integrity protection."},
    "AES-CBC": {"replacement": "AES-256-GCM (AEAD)", "reason": "CBC lacks built-in authentication and is prone to padding-oracle flaws."},
    "RSA-1024": {"replacement": "RSA-3072 or ECDSA P-256 / Ed25519", "reason": "1024-bit RSA falls below modern 112-bit/128-bit security baselines."},
    "PBKDF2-LOW": {"replacement": "Argon2id (m=64MiB, t=3, p=1) or PBKDF2-HMAC-SHA256 >= 600,000 iterations", "reason": "Low iteration counts enable rapid offline password cracking."},
    "TLS1.0": {"replacement": "TLS 1.3 (minimum TLS 1.2 with ECDHE+AEAD)", "reason": "Deprecated protocol with weak cipher/padding history."},
    "TLS1.1": {"replacement": "TLS 1.3 (minimum TLS 1.2 with ECDHE+AEAD)", "reason": "Deprecated protocol removed from modern browsers and RFC 8996."},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tls_ciphers",
        "description": "Audit TLS minimum version and cipher suites for deprecated algorithms and PFS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_version": {"type": "string"},
                "ciphers": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ciphers"],
        },
    },
    {
        "name": "audit_hash_and_kdf",
        "description": "Audit hash functions, symmetric cipher modes, and password KDF parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hashes": {"type": "array", "items": {"type": "string"}},
                "ciphers": {"type": "array", "items": {"type": "string"}},
                "kdf": {"type": "object"},
            },
        },
    },
    {
        "name": "audit_key_policy",
        "description": "Audit symmetric and asymmetric key algorithms and sizes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["keys"],
        },
    },
    {
        "name": "evaluate_crypto_profile",
        "description": "Evaluate a full cryptographic configuration profile (TLS, hashes/KDF, keys).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "object"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "suggest_upgrades",
        "description": "Return modern replacement recommendations for legacy algorithms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "algorithms": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["algorithms"],
        },
    },
]


def _add(findings: list[dict[str, str]], rule_id: str, severity: str, target: str, message: str, upgrade: str) -> None:
    findings.append({
        "rule_id": rule_id,
        "severity": severity,
        "target": target,
        "message": message,
        "upgrade": upgrade,
    })


def _score_findings(section: str, findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    score = max(0, 100 - min(100, penalty))
    grade = "A+" if score >= 95 else "A" if score >= 85 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    verdict = "block" if counts["critical"] > 0 or score < 55 else ("warn" if findings else "pass")
    return {
        "section": section,
        "compliance_score": score,
        "grade": grade,
        "verdict": verdict,
        "severity_counts": counts,
        "findings_count": len(findings),
        "findings": findings,
    }


def audit_tls_ciphers(ciphers: list[str], min_version: str = "TLSv1.2") -> dict[str, Any]:
    """Audit TLS minimum version and cipher suites."""
    if not isinstance(ciphers, list):
        raise ValueError("ciphers must be a list of strings")
    findings: list[dict[str, str]] = []
    ver = str(min_version).strip()
    if ver in _WEAK_TLS_VERSIONS:
        _add(findings, "TLS-DEPRECATED-VERSION", "critical", ver, f"Deprecated protocol {ver} enabled.", "Set minimum version to TLSv1.2 or TLSv1.3.")
    elif ver not in _STRONG_TLS_VERSIONS:
        _add(findings, "TLS-UNKNOWN-VERSION", "medium", ver, f"Unrecognized TLS version '{ver}'.", "Specify TLSv1.2 or TLSv1.3 explicitly.")

    if not ciphers:
        _add(findings, "TLS-EMPTY-CIPHERS", "high", "ciphers", "Cipher suite list is empty.", "Configure modern AEAD suites with PFS.")

    for raw in ciphers:
        suite = str(raw).strip().upper()
        if not suite:
            continue
        if suite in _TLS13_SUITES:
            continue
        if "NULL" in suite or "EXPORT" in suite or "ANON" in suite or "ADH" in suite:
            _add(findings, "TLS-NULL-EXPORT-ANON", "critical", suite, f"Insecure cipher suite '{suite}' allows unencrypted/anonymous traffic.", "Remove NULL, EXPORT, and ANON suites immediately.")
            continue
        if "RC4" in suite:
            _add(findings, "TLS-RC4", "critical", suite, f"RC4 cipher suite '{suite}' is broken.", "Replace with AES-GCM or ChaCha20-Poly1305.")
        if "3DES" in suite or "DES-CBC" in suite or "_DES_" in suite:
            _add(findings, "TLS-3DES-DES", "high", suite, f"Legacy DES/3DES suite '{suite}' is vulnerable to Sweet32.", "Remove DES/3DES suites.")
        if "MD5" in suite:
            _add(findings, "TLS-MD5", "critical", suite, f"MD5 MAC cipher suite '{suite}' is broken.", "Use SHA-256/SHA-384 AEAD suites.")
        if "_CBC_" in suite or suite.endswith("CBC"):
            _add(findings, "TLS-CBC", "medium", suite, f"CBC suite '{suite}' lacks AEAD protection.", "Prefer ECDHE + GCM or ChaCha20-Poly1305.")
        if not (suite.startswith("TLS_ECDHE_") or suite.startswith("TLS_DHE_") or suite.startswith("ECDHE-")):
            _add(findings, "TLS-NO-PFS", "high", suite, f"Cipher suite '{suite}' lacks ephemeral Forward Secrecy (ECDHE/DHE).", "Enable ECDHE/TLS 1.3 suites only.")

    return _score_findings("tls", findings)


def audit_hash_and_kdf(
    hashes: list[str] | None = None,
    ciphers: list[str] | None = None,
    kdf: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit hash algorithms, symmetric modes, and password KDF settings."""
    findings: list[dict[str, str]] = []
    for raw_h in hashes or []:
        h = str(raw_h).strip().upper()
        if h in _WEAK_HASHES:
            _add(findings, "HASH-DEPRECATED", "high", h, f"Weak/deprecated hash algorithm '{h}'.", "Upgrade to SHA-256, SHA-384, SHA3-256, or BLAKE2b.")
        elif h and h not in _STRONG_HASHES:
            _add(findings, "HASH-UNVERIFIED", "low", h, f"Hash '{h}' is not in the recommended baseline list.", "Prefer SHA-256/384/512 or SHA-3.")

    for raw_c in ciphers or []:
        c = str(raw_c).strip().upper()
        if "ECB" in c:
            _add(findings, "CIPHER-ECB", "critical", c, f"Insecure ECB block mode '{c}' leaks plaintext patterns.", "Replace with AES-256-GCM or ChaCha20-Poly1305.")
        elif "RC4" in c or c == "DES" or c.startswith("DES-") or "3DES" in c or "BLOWFISH" in c:
            _add(findings, "CIPHER-LEGACY", "critical", c, f"Deprecated symmetric cipher '{c}'.", "Use AES-256-GCM or ChaCha20-Poly1305.")
        elif "CBC" in c and "HMAC" not in c and "ETM" not in c:
            _add(findings, "CIPHER-UNAUTH-CBC", "medium", c, f"CBC mode '{c}' without Encrypt-then-MAC authentication.", "Switch to AEAD (GCM/CCM/ChaCha20-Poly1305).")

    if isinstance(kdf, dict) and kdf:
        alg = str(kdf.get("algorithm", "")).strip().lower()
        if kdf.get("static_salt") is True or kdf.get("salted") is False:
            _add(findings, "KDF-STATIC-OR-NO-SALT", "critical", alg or "kdf", "KDF omits unique per-record random salt.", "Generate a unique >=128-bit cryptographic salt per password.")
        if alg in ("md5", "sha1", "sha256", "plain", "none"):
            _add(findings, "KDF-RAW-HASH", "critical", alg, f"Raw hash '{alg}' is unsafe for password storage.", "Use Argon2id, scrypt, or PBKDF2-HMAC-SHA256.")
        elif alg in ("pbkdf2", "pbkdf2_hmac", "pbkdf2-hmac"):
            iters = int(kdf.get("iterations", 0))
            kdf_hash = str(kdf.get("hash", "sha256")).strip().upper()
            if kdf_hash in _WEAK_HASHES:
                _add(findings, "KDF-WEAK-HASH", "high", kdf_hash, f"PBKDF2 uses deprecated hash '{kdf_hash}'.", "Switch PBKDF2 PRF to HMAC-SHA256 or HMAC-SHA512.")
            min_iters = 600000 if kdf_hash in ("SHA256", "SHA-256") else 210000
            if iters < 100000:
                _add(findings, "KDF-WEAK-ITERATIONS", "critical", "pbkdf2", f"PBKDF2 iterations ({iters}) far below safe minimum.", f"Increase to >= {min_iters} iterations or migrate to Argon2id.")
            elif iters < min_iters:
                _add(findings, "KDF-LOW-ITERATIONS", "medium", "pbkdf2", f"PBKDF2 iterations ({iters}) below OWASP target ({min_iters}).", f"Raise iterations to >= {min_iters}.")
        elif alg == "argon2id":
            mem_kb = int(kdf.get("memory_kib", 0))
            time_cost = int(kdf.get("time_cost", 0))
            if mem_kb < 19456 or time_cost < 2:
                _add(findings, "KDF-WEAK-ARGON2", "high", "argon2id", f"Argon2id parameters (mem={mem_kb}KiB, t={time_cost}) below baseline.", "Use memory_kib >= 19456 (prefer 65536) and time_cost >= 2-3.")
        elif alg == "argon2i" or alg == "argon2d":
            _add(findings, "KDF-NON-HYBRID-ARGON2", "low", alg, f"Prefer Argon2id over {alg} for balanced side-channel and GPU resistance.", "Switch to argon2id.")
        elif alg == "scrypt":
            n_cost = int(kdf.get("n", 0))
            if n_cost < 16384:
                _add(findings, "KDF-WEAK-SCRYPT", "high", "scrypt", f"scrypt cost parameter N={n_cost} is too low.", "Use N >= 16384 (prefer 32768+), r=8, p=1.")

    return _score_findings("hash_and_kdf", findings)


def audit_key_policy(keys: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit symmetric and asymmetric key specifications."""
    if not isinstance(keys, list):
        raise ValueError("keys must be a list of objects")
    findings: list[dict[str, str]] = []
    for idx, spec in enumerate(keys):
        if not isinstance(spec, dict):
            continue
        alg = str(spec.get("algorithm", "")).strip().upper()
        bits = spec.get("bits")
        label = str(spec.get("name", f"key[{idx}]"))
        purpose = str(spec.get("purpose", "")).lower()

        if alg in ("DES", "3DES", "RC4", "BLOWFISH"):
            _add(findings, "KEY-DEPRECATED-ALG", "critical", label, f"Key '{label}' uses deprecated algorithm '{alg}'.", "Migrate to AES-256 (symmetric) or Ed25519/ECDSA P-256/RSA-3072.")
            continue
        if alg == "DSA":
            _add(findings, "KEY-LEGACY-DSA", "high", label, f"Key '{label}' uses legacy DSA.", "Migrate to Ed25519 or ECDSA P-256.")
            continue

        min_bits = _MIN_KEY_SIZES.get(alg)
        if min_bits is None:
            _add(findings, "KEY-UNKNOWN-ALG", "medium", label, f"Unrecognized key algorithm '{alg}'.", "Use AES-256, RSA-3072+, ECDSA P-256+, or Ed25519.")
        elif isinstance(bits, int) and bits < min_bits:
            sev = "critical" if (alg == "RSA" and bits <= 1024) else "high"
            _add(findings, "KEY-TOO-SHORT", sev, label, f"{alg} key '{label}' size ({bits} bits) is below minimum {min_bits}.", f"Rotate to >= {min_bits} bits (RSA-3072 recommended).")

        if spec.get("rotation_days") is not None and isinstance(spec["rotation_days"], int) and spec["rotation_days"] > 730:
            _add(findings, "KEY-STALE-ROTATION", "low", label, f"Key '{label}' rotation interval ({spec['rotation_days']}d) exceeds 2 years.", "Adopt 90-365 day key rotation.")
        if purpose == "signing" and alg == "AES":
            _add(findings, "KEY-MISUSED-PURPOSE", "medium", label, f"Symmetric AES key '{label}' marked for digital signing.", "Use HMAC-SHA256 for MACs or Ed25519/ECDSA for signatures.")

    return _score_findings("keys", findings)


def evaluate_crypto_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a combined TLS + hash/KDF + key policy profile."""
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    all_findings: list[dict[str, str]] = []
    sections: dict[str, dict[str, Any]] = {}

    if "tls" in profile and isinstance(profile["tls"], dict):
        tls_cfg = profile["tls"]
        rep = audit_tls_ciphers(tls_cfg.get("ciphers", []), min_version=str(tls_cfg.get("min_version", "TLSv1.2")))
        sections["tls"] = rep
        all_findings.extend(rep["findings"])

    if any(k in profile for k in ("hashes", "ciphers", "kdf")):
        rep = audit_hash_and_kdf(hashes=profile.get("hashes"), ciphers=profile.get("ciphers"), kdf=profile.get("kdf"))
        sections["hash_and_kdf"] = rep
        all_findings.extend(rep["findings"])

    if "keys" in profile and isinstance(profile["keys"], list):
        rep = audit_key_policy(profile["keys"])
        sections["keys"] = rep
        all_findings.extend(rep["findings"])

    overall = _score_findings("profile", all_findings)
    overall["sections"] = sections
    return overall


def suggest_upgrades(algorithms: list[str]) -> dict[str, Any]:
    """Suggest modern cryptographic replacements for legacy algorithms."""
    if not isinstance(algorithms, list):
        raise ValueError("algorithms must be a list of strings")
    upgrades: list[dict[str, str]] = []
    no_issue: list[str] = []
    for raw in algorithms:
        key = str(raw).strip().upper()
        if key in _UPGRADE_MAP:
            upgrades.append({"algorithm": raw, **_UPGRADE_MAP[key]})
        else:
            no_issue.append(raw)
    return {"upgrades": upgrades, "unflagged": no_issue}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_tls_ciphers":
            result = audit_tls_ciphers(args["ciphers"], min_version=str(args.get("min_version", "TLSv1.2")))
        elif tool_name == "audit_hash_and_kdf":
            result = audit_hash_and_kdf(hashes=args.get("hashes"), ciphers=args.get("ciphers"), kdf=args.get("kdf"))
        elif tool_name == "audit_key_policy":
            result = audit_key_policy(args["keys"])
        elif tool_name == "evaluate_crypto_profile":
            result = evaluate_crypto_profile(args["profile"])
        elif tool_name == "suggest_upgrades":
            result = suggest_upgrades(args["algorithms"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline cryptographic policy linter")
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
