# Changelog to Bilingual Release Blog Studio / 变更日志转双语发版博客工坊

**Plugin ID:** `superai-release-blog-draft`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library studio converting structured release notes into ready-to-publish launch communications: bilingual EN/ZH blog drafts in Markdown, zero-CDN self-contained HTML articles with highlight cards and migration callouts, character-budgeted social thread snippets, and release-readiness scoring.

纯 Python 3.12 标准库实现的发版博客与公告工坊，将结构化版本更新记录编译为中英文双语发版博客 Markdown、含亮点卡片与迁移警示框的零外链 HTML 文章、受字符上限约束的社媒串文，以及发版内容完整度评分。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_release_blog` | Compile structured release data into a bilingual Markdown blog draft. | 将结构化版本信息编译为中英文双语发版博客 Markdown。 |
| `build_social_thread` | Split highlights into character-capped social announcement posts. | 将核心亮点拆分为符合字数上限的社媒串文片段。 |
| `render_release_blog_html` | Render a zero-CDN self-contained HTML release announcement post. | 渲染含亮点卡片与迁移提示框的零外链 HTML 发布页。 |
| `score_release_draft` | Check release-note completeness, highlights, and migration guidance. | 核查版本亮点、破坏性变更迁移提示与链接规范度。 |

## CLI Usage / 命令行用法

```bash
python -m src.release_blog_draft --list-tools

python -m src.release_blog_draft --tool build_release_blog --args '{"release":{"product":"WidgetKit","version":"2.0.0","date":"2026-12-26","highlights":["Faster engine"],"added":["Dark mode"]}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
