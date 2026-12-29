# Pre-Release Readiness & Version Sync Auditor (`release-cut-audit`)

发版前版本号同步与就绪审计器 — Pure Python stdlib MCP plugin verifying version parity across repository manifests (`pyproject.toml`, `package.json`, `superai-plugin.json`, `CHANGELOG.md`, `README.md`, `__init__.py`), scanning stale `TODO`/`FIXME`/`HACK` markers, and emitting a go/no-go release gate report.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_version_sync` | Extract and compare versions across manifest and doc files against an expected release version. | 提取并比对多份清单与文档中的版本号是否与目标发版版本一致。 |
| `scan_stale_markers` | Scan text files for `TODO`, `FIXME`, `HACK`, `XXX`, or `BLOCKER` annotations by severity. | 扫描源码与文档中的遗留 `TODO`/`FIXME`/`HACK`/`BLOCKER` 标记。 |
| `audit_changelog_entry` | Verify `CHANGELOG.md` has a section for the target version with release date and content. | 校验 `CHANGELOG.md` 是否包含目标版本条目、日期与有效变更内容。 |
| `evaluate_release_gate` | Produce a go/no-go release readiness decision combining version sync, changelog, and marker scans. | 综合版本一致性、变更日志与遗留标记产出 Go/No-Go 发版门禁报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.release_cut_audit --list-tools
python -m src.release_cut_audit --tool check_version_sync --args '{"files":{"package.json":"{\"version\":\"1.2.0\"}","pyproject.toml":"version = \"1.2.0\""},"expected_version":"1.2.0"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Zero filesystem scanning, zero network calls, zero subprocess execution.
