# Site Navigation Tree & Breadcrumb Auditor (`superai-breadcrumb-nav-qa`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing hierarchical site navigation trees, resolving breadcrumb ancestor trails, computing information-architecture depth metrics, and rendering accessible zero-CDN ARIA breadcrumb HTML.

### Tools

- `audit_nav_tree`: Detect duplicate route IDs/paths, orphan parent references, circular parent chains, depth violations, and unnormalized route paths.
- `resolve_breadcrumb_trail`: Resolve the ordered root-to-page breadcrumb trail for a given `route_id` or `path` with cycle protection.
- `render_breadcrumb_html`: Render a semantic `<nav aria-label="Breadcrumb"><ol>...</ol></nav>` HTML snippet with `aria-current="page"` and zero external assets.
- `compute_nav_metrics`: Compute tree depth distribution, average click depth, max branching factor, and leaf-node ratios.

### CLI Usage

```bash
python -m src.breadcrumb_nav_qa --list-tools
python -m src.breadcrumb_nav_qa --tool audit_nav_tree --args '{"routes":[{"id":"home","label":"Home","path":"/"},{"id":"docs","label":"Docs","path":"/docs","parent_id":"home"}]}'
python -m src.breadcrumb_nav_qa --tool resolve_breadcrumb_trail --args '{"routes":[{"id":"home","label":"Home","path":"/"},{"id":"api","label":"API","path":"/docs/api","parent_id":"home"}],"target":"api"}'
python -m src.breadcrumb_nav_qa --tool render_breadcrumb_html --args '{"routes":[{"id":"home","label":"Home","path":"/"},{"id":"api","label":"API","path":"/api","parent_id":"home"}],"target":"api"}'
python -m src.breadcrumb_nav_qa --tool compute_nav_metrics --args '{"routes":[{"id":"home","label":"Home","path":"/"}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的站点导航树与面包屑层级审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_nav_tree`：检测重复路由 ID/路径、孤儿父节点引用、循环父子链、超深层级与路径格式不规范问题。
- `resolve_breadcrumb_trail`：按 `route_id` 或 `path` 安全解析从根节点到当前页面的有序面包屑轨迹。
- `render_breadcrumb_html`：生成零 CDN 的语义化 `<nav aria-label="Breadcrumb">` HTML 代码（含 `aria-current="page"`）。
- `compute_nav_metrics`：计算树深分布、平均点击深度、最大分支因子与叶子节点比例。

### 命令行用法

```bash
python -m src.breadcrumb_nav_qa --list-tools
python -m src.breadcrumb_nav_qa --tool audit_nav_tree --args '{"routes":[{"id":"home","label":"首页","path":"/"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
