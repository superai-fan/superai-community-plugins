# mobile-font-scale

**iOS Dynamic Type & Android Font-Scale QA** / **移动端大字号缩放与防截断无障碍审计器**

Pure Python 3.12 stdlib plugin (`superai-mobile-font-scale`, category `远程与移动端`, mode `cloud_mcp`) for auditing UI text containers across 1.0x–2.0x Dynamic Type / Android font-scale steps with CJK-aware wrapping estimates.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_font_scale_matrix` | Evaluate text containers across 1.0x–2.0x font scales for clipping, overflow, and non-scaling traps. | 在 1.0x–2.0x 字体缩放档位下检测截断、溢出与禁用缩放问题。 |
| `compute_text_wrap_metrics` | Estimate wrapped line count and required height at a specific scale factor. | 计算指定缩放倍率下的换行行数与所需高度。 |
| `suggest_container_bounds` | Recommend safe flexible heights and max-lines so text survives target scale. | 推荐适配目标大字号的安全弹性高度与最大行数。 |
| `render_font_scale_report_md` | Render a Markdown Dynamic Type compliance matrix. | 生成 Markdown 动态字号兼容性矩阵报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_font_scale --list-tools
python -m src.mobile_font_scale --tool compute_text_wrap_metrics --args '{"text": "Continue to checkout", "base_font_pt": 16, "container_width_pt": 140, "scale_factor": 1.5}'
```

## Testing / 测试

```bash
python -m pytest -q
```
