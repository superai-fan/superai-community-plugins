# remote-log-redact

**Log & Support-Bundle PII Redaction Engine** / **远程日志与工单诊断包脱敏清洗引擎**

Pure Python 3.12 stdlib plugin (`superai-remote-log-redact`, category `远程与移动端`, mode `local_bridge`) for deterministic sanitization of logs and in-memory support-bundle entries. Masks emails, phone numbers, IPv4/IPv6 addresses, bearer/JWT tokens, prefixed API tokens, query/key-value secrets, and PEM key blocks with auditable per-category counts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `redact_log_text` | Sanitize raw log text with configurable masking mode, doc-IP allowlist, and extra keywords. | 按指定脱敏模式、文档 IP 保留策略与额外敏感词清洗日志文本。 |
| `audit_bundle_entries` | Redact multiple `{path, content}` support-bundle entries and flag risky filenames. | 批量脱敏诊断包条目并标记高风险配置文件名。 |
| `verify_redaction_clean` | Verify sanitized text has zero residual PII/secret matches without echoing raw values. | 复核已脱敏文本是否仍有残留敏感模式（不回显原始值）。 |
| `build_redaction_policy` | Validate and export a reusable JSON redaction policy and Markdown checklist. | 校验并生成可复用的脱敏策略 JSON 与 Markdown 合规清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_log_redact --list-tools
python -m src.remote_log_redact --tool redact_log_text --args '{"text": "user alice@example.test ip 198.51.100.10"}'
python -m src.remote_log_redact --tool verify_redaction_clean --args '{"text": "user [REDACTED:EMAIL] ip 198.51.100.10", "keep_doc_ips": true}'
python -m src.remote_log_redact --tool build_redaction_policy --args '{"mask_mode": "hash_tag", "keep_doc_ips": true}'
```

## Testing / 测试

```bash
python -m pytest -q
```
