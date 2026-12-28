# Three-Way Text & Patch Conflict Analyzer (`patch-conflict-sim`)

三路合并与补丁冲突预测分析器 — Pure Python stdlib MCP plugin performing clean-room three-way line merges (with diff3-style conflict markers), predicting hunk overlaps across concurrent feature branch patches, and recommending safe merge ordering.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `three_way_merge` | Perform a three-way line merge (`base`, `ours`, `theirs`) returning merged text and conflict regions. | 执行三路文本合并，返回合并结果、冲突区间与标准冲突标记。 |
| `predict_patch_overlaps` | Compare unified patches from two branches to detect overlapping files and hunk line ranges. | 对比两个分支的统一补丁，识别重叠文件与 hunk 行号冲突区间。 |
| `plan_branch_merge_order` | Analyze pairwise overlaps across multiple branches to suggest a low-conflict merge sequence. | 分析多分支两两补丁重叠度，推荐冲突风险最低的合并顺序。 |
| `preview_conflict_resolution` | Resolve conflict markers in merged text using `ours`, `theirs`, or `union` strategy. | 按 `ours`、`theirs` 或 `union` 策略预览冲突标记消解结果。 |

## CLI Usage / 命令行用法

```bash
python -m src.patch_conflict_sim --list-tools
python -m src.patch_conflict_sim --tool three_way_merge --args '{"base":"a\nb\nc\n","ours":"a\nB1\nc\n","theirs":"a\nb\nC1\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `difflib`, `json`, `re`, `typing`).
- Zero git subprocess execution, zero filesystem or network access.
