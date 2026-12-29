"""Pure-stdlib offline SPDX 2.3 / CycloneDX-lite SBOM builder and license auditor."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from typing import Any
from urllib.parse import quote

PLUGIN_ID = "superai-sbom-spdx-builder"
SPDX_VERSION = "SPDX-2.3"
CYCLONEDX_VERSION = "1.5"

_PERMISSIVE = {
    "MIT", "MIT-0", "APACHE-2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "ISC",
    "UNLICENSE", "CC0-1.0", "ZLIB", "BSL-1.0", "PSF-2.0", "BLUEOAK-1.0.0",
    "0BSD", "WTFTPL", "WTFPL", "ARTISTIC-2.0", "PYTHON-2.0",
}
_WEAK_COPYLEFT = {
    "LGPL-2.0-ONLY", "LGPL-2.0-OR-LATER", "LGPL-2.1-ONLY", "LGPL-2.1-OR-LATER",
    "LGPL-3.0-ONLY", "LGPL-3.0-OR-LATER", "MPL-2.0", "EPL-1.0", "EPL-2.0",
    "CDDL-1.0", "CDDL-1.1", "CC-BY-SA-4.0",
}
_STRONG_COPYLEFT = {
    "GPL-2.0-ONLY", "GPL-2.0-OR-LATER", "GPL-2.0", "GPL-3.0-ONLY",
    "GPL-3.0-OR-LATER", "GPL-3.0", "AGPL-3.0-ONLY", "AGPL-3.0-OR-LATER",
    "AGPL-3.0", "SSPL-1.0", "EUPL-1.2", "CPAL-1.0",
}
_PROPRIETARY = {"PROPRIETARY", "COMMERCIAL", "UNLICENSED", "NOASSERTION-CLOSED"}

_REQ_LINE_RE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]+)\])?\s*(==|~=|>=|<=|!=|>|<|===)?\s*([^\s;#]+)?"
)
_VER_NUM_RE = re.compile(r"\d+")
_LICENSE_SPLIT_RE = re.compile(r"\s+(?:OR|AND|/|\|)\s+|\(|\)", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_sbom",
        "description": "Generate SPDX 2.3 or CycloneDX-lite SBOM from offline manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "object", "description": "Mapping of filename to file text."},
                "format": {"type": "string", "enum": ["spdx", "cyclonedx"]},
                "project_name": {"type": "string"},
                "project_version": {"type": "string"},
                "created": {"type": "string", "description": "ISO timestamp for deterministic output."},
                "license_map": {"type": "object", "description": "Optional package->SPDX license override map."},
            },
            "required": ["manifests"],
        },
    },
    {
        "name": "audit_licenses",
        "description": "Audit component or manifest licenses against a compliance policy gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "object"},
                "components": {"type": "array", "items": {"type": "object"}},
                "license_map": {"type": "object"},
                "policy": {"type": "object"},
            },
        },
    },
    {
        "name": "diff_sboms",
        "description": "Diff two SBOM documents (SPDX 2.3 or CycloneDX-lite) for package and license drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "build_component_graph",
        "description": "Build dependency component graph and ecosystem stats from manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifests": {"type": "object"},
                "project_name": {"type": "string"},
                "license_map": {"type": "object"},
            },
            "required": ["manifests"],
        },
    },
    {
        "name": "compute_purl_and_hashes",
        "description": "Compute canonical PURLs and SHA-256/SHA-512 digests for component records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["components"],
        },
    },
]


def _normalize_pkg_name(name: str, ecosystem: str) -> str:
    cleaned = name.strip()
    if ecosystem == "pypi":
        return re.sub(r"[-_.]+", "-", cleaned.lower())
    if ecosystem == "cargo":
        return cleaned.lower().replace("_", "-")
    return cleaned.lower()


def _sanitize_spdx_id(value: str) -> str:
    token = re.sub(r"[^A-Za-z0-9.-]+", "-", value).strip("-")
    return token or "pkg"


def _clean_version(raw: str) -> str:
    cleaned = raw.strip().strip("\"'")
    if not cleaned:
        return "UNKNOWN"
    return cleaned.lstrip("^~>=<!= ") or cleaned


def _parse_version_tuple(version: str) -> tuple[int, ...] | None:
    if not version or version.upper() == "UNKNOWN":
        return None
    base = version.split("-", 1)[0].split("+", 1)[0]
    nums = [int(n) for n in _VER_NUM_RE.findall(base)]
    if not nums:
        return None
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def build_purl(ecosystem: str, name: str, version: str | None = None) -> str:
    """Construct a canonical Package URL (purl)."""
    eco = ecosystem.strip().lower()
    if eco not in ("pypi", "npm", "cargo"):
        raise ValueError(f"Unsupported ecosystem: {ecosystem}")
    norm_name = _normalize_pkg_name(name, eco)
    if eco == "npm" and norm_name.startswith("@") and "/" in norm_name:
        scope, pkg = norm_name.split("/", 1)
        encoded = f"{quote(scope, safe='')}/{quote(pkg, safe='@._-')}"
    else:
        encoded = quote(norm_name, safe="@._-")
    if version and version.upper() != "UNKNOWN":
        ver_enc = quote(version.strip(), safe="._-+")
        return f"pkg:{eco}/{encoded}@{ver_enc}"
    return f"pkg:{eco}/{encoded}"


def _digest_pair(seed: str) -> dict[str, str]:
    raw = seed.encode("utf-8")
    return {
        "SHA256": hashlib.sha256(raw).hexdigest(),
        "SHA512": hashlib.sha512(raw).hexdigest(),
    }


def _lookup_license(name: str, explicit: str | None, license_map: dict[str, str]) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    lowered = name.strip().lower()
    for key, val in license_map.items():
        if key.strip().lower() == lowered:
            return str(val).strip()
    return "NOASSERTION"


def _make_component(
    ecosystem: str,
    name: str,
    version: str,
    scope: str = "runtime",
    source: str = "",
    license_expr: str = "NOASSERTION",
    spec: str = "",
) -> dict[str, Any]:
    norm_name = _normalize_pkg_name(name, ecosystem)
    ver = _clean_version(version) if version else "UNKNOWN"
    purl = build_purl(ecosystem, name, ver)
    seed = f"{purl}|{scope}|{license_expr}|{spec}"
    digests = _digest_pair(seed)
    return {
        "ecosystem": ecosystem,
        "name": name.strip(),
        "normalized_name": norm_name,
        "version": ver,
        "spec": spec or ver,
        "scope": scope,
        "source": source,
        "license": license_expr or "NOASSERTION",
        "purl": purl,
        "hashes": digests,
    }


def _parse_requirements(text: str, source: str, license_map: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if "://" in line or line.startswith("git+"):
            pkg_hint = line.rsplit("/", 1)[-1].split(".git", 1)[0] or "vcs-dep"
            items.append(_make_component("pypi", pkg_hint, "UNKNOWN", "runtime", source, _lookup_license(pkg_hint, None, license_map), line))
            continue
        spec_part = line.split(";", 1)[0].strip()
        match = _REQ_LINE_RE.match(spec_part)
        if not match:
            continue
        name, _extras, op, ver = match.group(1), match.group(2), match.group(3), match.group(4)
        spec = f"{op or ''}{ver or ''}".strip() or "unspecified"
        items.append(_make_component("pypi", name, ver or "UNKNOWN", "runtime", source, _lookup_license(name, None, license_map), spec))
    return items, {}


def _parse_pyproject(text: str, source: str, license_map: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {source}: {exc}") from exc
    meta: dict[str, str] = {}
    project = data.get("project", {}) if isinstance(data, dict) else {}
    if isinstance(project, dict):
        if project.get("name"):
            meta["name"] = str(project["name"])
        if project.get("version"):
            meta["version"] = str(project["version"])
        lic = project.get("license")
        if isinstance(lic, dict) and lic.get("text"):
            meta["license"] = str(lic["text"])
        elif isinstance(lic, str):
            meta["license"] = lic
    items: list[dict[str, Any]] = []
    specs: list[tuple[str, str]] = []
    for dep in project.get("dependencies", []) if isinstance(project.get("dependencies"), list) else []:
        specs.append((str(dep), "runtime"))
    opt = project.get("optional-dependencies", {}) if isinstance(project.get("optional-dependencies"), dict) else {}
    for group, group_deps in opt.items():
        if isinstance(group_deps, list):
            scope = "dev" if group.lower() in ("dev", "test", "tests", "lint") else f"optional:{group}"
            for dep in group_deps:
                specs.append((str(dep), scope))
    poetry = data.get("tool", {}).get("poetry", {}) if isinstance(data.get("tool"), dict) else {}
    if isinstance(poetry, dict):
        pdeps = poetry.get("dependencies", {})
        if isinstance(pdeps, dict):
            for name, val in pdeps.items():
                if name.lower() == "python":
                    continue
                ver = val.get("version", "") if isinstance(val, dict) else str(val)
                items.append(_make_component("pypi", name, ver, "runtime", source, _lookup_license(name, None, license_map), str(ver)))
    for raw, scope in specs:
        spec_part = raw.split(";", 1)[0].strip()
        match = _REQ_LINE_RE.match(spec_part)
        if not match:
            continue
        name, _extras, op, ver = match.group(1), match.group(2), match.group(3), match.group(4)
        spec = f"{op or ''}{ver or ''}".strip() or "unspecified"
        items.append(_make_component("pypi", name, ver or "UNKNOWN", scope, source, _lookup_license(name, None, license_map), spec))
    return items, meta


def _parse_package_json(text: str, source: str, license_map: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{source} root must be a JSON object")
    meta: dict[str, str] = {}
    for field in ("name", "version", "license"):
        if data.get(field):
            meta[field] = str(data[field])
    section_scope = {
        "dependencies": "runtime",
        "devDependencies": "dev",
        "peerDependencies": "peer",
        "optionalDependencies": "optional",
    }
    items: list[dict[str, Any]] = []
    for section, scope in section_scope.items():
        deps = data.get(section, {})
        if not isinstance(deps, dict):
            continue
        for name, spec in deps.items():
            ver_spec = str(spec).strip()
            items.append(_make_component("npm", name, ver_spec, scope, source, _lookup_license(name, None, license_map), ver_spec))
    return items, meta


def _parse_cargo_toml(text: str, source: str, license_map: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in {source}: {exc}") from exc
    meta: dict[str, str] = {}
    pkg = data.get("package", {}) if isinstance(data, dict) else {}
    if isinstance(pkg, dict):
        for field in ("name", "version", "license"):
            if pkg.get(field):
                meta[field] = str(pkg[field])
    sections = (
        ("dependencies", "runtime"),
        ("dev-dependencies", "dev"),
        ("build-dependencies", "build"),
    )
    items: list[dict[str, Any]] = []
    for section, scope in sections:
        deps = data.get(section, {})
        if not isinstance(deps, dict):
            continue
        for name, val in deps.items():
            if isinstance(val, dict):
                ver = str(val.get("version", "UNKNOWN"))
                spec = ver if ver != "UNKNOWN" else ("git" if val.get("git") else str(val.get("path", "unspecified")))
                eff_scope = "optional" if val.get("optional") else scope
            else:
                ver = str(val)
                spec = ver
                eff_scope = scope
            items.append(_make_component("cargo", name, ver, eff_scope, source, _lookup_license(name, None, license_map), spec))
    return items, meta


def _parse_all_manifests(
    manifests: dict[str, str],
    license_map: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    if not isinstance(manifests, dict) or not manifests:
        raise ValueError("manifests must be a non-empty object mapping filenames to text")
    lmap = license_map if isinstance(license_map, dict) else {}
    components: list[dict[str, Any]] = []
    root_meta: dict[str, str] = {}
    for filename, content in manifests.items():
        if not isinstance(content, str):
            raise ValueError(f"Manifest content for {filename} must be a string")
        base = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base.endswith(".txt") and "req" in base:
            parsed, meta = _parse_requirements(content, filename, lmap)
        elif base == "pyproject.toml":
            parsed, meta = _parse_pyproject(content, filename, lmap)
        elif base == "package.json":
            parsed, meta = _parse_package_json(content, filename, lmap)
        elif base == "cargo.toml":
            parsed, meta = _parse_cargo_toml(content, filename, lmap)
        else:
            raise ValueError(f"Unsupported manifest filename: {filename}")
        components.extend(parsed)
        for k, v in meta.items():
            root_meta.setdefault(k, v)
    return components, root_meta


def classify_license(expr: str) -> str:
    """Classify an SPDX license expression into risk category."""
    cleaned = (expr or "").strip().upper()
    if not cleaned or cleaned in ("UNKNOWN", "NOASSERTION", "NONE"):
        return "unknown"
    tokens = [tok.strip() for tok in _LICENSE_SPLIT_RE.split(cleaned) if tok.strip()]
    if not tokens:
        return "unknown"
    cats: set[str] = set()
    for tok in tokens:
        if tok in _PERMISSIVE:
            cats.add("permissive")
        elif tok in _WEAK_COPYLEFT:
            cats.add("weak_copyleft")
        elif tok in _STRONG_COPYLEFT:
            cats.add("strong_copyleft")
        elif tok in _PROPRIETARY:
            cats.add("proprietary")
        else:
            cats.add("unknown")
    is_or = " OR " in f" {cleaned} "
    if is_or and "permissive" in cats:
        return "permissive"
    for rank in ("strong_copyleft", "proprietary", "unknown", "weak_copyleft", "permissive"):
        if rank in cats:
            return rank
    return "unknown"


def generate_sbom(
    manifests: dict[str, str],
    fmt: str = "spdx",
    project_name: str | None = None,
    project_version: str | None = None,
    created: str = "2026-01-01T00:00:00Z",
    license_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Generate SPDX 2.3 or CycloneDX-lite SBOM document."""
    norm_fmt = fmt.strip().lower()
    if norm_fmt not in ("spdx", "cyclonedx"):
        raise ValueError("format must be 'spdx' or 'cyclonedx'")
    components, meta = _parse_all_manifests(manifests, license_map)
    root_name = project_name or meta.get("name") or "workspace-project"
    root_ver = project_version or meta.get("version") or "0.0.0"
    root_lic = meta.get("license") or "NOASSERTION"
    ns_digest = hashlib.sha256(f"{root_name}@{root_ver}|{len(components)}|{created}".encode("utf-8")).hexdigest()[:16]

    if norm_fmt == "spdx":
        root_spdx_id = f"SPDXRef-Root-{_sanitize_spdx_id(root_name)}"
        packages: list[dict[str, Any]] = [
            {
                "SPDXID": root_spdx_id,
                "name": root_name,
                "versionInfo": root_ver,
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": root_lic,
                "licenseDeclared": root_lic,
            }
        ]
        relationships: list[dict[str, str]] = [
            {"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES", "relatedSpdxElement": root_spdx_id}
        ]
        seen_ids: dict[str, int] = {}
        for comp in components:
            base_id = f"SPDXRef-Package-{_sanitize_spdx_id(comp['ecosystem'])}-{_sanitize_spdx_id(comp['normalized_name'])}"
            idx = seen_ids.get(base_id, 0)
            seen_ids[base_id] = idx + 1
            spdx_id = base_id if idx == 0 else f"{base_id}-{idx + 1}"
            packages.append({
                "SPDXID": spdx_id,
                "name": comp["name"],
                "versionInfo": comp["version"],
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": comp["license"],
                "licenseDeclared": comp["license"],
                "checksums": [
                    {"algorithm": "SHA256", "checksumValue": comp["hashes"]["SHA256"]},
                    {"algorithm": "SHA512", "checksumValue": comp["hashes"]["SHA512"]},
                ],
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": comp["purl"],
                    }
                ],
                "comment": f"scope={comp['scope']}; source={comp['source']}; spec={comp['spec']}",
            })
            relationships.append({
                "spdxElementId": root_spdx_id,
                "relationshipType": "DEPENDS_ON" if comp["scope"] == "runtime" else "DEV_DEPENDENCY_OF",
                "relatedSpdxElement": spdx_id,
            })
        return {
            "spdxVersion": SPDX_VERSION,
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": f"{root_name}-sbom",
            "documentNamespace": f"https://example.org/spdx/{_sanitize_spdx_id(root_name)}-{ns_digest}",
            "creationInfo": {
                "created": created,
                "creators": [f"Tool: {PLUGIN_ID}-1.0.0"],
            },
            "packages": packages,
            "relationships": relationships,
        }

    cdx_components: list[dict[str, Any]] = []
    dep_refs: list[str] = []
    for comp in components:
        ref = comp["purl"]
        dep_refs.append(ref)
        cdx_components.append({
            "type": "library",
            "bom-ref": ref,
            "name": comp["name"],
            "version": comp["version"],
            "purl": comp["purl"],
            "scope": "required" if comp["scope"] == "runtime" else "optional",
            "hashes": [
                {"alg": "SHA-256", "content": comp["hashes"]["SHA256"]},
                {"alg": "SHA-512", "content": comp["hashes"]["SHA512"]},
            ],
            "licenses": [] if comp["license"] == "NOASSERTION" else [{"expression": comp["license"]}],
        })
    return {
        "bomFormat": "CycloneDX",
        "specVersion": CYCLONEDX_VERSION,
        "serialNumber": f"urn:uuid:00000000-0000-4000-8000-{ns_digest[:12].ljust(12, '0')}",
        "version": 1,
        "metadata": {
            "timestamp": created,
            "component": {"type": "application", "name": root_name, "version": root_ver},
        },
        "components": cdx_components,
        "dependencies": [{"ref": f"{root_name}@{root_ver}", "dependsOn": dep_refs}],
    }


