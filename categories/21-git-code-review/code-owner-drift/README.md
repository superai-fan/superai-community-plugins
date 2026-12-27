# code-owner-drift — CODEOWNERS Stale Team & Deleted-Path QA / CODEOWNERS 过期团队与失效路径审计器

Pure Python 3.12 stdlib MCP plugin that validates `CODEOWNERS` files against current repository file trees and active team rosters, catching deleted paths, unknown/stale owners, shadowed rules, and unowned orphan files.

纯 Python 3.12 标准库实现的 MCP 插件，校验 `CODEOWNERS` 与当前文件树及活跃团队名单的一致性，检测失效路径、过期或不存在的归属团队、被遮蔽规则与无主文件。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `parse_codeowners` | Parse CODEOWNERS text into ordered rule entries with line numbers, patterns, and owners | 解析 CODEOWNERS 文本为带行号、匹配模式与归属者的有序规则列表 |
| `audit_codeowners_drift` | Detect deleted/dead paths, unknown/inactive owners, shadowed rules, and unowned files | 交叉审计失效路径、未知/过期团队、规则遮蔽与无主文件 |
| `resolve_file_owners` | Resolve effective last-match-wins owners for a list of repository paths | 按 Git 最后匹配生效原则解析指定文件路径的实际归属者 |
| `render_drift_report` | Generate a Markdown CODEOWNERS drift audit report with cleanup hints | 生成包含问题明细与覆盖率指标的 Markdown 审计报告 |

## CLI Usage / 命令行用法

```bash
python -m src.code_owner_drift --list-tools
python -m src.code_owner_drift --tool audit_codeowners_drift --args '{"codeowners_text":"/src/ @core\n/old/ @legacy","repo_files":["src/app.py"],"active_owners":["@core"]}'
```
