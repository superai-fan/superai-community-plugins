# Email Digest Subject-Line & Preview QA / 简报邮件主题行长度与预览文本体检器

`superai-digest-ab-subject` is a pure Python 3.12 stdlib MCP plugin that audits email digest subject lines and preheader previews for mobile/desktop display truncation (including CJK double-width accounting), spammy punctuation, urgency balance, and A/B variant comparison.

`superai-digest-ab-subject` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于体检简报邮件主题行与预览文本的截断宽度、垃圾词风险及 A/B 候选评分。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_subject_line` | Audits a subject and optional preheader across mobile/desktop visual-width limits and spam cues. |
| `preview_client_truncations` | Renders approximate truncated inbox rows for iOS, Android, and desktop clients. |
| `compare_ab_subjects` | Scores and ranks multiple A/B candidate subject + preheader variants with rationale. |
| `lint_digest_batch` | Audits a batch of scheduled digest subjects for duplicate headlines and policy compliance. |

## CLI Usage / 命令行用法

```bash
python -m src.digest_ab_subject --list-tools
python -m src.digest_ab_subject --tool audit_subject_line --args '{"subject":"Weekly SRE Digest: 2 incidents resolved","preheader":"Error budget at 92% remaining"}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `unicodedata`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
