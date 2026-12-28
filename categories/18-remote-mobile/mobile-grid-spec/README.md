# mobile-grid-spec

**iOS/Android Adaptive Layout & Safe-Inset** / **移动端自适应栅格与刘海安全区规格器**

Pure Python 3.12 stdlib plugin (`superai-mobile-grid-spec`, category `远程与移动端`, mode `cloud_mcp`) for computing responsive phone, tablet, and foldable layout columns, safe-area inset budgets, CSS `env(safe-area-inset-*)` tokens, and cross-device breakpoint matrices.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_adaptive_grid` | Compute columns, gutters, margins, and foldable hinge split panes for a viewport. | 计算视口列数、槽宽、边距及折叠屏折痕分栏参数。 |
| `audit_safe_area_budget` | Audit safe-area insets and system/app chrome height budget against minimum content area. | 审计安全区与状态栏/导航栏/键盘对可用内容区的占用比例。 |
| `export_layout_tokens` | Export CSS custom properties using `env()` fallbacks and iOS/Android constraint JSON tokens. | 导出带回退值的 CSS `env()` 变量及 iOS/Android 约束令牌。 |
| `build_breakpoint_matrix` | Generate a multi-device breakpoint comparison matrix and Markdown table. | 生成多设备断点对比矩阵与 Markdown 规格表。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_grid_spec --list-tools
python -m src.mobile_grid_spec --tool compute_adaptive_grid --args '{"width_pt": 390, "height_pt": 844}'
python -m src.mobile_grid_spec --tool audit_safe_area_budget --args '{"viewport_width_pt": 390, "viewport_height_pt": 844, "safe_insets": {"top": 59, "bottom": 34}}'
python -m src.mobile_grid_spec --tool export_layout_tokens --args '{"width_pt": 390, "height_pt": 844, "safe_insets": {"top": 59, "bottom": 34}}'
python -m src.mobile_grid_spec --tool build_breakpoint_matrix --args '{}'
```

## Testing / 测试

```bash
python -m pytest -q
```
