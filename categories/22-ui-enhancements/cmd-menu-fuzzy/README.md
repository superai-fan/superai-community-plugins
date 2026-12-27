# Weighted Fuzzy Search & Command Ranker (`superai-cmd-menu-fuzzy`)

## English

Pure Python 3.12 standard-library MCP plugin for command-palette subsequence fuzzy search, camelCase/boundary/prefix weighted scoring, frecency decay boosting, XSS-safe `<mark>` highlight spans, and catalog hygiene audits.

### Tools

- `fuzzy_rank_commands`: Match and rank command objects against a query string using prefix, consecutive-match, word-boundary, and camelCase bonuses plus optional frecency decay.
- `highlight_match_html`: Safely escape a label and wrap matched character positions in `<mark>` tags.
- `group_command_results`: Rank matches and group them by category with per-group and global result caps.
- `audit_command_catalog`: Check a command palette catalog for duplicate IDs/titles, missing categories/keywords, and overly verbose labels.

### CLI Usage

```bash
python -m src.cmd_menu_fuzzy --list-tools
python -m src.cmd_menu_fuzzy --tool fuzzy_rank_commands --args '{"query":"gs","commands":[{"id":"git.status","title":"GitStatus","category":"Git"},{"id":"go.settings","title":"Go Settings","category":"App"}]}'
python -m src.cmd_menu_fuzzy --tool highlight_match_html --args '{"text":"Open Settings","indices":[0,5]}'
python -m src.cmd_menu_fuzzy --tool group_command_results --args '{"query":"s","commands":[{"id":"save","title":"Save File","category":"File"},{"id":"search","title":"Search","category":"Edit"}]}'
python -m src.cmd_menu_fuzzy --tool audit_command_catalog --args '{"commands":[{"id":"a","title":"Open"},{"id":"b","title":"Open"}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的加权模糊搜索与命令面板排序引擎，零外部依赖、零网络请求。

### 工具列表

- `fuzzy_rank_commands`：对命令列表执行子序列模糊匹配，融合前缀、连续字符、词边界、驼峰加分及频率时效衰减权重。
- `highlight_match_html`：对文本进行 HTML 转义并将命中字符索引包裹在 `<mark>` 高亮标签中。
- `group_command_results`：按分类对匹配结果分桶并返回限流后的分组列表。
- `audit_command_catalog`：审计命令目录中的重复 ID/标题、缺失分类或关键词以及过长标签。

### 命令行用法

```bash
python -m src.cmd_menu_fuzzy --list-tools
python -m src.cmd_menu_fuzzy --tool fuzzy_rank_commands --args '{"query":"op","commands":[{"id":"open","title":"Open Project"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
