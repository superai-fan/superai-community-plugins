# SKILL.md Frontmatter Linter / SKILL.md 前置元数据检查器

Pure-Python 3.12 stdlib offline linter for `SKILL.md` YAML-subset frontmatter, Markdown structure, fenced code blocks, relative links, discoverability score, and fix suggestions.
纯 Python 3.12 标准库离线 `SKILL.md` 规范检查插件，支持前置元数据解析、触发词检查、章节与代码块校验、相对链接检查与自动修复建议。

- Homepage: <https://superai.fan/plugins/skill-front-linter>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **YAML-Subset Frontmatter Parser**: Parse `--- ... ---` headers supporting scalars, quoted strings, booleans, numbers, inline arrays, block lists, and folded descriptions.
  **前置元数据解析**：无第三方依赖解析 YAML 子集头字段与正文内容。
- **Structure & Code-Fence Lint**: Verify required `name`/`description`, kebab-case naming, length limits, recommended sections, heading skips, and balanced fenced code blocks.
  **结构与代码块检查**：校验必需字段、命名规范、长度限制、推荐章节与围栏代码块闭合性。
- **Relative Link Audit**: Extract Markdown links and verify relative targets against an optional file inventory while flagging unsafe URI schemes.
  **相对链接检查**：核对文档中的相对路径引用并识别不安全链接协议。
- **Discoverability Score & Auto-Fixes**: Compute 0–100 discoverability score (`A`–`F`) and emit concrete remediation suggestions plus normalized frontmatter YAML.
  **可发现性评分与修复建议**：输出 0–100 分可发现性评级及规范化前置头示例。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_skill_frontmatter` | Parse YAML-subset frontmatter and body from a `SKILL.md` string. |
| `lint_skill_structure` | Lint frontmatter fields, headings, sections, and fenced code blocks. |
| `check_relative_links` | Audit Markdown inline links against an optional list of available files. |
| `score_discoverability` | Score trigger clarity, structure, keywords, and examples (0–100, grade A–F). |
| `suggest_skill_fixes` | Generate actionable fix suggestions and normalized frontmatter YAML. |

## CLI Usage / 命令行用法

```bash
python -m src.skill_front_linter --list-tools
python -m src.skill_front_linter --tool score_discoverability --args '{"content": "---\nname: demo-skill\ndescription: Use when validating configs.\n---\n# Demo\n## Workflow\n1. Check.\n## Examples\n```bash\necho ok\n```\n"}'
```

## Python API Example / Python 调用示例

```python
from src.skill_front_linter import handle_tool

doc = "---\nname: api-review\ndescription: Use when reviewing REST API specs.\n---\n# API Review\n## Workflow\n- Inspect schema.\n## Examples\nExample call.\n"
out = handle_tool("lint_skill_structure", {"content": doc})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
