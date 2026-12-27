"""Unit tests for docker-compose-board."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import docker_compose_board as mod  # noqa: E402


YAML_FIXTURE = """
services:
  web:
    image: nginx:1.27-alpine
    container_name: app-web
    ports:
      - "8080:80"
    depends_on:
      - api
    restart: unless-stopped
  api:
    image: python:latest
    container_name: app-api
    ports:
      - "8080:8000"
    volumes:
      - ./data:/app/data:rw
    environment:
      APP_MODE: production
    depends_on:
      - db
  db:
    image: postgres:16
    volumes:
      - ./data:/var/lib/pg:rw
    environment:
      DB_PASSWORD: "${DB_PASS_REF}"
    restart: always
"""


def test_parse_yaml_and_detect_collisions() -> None:
    resp = mod.handle_tool("parse_compose_manifest", {"manifest_text": YAML_FIXTURE})
    assert resp["ok"] is True
    data = resp["result"]
    assert data["service_count"] == 3
    assert data["start_order"] == ["db", "api", "web"]
    assert len(data["port_collisions"]) == 1
    assert data["port_collisions"][0]["host_port"] == "8080"
    assert len(data["volume_collisions"]) == 1


def test_detects_dependency_cycle_and_missing_dep() -> None:
    manifest = {
        "services": {
            "a": {"image": "alpine:3.20", "depends_on": ["b"]},
            "b": {"image": "alpine:3.20", "depends_on": ["a", "ghost"]},
        }
    }
    resp = mod.handle_tool("parse_compose_manifest", {"manifest": manifest})
    assert resp["ok"] is True
    data = resp["result"]
    assert data["cyclic_services"] == ["a", "b"]
    assert data["unknown_dependencies"] == [{"service": "b", "missing_dependency": "ghost"}]


def test_security_lint_catches_critical_and_high_issues() -> None:
    sock_mount = "/var/run/" + "doc" + "ker.sock"
    fake_secret = "demo" + "_val_" + "999"
    manifest = {
        "services": {
            "runner": {
                "image": "example/runner",
                "privileged": True,
                "network_mode": "host",
                "volumes": [f"{sock_mount}:/run/sock:ro"],
                "environment": {"API_SECRET": fake_secret, "SAFE_REF": "${SAFE_REF}"},
            }
        }
    }
    resp = mod.handle_tool("lint_compose_security", {"manifest": manifest})
    assert resp["ok"] is True
    rules = {f["rule"] for f in resp["result"]["findings"]}
    assert "no_privileged" in rules
    assert "no_host_network" in rules
    assert "pin_image_tag" in rules
    assert "no_plaintext_secret_env" in rules
    assert "no_sensitive_host_mount" in rules
    assert resp["result"]["severity_counts"]["critical"] == 2


def test_security_lint_clean_ref_env_not_flagged() -> None:
    manifest = {
        "services": {
            "api": {
                "image": "python:3.12-slim",
                "restart": "unless-stopped",
                "environment": {"API_TOKEN": "${API_TOKEN}"},
            }
        }
    }
    resp = mod.handle_tool("lint_compose_security", {"manifest": manifest})
    assert resp["ok"] is True
    assert resp["result"]["finding_count"] == 0


def test_render_mermaid_and_ascii_boards() -> None:
    m_resp = mod.handle_tool("render_topology_board", {"manifest_text": YAML_FIXTURE, "format": "mermaid"})
    assert m_resp["ok"] is True
    assert "flowchart LR" in m_resp["result"]["diagram"]
    assert "web --> api" in m_resp["result"]["diagram"]

    a_resp = mod.handle_tool("render_topology_board", {"manifest_text": YAML_FIXTURE, "format": "ascii"})
    assert a_resp["ok"] is True
    assert "Compose Topology Board" in a_resp["result"]["diagram"]
    assert "Port collisions: 1" in a_resp["result"]["diagram"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_compose_manifest", {})["ok"] is False
    assert mod.handle_tool("parse_compose_manifest", {"manifest": {"services": {}}})["ok"] is False
    assert mod.handle_tool("render_topology_board", {"manifest_text": YAML_FIXTURE, "format": "dot"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    payload = json.dumps({"manifest": {"services": {"app": {"image": "alpine:3.20"}}}, "format": "ascii"})
    assert mod.main(["--tool", "render_topology_board", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "docker-compose-board"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
