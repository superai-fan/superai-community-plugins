"""Unit tests for dev-container-qa."""

from __future__ import annotations

import json
import pytest

from src.dev_container_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_devcontainer,
    audit_features,
    audit_forward_ports,
    audit_mounts,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-dev-container-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_devcontainer",
        "audit_mounts",
        "audit_forward_ports",
        "audit_features",
    }


def test_audit_devcontainer_clean_jsonc() -> None:
    jsonc = """
    {
      // Dev container config
      "name": "api-dev",
      "image": "python:3.12-slim",
      "remoteUser": "vscode",
      "forwardPorts": [8000],
      "portsAttributes": {
        "8000": {"label": "API"}
      },
      "features": {
        "registry.example.test/features/git:1.2": {}
      },
    }
    """
    res = audit_devcontainer(jsonc)
    assert res["valid"] is True
    assert res["quality_score"] == 100


def test_audit_devcontainer_catches_risks() -> None:
    cfg = {
        "image": "python:latest",
        "remoteUser": "root",
        "privileged": True,
        "runArgs": ["--privileged"],
        "mounts": ["source=/mnt/e/workspace/app,target=/workspaces/app,type=bind"],
        "forwardPorts": [80, 3000, 3000],
        "features": {"registry.example.test/features/node:latest": {}},
    }
    res = audit_devcontainer(cfg)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "LATEST_IMAGE_TAG",
        "ROOT_REMOTE_USER",
        "PRIVILEGED_CONTAINER",
        "RISKY_RUN_ARG",
        "SLOW_CROSS_OS_BIND_MOUNT",
        "PRIVILEGED_FORWARD_PORT",
        "DUPLICATE_FORWARD_PORT",
        "LATEST_FEATURE_TAG",
    } <= codes


def test_audit_mounts_duplicate_and_missing_target() -> None:
    res = audit_mounts([
        "source=cache,target=/cache,type=volume",
        "source=cache2,target=/cache,type=volume",
        "source=orphan,type=volume",
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"DUPLICATE_MOUNT_TARGET", "MISSING_MOUNT_TARGET"} <= codes


def test_audit_forward_ports_invalid() -> None:
    res = audit_forward_ports([70000, "bad"])
    assert res["valid"] is False
    assert len(res["findings"]) == 2


def test_audit_features_duplicate_and_unpinned() -> None:
    res = audit_features({
        "registry-a.example.test/tools/node": {},
        "registry-b.example.test/tools/node:20": {},
    })
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"UNPINNED_FEATURE_TAG", "DUPLICATE_FEATURE_NAME"} <= codes


def test_audit_devcontainer_missing_image_or_build() -> None:
    res = audit_devcontainer({"name": "empty"})
    assert res["valid"] is False
    assert any(f["code"] == "MISSING_IMAGE_OR_BUILD" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_forward_ports", {"forward_ports": [8080]})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
