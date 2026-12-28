# Contributors, Authors & Mailmap Hygiene QA (`git-mailmap-lint`)

仓库贡献者名录与 Mailmap 归一审计器 — Pure Python stdlib MCP plugin detecting duplicate contributor identities (case drift, multiple emails, bot accounts) across git log metadata, emitting canonical `.mailmap` rules, and generating `AUTHORS.md`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `detect_duplicate_identities` | Cluster contributor aliases sharing normalized names or email addresses. | 按归一化姓名或邮箱聚类仓库贡献者的重复身份别名。 |
| `generate_mailmap_rules` | Emit canonical Git `.mailmap` lines mapping alias entries to primary identities. | 生成将别名提交映射到主身份的标准 Git `.mailmap` 规则文本。 |
| `audit_existing_mailmap` | Validate `.mailmap` syntax for malformed lines, duplicate rules, and bot hygiene. | 审计现有 `.mailmap` 的格式合法性、重复规则与机器人账号处理。 |
| `render_authors_md` | Generate a deduplicated `AUTHORS.md` contributors roster ordered by commit count. | 按提交次数排序生成去重后的 `AUTHORS.md` 贡献者名录。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_mailmap_lint --list-tools
python -m src.git_mailmap_lint --tool generate_mailmap_rules --args '{"commits":[{"name":"Alice","email":"alice@example.test"},{"name":"alice","email":"a@example.test"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `json`, `re`, `typing`).
- Operates solely on caller-provided metadata using RFC 2606 example emails in tests.
