# Conventional Commit & Release Planner (`semver-release-mgr`)

语义化发版与里程碑规划器 — Pure Python stdlib MCP plugin for parsing Conventional Commits, planning SemVer bumps (including prerelease channels and `0.x` rules), extracting breaking changes, and building release notes plus readiness gate checklists.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_conventional_commits` | Parse commit messages into structured Conventional Commit records with validation diagnostics and issue references. | 将提交信息解析为结构化 Conventional Commits 记录，附带规范校验与关联单号提取。 |
| `plan_semver_release` | Calculate the next SemVer version from current version and commits, supporting `alpha`/`beta`/`rc` prereleases, graduation, and `0.x` policies. | 根据当前版本与提交列表计算下一语义化版本号，支持预发布通道、转正及 `0.x` 策略。 |
| `extract_breaking_changes` | Extract `!` markers and `BREAKING CHANGE:` footers, grouped by scope with migration impact classification. | 提取 `!` 标记与 `BREAKING CHANGE:` 脚注，按作用域分组并评估迁移影响。 |
| `build_release_checklist` | Generate Markdown release notes and a release-gate readiness checklist with risk classification. | 生成 Markdown 发版说明与带风险等级的发版门禁检查清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.semver_release_mgr --list-tools
python -m src.semver_release_mgr --tool plan_semver_release --args '{"current_version":"1.2.3","commits":["feat(api): add batch endpoint","fix(cli): handle empty input"]}'
python -m src.semver_release_mgr --tool build_release_checklist --args '{"current_version":"1.2.3","commits":["feat(auth)!: drop legacy token\n\nBREAKING CHANGE: Use v2 bearer tokens."],"tag_prefix":"v"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `dataclasses`, `json`, `re`, `typing`).
- Zero network access, zero subprocess execution, zero dynamic code execution.
