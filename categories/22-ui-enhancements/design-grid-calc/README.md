# Responsive Grid & Spacing Rhythm Calculator (`superai-design-grid-calc`)

## English

Pure Python 3.12 standard-library MCP plugin for calculating responsive layout grids, exact fluid CSS `clamp()` tokens, 4px/8px spacing rhythm scales, and CSS Grid / Tailwind utility mappings.

### Tools

- `compute_grid_matrix`: Calculate exact column width, total gutter width, margin offsets, content width, and multi-span widths across responsive breakpoints (`4`/`8`/`12`/`16` columns or custom specs).
- `generate_fluid_clamp`: Compute linear-interpolated `clamp(min, intercept + slope*vw, max)` CSS tokens between min and max viewports, plus sampled pixel values at intermediate widths.
- `build_spacing_scale`: Build a 4px or 8px base spacing rhythm scale, emit CSS custom properties, and audit arbitrary pixel values for off-grid drift with snap suggestions.
- `emit_grid_css`: Generate ready-to-paste CSS Grid stylesheet rules and matching Tailwind utility class mappings for responsive breakpoints.

### CLI Usage

```bash
python -m src.design_grid_calc --list-tools
python -m src.design_grid_calc --tool compute_grid_matrix --args '{"columns":12,"gutter":24,"margin":32}'
python -m src.design_grid_calc --tool generate_fluid_clamp --args '{"tokens":{"h1":[28,56],"space-lg":[24,48]},"min_vw":360,"max_vw":1440}'
python -m src.design_grid_calc --tool build_spacing_scale --args '{"base_px":8,"audit_values":[8,14,24,30]}'
python -m src.design_grid_calc --tool emit_grid_css --args '{"prefix":"app","columns":12}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的响应式栅格与间距节奏计算器，零外部依赖、零网络请求。

### 工具列表

- `compute_grid_matrix`：按响应式断点计算 4/8/12/16 列（或自定义）栅格的精确列宽、槽宽总和、边距与跨列宽度。
- `generate_fluid_clamp`：基于线性插值计算精确的 CSS `clamp()` 流体令牌，并在多个视口宽度下采样验证实际像素值。
- `build_spacing_scale`：生成 4px/8px 基准间距节奏阶梯与 CSS 变量，并对任意像素值进行对齐检查与吸附建议。
- `emit_grid_css`：导出包含断点媒体查询的 CSS Grid 样式代码与对应的 Tailwind 工具类映射。

### 命令行用法

```bash
python -m src.design_grid_calc --list-tools
python -m src.design_grid_calc --tool compute_grid_matrix --args '{"columns":12,"gutter":24,"margin":32}'
python -m src.design_grid_calc --tool generate_fluid_clamp --args '{"tokens":{"body":[15,18]},"min_vw":360,"max_vw":1280}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
