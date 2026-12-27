# Pre-Push Diff Hygiene & Credential Pattern Gate (`diff-secret-audit`)

推送前 Diff 卫生与敏感模式门禁 — Pure Python stdlib MCP plugin scanning unified diffs for accidental credential-like patterns, high-entropy tokens, oversized additions, leftover debug statements, and unresolved merge conflict markers.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `scan_diff_credentials` | Scan added diff lines for token prefixes, assignment patterns, and high-entropy strings. | 扫描 diff 新增行中的疑似密钥前缀、赋值模式与高熵字符串。 |
| `check_diff_hygiene` | Detect merge conflict markers, leftover debug prints, breakpoint calls, and large line blobs. | 检测冲突标记、遗留调试打印、断点调用与超大单文件/单行变更。 |
| `measure_entropy_strings` | Calculate Shannon entropy of candidate literals and rank potential secret-like strings. | 计算候选字面量的香农熵并排序疑似敏感字符串。 |
| `evaluate_prepush_gate` | Run all credential and hygiene checks to emit a pass/warn/block pre-push gate report. | 汇总全部敏感与卫生检查，输出推送前放行/警告/阻塞门禁报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.diff_secret_audit --list-tools
python -m src.diff_secret_audit --tool evaluate_prepush_gate --args '{"diff_text":"diff --git a/app.py b/app.py\n+++ b/app.py\n@@ -1 +1 @@\n+x = 1\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `json`, `math`, `re`, `typing`).
- Findings redact matched values automatically; zero filesystem, network, or subprocess access.