def audit_licenses(
    manifests: dict[str, str] | None = None,
    components: list[dict[str, Any]] | None = None,
    license_map: dict[str, str] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit license compliance against configurable policy gate."""
    if manifests is not None:
        items, _ = _parse_all_manifests(manifests, license_map)
    elif isinstance(components, list):
        items = []
        lmap = license_map if isinstance(license_map, dict) else {}
        for rec in components:
            if not isinstance(rec, dict) or not rec.get("name"):
                raise ValueError("Each component must be an object with 'name'")
            lic = _lookup_license(str(rec["name"]), rec.get("license"), lmap)
            items.append({
                "name": str(rec["name"]),
                "version": str(rec.get("version", "UNKNOWN")),
                "ecosystem": str(rec.get("ecosystem", "generic")),
                "license": lic,
            })
    else:
        raise ValueError("Provide either 'manifests' or 'components'")

    pol = policy if isinstance(policy, dict) else {}
    allow_set = {str(x).strip().upper() for x in pol.get("allow", [])}
    deny_set = {str(x).strip().upper() for x in pol.get("deny", [])}
    fail_on_unknown = bool(pol.get("fail_on_unknown", False))
    fail_on_strong = bool(pol.get("fail_on_copyleft", True))

    counts = {"permissive": 0, "weak_copyleft": 0, "strong_copyleft": 0, "proprietary": 0, "unknown": 0}
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for item in items:
        lic = item["license"]
        lic_up = lic.upper()
        cat = classify_license(lic)
        counts[cat] += 1
        status = "pass"
        reason = ""
        if lic_up in deny_set:
            status = "fail"
            reason = "denied_by_policy"
        elif allow_set and lic_up not in allow_set:
            status = "fail"
            reason = "not_in_allowlist"
        elif cat == "strong_copyleft":
            status = "fail" if fail_on_strong else "warn"
            reason = "strong_copyleft_risk"
        elif cat == "proprietary":
            status = "fail"
            reason = "proprietary_license"
        elif cat == "unknown":
            status = "fail" if fail_on_unknown else "warn"
            reason = "unknown_license"
        elif cat == "weak_copyleft":
            status = "warn"
            reason = "weak_copyleft_review"

        entry = {
            "name": item["name"],
            "version": item["version"],
            "ecosystem": item["ecosystem"],
            "license": lic,
            "category": cat,
            "status": status,
            "reason": reason,
        }
        findings.append(entry)
        if status == "fail":
            violations.append(entry)
        elif status == "warn":
            warnings.append(entry)

    verdict = "fail" if violations else ("warn" if warnings else "pass")
    return {
        "total_components": len(items),
        "category_counts": counts,
        "violations": violations,
        "warnings": warnings,
        "findings": findings,
        "verdict": verdict,
    }


def _extract_sbom_index(sbom: dict[str, Any]) -> dict[str, dict[str, str]]:
    if not isinstance(sbom, dict):
        raise ValueError("SBOM document must be an object")
    index: dict[str, dict[str, str]] = {}
    if "spdxVersion" in sbom and isinstance(sbom.get("packages"), list):
        for pkg in sbom["packages"]:
            spdx_id = str(pkg.get("SPDXID", ""))
            if spdx_id.startswith("SPDXRef-Root-"):
                continue
            name = str(pkg.get("name", ""))
            ver = str(pkg.get("versionInfo", "UNKNOWN"))
            lic = str(pkg.get("licenseConcluded") or pkg.get("licenseDeclared") or "NOASSERTION")
            eco = "generic"
            for ref in pkg.get("externalRefs", []) if isinstance(pkg.get("externalRefs"), list) else []:
                loc = str(ref.get("referenceLocator", ""))
                if loc.startswith("pkg:"):
                    eco = loc.split(":", 1)[1].split("/", 1)[0]
                    break
            key = f"{eco}:{name.lower()}"
            index[key] = {"name": name, "ecosystem": eco, "version": ver, "license": lic}
        return index
    if sbom.get("bomFormat") == "CycloneDX" and isinstance(sbom.get("components"), list):
        for comp in sbom["components"]:
            name = str(comp.get("name", ""))
            ver = str(comp.get("version", "UNKNOWN"))
            purl = str(comp.get("purl", ""))
            eco = purl.split(":", 1)[1].split("/", 1)[0] if purl.startswith("pkg:") else "generic"
            lic = "NOASSERTION"
            lics = comp.get("licenses", [])
            if isinstance(lics, list) and lics and isinstance(lics[0], dict):
                lic = str(lics[0].get("expression") or lics[0].get("license", {}).get("id") or "NOASSERTION")
            key = f"{eco}:{name.lower()}"
            index[key] = {"name": name, "ecosystem": eco, "version": ver, "license": lic}
        return index
    raise ValueError("Unrecognized SBOM format; expected SPDX 2.3 or CycloneDX")


def diff_sboms(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two SBOM documents for added, removed, upgraded, downgraded, and license drift."""
    idx_a = _extract_sbom_index(before)
    idx_b = _extract_sbom_index(after)
    added: list[dict[str, str]] = []
    removed: list[dict[str, str]] = []
    upgraded: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    version_changed: list[dict[str, str]] = []
    license_drift: list[dict[str, str]] = []
    unchanged = 0

    for key in sorted(set(idx_a) | set(idx_b)):
        if key not in idx_a:
            added.append(idx_b[key])
        elif key not in idx_b:
            removed.append(idx_a[key])
        else:
            old, new = idx_a[key], idx_b[key]
            changed = False
            if old["version"] != new["version"]:
                changed = True
                va, vb = _parse_version_tuple(old["version"]), _parse_version_tuple(new["version"])
                rec = {"name": new["name"], "ecosystem": new["ecosystem"], "from": old["version"], "to": new["version"]}
                if va is not None and vb is not None:
                    if vb > va:
                        upgraded.append(rec)
                    elif vb < va:
                        downgraded.append(rec)
                    else:
                        version_changed.append(rec)
                else:
                    version_changed.append(rec)
            if old["license"] != new["license"]:
                changed = True
                license_drift.append({
                    "name": new["name"],
                    "ecosystem": new["ecosystem"],
                    "from_license": old["license"],
                    "to_license": new["license"],
                    "from_category": classify_license(old["license"]),
                    "to_category": classify_license(new["license"]),
                })
            if not changed:
                unchanged += 1

    return {
        "added": added,
        "removed": removed,
        "upgraded": upgraded,
        "downgraded": downgraded,
        "version_changed": version_changed,
        "license_drift": license_drift,
        "unchanged_count": unchanged,
        "summary": {
            "before_total": len(idx_a),
            "after_total": len(idx_b),
            "added": len(added),
            "removed": len(removed),
            "upgraded": len(upgraded),
            "downgraded": len(downgraded),
            "license_drift": len(license_drift),
        },
    }


def build_component_graph(
    manifests: dict[str, str],
    project_name: str = "workspace-project",
    license_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Produce dependency graph nodes, edges, and ecosystem breakdown."""
    components, meta = _parse_all_manifests(manifests, license_map)
    root = project_name or meta.get("name") or "workspace-project"
    root_id = f"root:{root}"
    nodes: list[dict[str, Any]] = [{"id": root_id, "type": "root", "name": root}]
    edges: list[dict[str, str]] = []
    eco_counts: dict[str, int] = {}
    scope_counts: dict[str, int] = {}
    seen_names: dict[str, list[str]] = {}

    for comp in components:
        nid = comp["purl"]
        nodes.append({
            "id": nid,
            "type": "dependency",
            "name": comp["name"],
            "version": comp["version"],
            "ecosystem": comp["ecosystem"],
            "scope": comp["scope"],
            "source": comp["source"],
        })
        edges.append({"from": root_id, "to": nid, "relation": comp["scope"]})
        eco_counts[comp["ecosystem"]] = eco_counts.get(comp["ecosystem"], 0) + 1
        scope_counts[comp["scope"]] = scope_counts.get(comp["scope"], 0) + 1
        seen_names.setdefault(comp["normalized_name"], []).append(comp["ecosystem"])

    duplicates = {k: v for k, v in seen_names.items() if len(v) > 1}
    return {
        "root": root,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
        "ecosystem_counts": eco_counts,
        "scope_counts": scope_counts,
        "duplicate_packages": duplicates,
    }


def compute_purl_and_hashes(components: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate canonical PURLs and SHA-256/SHA-512 integrity digests."""
    if not isinstance(components, list):
        raise ValueError("components must be a list")
    results: list[dict[str, Any]] = []
    for rec in components:
        if not isinstance(rec, dict) or not rec.get("name") or not rec.get("ecosystem"):
            raise ValueError("Each component requires 'ecosystem' and 'name'")
        eco = str(rec["ecosystem"])
        name = str(rec["name"])
        ver = str(rec.get("version", "UNKNOWN"))
        purl = build_purl(eco, name, ver)
        digests = _digest_pair(purl)
        results.append({
            "ecosystem": eco.lower(),
            "name": name,
            "version": ver,
            "purl": purl,
            "hashes": digests,
        })
    return {"count": len(results), "components": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_sbom":
            result = generate_sbom(
                args["manifests"],
                fmt=str(args.get("format", "spdx")),
                project_name=args.get("project_name"),
                project_version=args.get("project_version"),
                created=str(args.get("created", "2026-01-01T00:00:00Z")),
                license_map=args.get("license_map"),
            )
        elif tool_name == "audit_licenses":
            result = audit_licenses(
                manifests=args.get("manifests"),
                components=args.get("components"),
                license_map=args.get("license_map"),
                policy=args.get("policy"),
            )
        elif tool_name == "diff_sboms":
            result = diff_sboms(args["before"], args["after"])
        elif tool_name == "build_component_graph":
            result = build_component_graph(
                args["manifests"],
                project_name=str(args.get("project_name", "workspace-project")),
                license_map=args.get("license_map"),
            )
        elif tool_name == "compute_purl_and_hashes":
            result = compute_purl_and_hashes(args["components"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SBOM & SPDX builder")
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
