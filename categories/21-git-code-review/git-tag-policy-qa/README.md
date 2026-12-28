# Release Tag, Signing & SemVer Hygiene QA (`git-tag-policy-qa`)

发版标签命名与 SemVer 规范审计器 — Pure Python stdlib MCP plugin auditing release tag histories for SemVer naming conventions, monotonic ordering, signed/annotated policy compliance, missing release notes, and branch/prerelease hygiene.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_tag_history` | Validate tags against prefix, SemVer, annotated/signed, and monotonic ordering rules. | 按前缀、SemVer、附注/签名与单调递增规则审计标签历史。 |
| `detect_version_gaps` | Identify skipped major/minor jumps and stale prerelease tags never graduated to stable. | 检测跨级版本号跳变以及长期未转正的预发布残留标签。 |
| `check_release_branch_parity` | Verify release tags belong to allowed release branches rather than stray feature branches. | 校验发版标签是否打在允许的发版分支而非临时特性分支上。 |
| `render_tag_qa_report` | Render a Markdown tag-policy QA report with pass/fail gate verdict. | 生成带通过/阻断结论的 Markdown 标签规范审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_tag_policy_qa --list-tools
python -m src.git_tag_policy_qa --tool audit_tag_history --args '{"tags":[{"name":"v1.0.0","annotated":true,"signed":true,"branch":"main"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Operates on caller-provided tag metadata; zero git subprocess or network access.
