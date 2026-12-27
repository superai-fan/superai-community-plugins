# Generated-File & Lockfile Diff Noise Filter (`diff-noise-filter`)

生成文件与锁文件 Diff 噪音过滤器 — Pure Python stdlib MCP plugin separating human-authored logic changes from lockfiles, generated artifacts, snapshots, vendored code, and whitespace-only churn in unified diffs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `filter_diff_noise` | Partition unified diff files into signal (human code) vs noise categories (lockfile/generated/snapshot/vendor). | 将统一 diff 文件划分为人工逻辑信号与噪音类别（锁文件/生成产物/快照/第三方）。 |
| `detect_whitespace_only_files` | Identify files whose diff hunks alter only whitespace or blank lines. | 识别补丁中仅包含空白字符或空行变化的纯格式文件。 |
| `estimate_review_effort` | Calculate true review effort minutes and signal-to-noise ratio after stripping noise. | 剔除噪音后估算真实代码评审耗时（分钟）与信噪比。 |
| `extract_signal_diff` | Return the stripped unified diff containing only human-authored logic files. | 提取仅保留人工逻辑文件的精简版统一 diff 文本。 |

## CLI Usage / 命令行用法

```bash
python -m src.diff_noise_filter --list-tools
python -m src.diff_noise_filter --tool estimate_review_effort --args '{"diff_text":"diff --git a/app.py b/app.py\n@@ -1 +1 @@\n-x=1\n+x=2\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure text filtering; zero git subprocess, filesystem, or network access.
