# SemVer Release Planner / 语义化版本发布规划器

Pure-Python 3.12 stdlib SemVer 2.0.0 release planner, conventional-commit parser, version-range evaluator, and release note generator.
纯 Python 3.12 标准库离线语义化版本发布规划插件，支持约定式提交解析、预发布版本号递增、版本范围匹配与发布说明生成。

- Homepage: <https://superai.fan/plugins/semver-release-plan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Conventional Commit Parsing**: Parse `feat`, `fix`, `perf`, `refactor`, scopes, `!` markers, `BREAKING CHANGE` footers, and issue references.
  **约定式提交解析**：识别提交类型、作用域、破坏性变更标记、脚注与 Issue 引用。
- **SemVer 2.0.0 Version Bumping**: Compute next release versions with 0.x.y semantics, `alpha`/`beta`/`rc` prerelease progression, and build metadata.
  **SemVer 版本计算**：遵循 2.0.0 规范与 0.x 规则，支持 `alpha`/`beta`/`rc` 预发布通道与构建元数据。
- **Range Evaluation**: Evaluate `^`, `~`, `>=`, `<=`, `>`, `<`, `!=`, hyphen ranges, wildcards (`*`, `1.x`), and `||` unions.
  **版本范围求值**：支持多种范围表达式校验与候选版本筛选。
- **Release Notes & Upgrade Warnings**: Generate structured JSON and Markdown changelogs highlighting breaking changes and upgrade actions.
  **发布说明生成**：输出结构化 JSON 与 Markdown 更新日志及破坏性变更升级提醒。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_conventional_commits` | Parse conventional commits into structured records with breaking-change detection. |
| `compute_next_version` | Compute next SemVer 2.0.0 version from current version, commits, and optional prerelease tag. |
| `evaluate_version_range` | Evaluate whether versions satisfy a SemVer range expression. |
| `generate_release_notes` | Generate grouped release notes in Markdown and JSON with upgrade warnings. |
| `plan_release` | End-to-end release plan combining commit analysis, next version, range check, and notes. |

## CLI Usage / 命令行用法

```bash
python -m src.semver_release_plan --list-tools
python -m src.semver_release_plan --tool compute_next_version --args '{"current_version": "1.2.3", "commits": ["feat(api): add batch mode"]}'
```

## Python API Example / Python 调用示例

```python
from src.semver_release_plan import handle_tool

out = handle_tool("plan_release", {
    "current_version": "1.4.0",
    "commits": ["feat(core): add cache", "fix(cli): handle empty input"],
})
print(out["ok"], out["result"]["next_version"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
