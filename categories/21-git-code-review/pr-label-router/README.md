# Diff-Path to PR Auto-Label & Triage Router (`pr-label-router`)

变更路径自动打标与分流规则引擎 — Pure Python stdlib MCP plugin evaluating changed file paths and diff sizes against declarative auto-labeling rules to assign area/size/risk labels, route reviewers, and audit rule-overlap or dead-glob conflicts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_pr_labels` | Match changed file paths and diff line count against rules to emit labels and reviewers. | 按变更路径与差异行数匹配规则，输出命中标签与评审人。 |
| `assign_size_label` | Map total changed lines onto configurable `size/xs`..`size/xxl` labels. | 根据总变更行数映射到可配置的 `size/xs`..`size/xxl` 标签。 |
| `audit_label_rules` | Detect duplicate labels, shadowed globs, empty patterns, and invalid rule entries. | 审计规则集中的重复标签、被遮蔽 glob、空模式与无效配置。 |
| `build_triage_plan` | Produce a complete PR triage bundle combining area labels, size tag, risk, and reviewers. | 产出汇总领域标签、体量标签、风险等级与评审人的分流方案。 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_label_router --list-tools
python -m src.pr_label_router --tool evaluate_pr_labels --args '{"changed_files":["docs/guide.md","src/api/auth.py"],"rules":[{"label":"area/docs","globs":["docs/**"]},{"label":"area/security","globs":["**/auth*.py"],"reviewers":["@sec"]}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure rule matching over JSON inputs; zero network, filesystem, or subprocess access.
