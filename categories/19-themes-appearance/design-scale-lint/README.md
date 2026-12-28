# Typography, Radius & Elevation Scale QA (`design-scale-lint`)

字阶圆角与层级体系一致性审计器 — Pure Python 3.12 stdlib MCP plugin checking design-system token JSON for monotonic scales, redundant near-duplicate values, unit mixing, naming-convention drift, and missing semantic aliases.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `lint_design_scales` | Run full consistency lint across token groups / 全面审计设计系统令牌的字阶、圆角、间距与层级体系 |
| `check_monotonic_scale` | Verify monotonicity, step ratios, and duplicates in one scale / 校验单个阶梯的单调性、步进比与近重复值 |
| `audit_naming_conventions` | Detect mixed kebab/camel/snake key styles / 检测令牌命名风格漂移并列出偏离项 |
| `suggest_canonical_scale` | Snap noisy values to a clean monotonic scale + semantic aliases / 将杂乱数值整理为规范阶梯与语义别名映射 |

## CLI Usage / 命令行用法

```bash
python -m src.design_scale_lint --list-tools
python -m src.design_scale_lint --tool check_monotonic_scale --args '{"scale": {"sm": "12px", "md": "16px", "lg": "20px"}}'
python -m src.design_scale_lint --tool suggest_canonical_scale --args '{"values": [4, 7, 8, 15, 16, 24], "kind": "spacing"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
