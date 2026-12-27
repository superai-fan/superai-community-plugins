# CSS Specificity, Z-Index & Overflow Linter (`superai-css-layout-lint`)

## English

Pure Python 3.12 standard-library MCP plugin for inspecting CSS stylesheets for selector specificity spikes, `z-index` outliers, `!important` overuse, duplicate rules, and viewport overflow traps.

### Tools

- `compute_selector_specificity`: Calculate exact `(ID, Class/Attr/Pseudo-class, Element/Pseudo-element)` specificity tuples and flag overly deep selector chains.
- `audit_z_index_layers`: Extract all `z-index` declarations, catch magic-number outliers and duplicate tiers, and propose a normalized semantic layer scale (`:root { --z-... }`).
- `audit_css_layout`: Run a comprehensive layout lint covering `!important` abuse, `100vw` scrollbar overflow risks, oversized fixed widths, duplicate selectors, deep nesting, and high specificity.
- `extract_css_rules_summary`: Summarize rule counts, selector stats, `@media` blocks, and CSS custom property counts.

### CLI Usage

```bash
python -m src.css_layout_lint --list-tools
python -m src.css_layout_lint --tool compute_selector_specificity --args '{"selectors":["#app .nav > ul li.active::after","a:hover"]}'
python -m src.css_layout_lint --tool audit_z_index_layers --args '{"css":".modal{z-index:99999}.toast{z-index:10000}.nav{z-index:10}"}'
python -m src.css_layout_lint --tool audit_css_layout --args '{"css":".hero{width:100vw;padding:16px !important}"}'
python -m src.css_layout_lint --tool extract_css_rules_summary --args '{"css":":root{--c:#000}.box{color:var(--c)}"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的 CSS 权重层级、Z-Index 与溢出审计器，零外部依赖、零网络请求。

### 工具列表

- `compute_selector_specificity`：精确计算 CSS 选择器权重三元组 `(ID, Class/Attr/伪类, 元素/伪元素)` 并检测过深选择器链。
- `audit_z_index_layers`：提取所有 `z-index` 声明，识别魔数异常值与冲突层级，并输出标准化语义层级变量建议。
- `audit_css_layout`：全面检查 `!important` 滥用、`100vw` 横向溢出风险、超大固定宽度、重复选择器与权重失衡。
- `extract_css_rules_summary`：统计规则数量、选择器数量、`@media` 区块与自定义变量数。

### 命令行用法

```bash
python -m src.css_layout_lint --list-tools
python -m src.css_layout_lint --tool audit_css_layout --args '{"css":".btn{color:red !important;z-index:9999}"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
