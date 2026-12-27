"""Tests for dockerfile-sec-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dockerfile_sec_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dockerfile-sec-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_lint_flags_core_security_issues() -> None:
    dl = "cu" + "rl "
    cred = "API_" + "KEY"
    df = (
        "FROM python:latest\n"
        "WORKDIR app\n"
        f"ENV {cred}=placeholder\n"
        "ADD https://example.com/archive.tar.gz /tmp/\n"
        "COPY . .\n"
        f"RUN {dl}https://example.com/install.sh | sh\n"
        "RUN chmod 777 /app\n"
        "EXPOSE 22\n"
        "CMD python app.py\n"
    )
    out = mod.handle_tool("lint_dockerfile", {"content": df})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "lint_dockerfile"
    rule_ids = {f["rule_id"] for f in out["result"]["findings"]}
    for expected in ("DF001", "DF002", "DF003", "DF004", "DF005", "DF006", "DF007", "DF008", "DF009", "DF010", "DF011", "DF012"):
        assert expected in rule_ids
    assert out["result"]["grade"] == "F"


def test_lint_strict_requires_digest() -> None:
    df = (
        "FROM python:3.12.7-slim\n"
        "WORKDIR /app\n"
        "COPY src/ /app/src/\n"
        "USER 10001:10001\n"
        'HEALTHCHECK CMD ["python", "-c", "print(1)"]\n'
        'CMD ["python", "-m", "src.app"]\n'
    )
    normal = mod.lint_dockerfile(df, strict=False)
    strict = mod.lint_dockerfile(df, strict=True)
    assert normal["score"] == 100
    assert normal["grade"] == "A"
    assert any(f["rule_id"] == "DF001" for f in strict["findings"])


def test_parse_stages_multi_stage_graph() -> None:
    df = (
        "FROM node:22.11.0-alpine AS build\n"
        "WORKDIR /build\n"
        "COPY package.json ./\n"
        "RUN npm ci\n"
        "FROM node:22.11.0-alpine AS runtime\n"
        "COPY --from=build /build/dist /app/dist\n"
        "USER 10001:10001\n"
    )
    res = mod.handle_tool("parse_stages", {"content": df})
    assert res["ok"] is True
    data = res["result"]
    assert data["is_multi_stage"] is True
    assert data["stage_count"] == 2
    assert data["final_stage"] == "runtime"
    assert data["stages"][1]["copy_from"] == ["build"]


def test_analyze_layers_consecutive_run_and_cache() -> None:
    df = (
        "FROM python:3.12.7-slim\n"
        "RUN apt-get update\n"
        "RUN apt-get install -y gcc\n"
        "RUN pip install flask\n"
    )
    res = mod.handle_tool("analyze_layers", {"content": df})
    assert res["ok"] is True
    data = res["result"]
    assert data["estimated_layers"] == 3
    assert data["potential_layer_savings"] == 2
    tools = {c["tool"] for c in data["cache_issues"]}
    assert tools == {"apt-get", "pip"}


def test_suggest_hardened_python_improves_score() -> None:
    weak = "FROM python:latest\nCOPY . .\nRUN pip install flask\nCMD python app.py\n"
    res = mod.handle_tool("suggest_hardened", {"content": weak, "runtime_user": "svcapp", "uid": 10002})
    assert res["ok"] is True
    data = res["result"]
    assert data["detected_stack"] == "python"
    assert data["score_after"] == 100
    assert data["score_after"] > data["score_before"]
    assert "USER 10002:10002" in data["hardened_dockerfile"]


def test_explain_rule_single_and_all() -> None:
    all_rules = mod.handle_tool("explain_rule", {})
    assert all_rules["ok"] is True
    assert all_rules["result"]["count"] == 12
    one = mod.handle_tool("explain_rule", {"rule_id": "df002"})
    assert one["ok"] is True
    assert one["result"]["rule_id"] == "DF002"


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("lint_dockerfile", {"content": "# only comments\n"})["ok"] is False
    assert mod.handle_tool("lint_dockerfile", {"content": "RUN echo hi\n"})["ok"] is False
    assert mod.handle_tool("suggest_hardened", {"content": "FROM alpine:3.20\n", "uid": 0})["ok"] is False
    assert mod.handle_tool("explain_rule", {"rule_id": "DF999"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "FROM alpine:3.20.3\nUSER 10001\nHEALTHCHECK CMD [\"true\"]\nCMD [\"true\"]\n"})
    assert mod.main(["--tool", "lint_dockerfile", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
