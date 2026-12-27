# SEO BreadcrumbList JSON-LD & HTML Builder (`superai-breadcrumb-jsonld`)

## English

Pure Python 3.12 standard-library MCP plugin for compiling route hierarchies into synchronized WCAG-accessible `<nav aria-label="Breadcrumb">` HTML and valid `BreadcrumbList` JSON-LD structured data (using RFC 2606 example domains by default).

### Tools

- `derive_items_from_path`: Convert a URL path (such as `/docs/guides/setup`) into labeled breadcrumb items with optional title overrides.
- `build_breadcrumb_jsonld`: Emit a valid `BreadcrumbList` JSON-LD object with 1-based sequential positions and canonical absolute URLs.
- `build_breadcrumb_bundle`: Produce synchronized accessible HTML `<nav><ol>...</ol></nav>` markup and an XSS-safe `<script type="application/ld+json">` snippet.
- `validate_breadcrumb_jsonld`: Audit a `BreadcrumbList` JSON-LD payload for `@context`, `@type`, sequential positions, non-empty names, and URL validity.

### CLI Usage

```bash
python -m src.breadcrumb_jsonld --list-tools
python -m src.breadcrumb_jsonld --tool derive_items_from_path --args '{"path":"/docs/guides/quick-start","home_label":"Home"}'
python -m src.breadcrumb_jsonld --tool build_breadcrumb_jsonld --args '{"items":[{"name":"Home","path":"/"},{"name":"Docs","path":"/docs"}],"base_url":"https://example.com"}'
python -m src.breadcrumb_jsonld --tool build_breadcrumb_bundle --args '{"items":[{"name":"Home","path":"/"},{"name":"Guides","path":"/docs/guides"}],"base_url":"https://example.com"}'
python -m src.breadcrumb_jsonld --tool validate_breadcrumb_jsonld --args '{"jsonld":{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":"https://example.com/"}]}}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的面包屑导航 JSON-LD 与无障碍 HTML 构建器，零外部依赖、零 CDN 资源。

### 工具列表

- `derive_items_from_path`：从 URL 路径自动推导人类可读的面包屑条目列表并支持自定义标题映射。
- `build_breadcrumb_jsonld`：生成符合规范的 `BreadcrumbList` JSON-LD 数据（含 1 起始连续 `position` 与规范绝对链接）。
- `build_breadcrumb_bundle`：同步输出无障碍 HTML `<nav aria-label="Breadcrumb">` 与经过转义的 JSON-LD 脚本块。
- `validate_breadcrumb_jsonld`：校验 `BreadcrumbList` JSON-LD 对象的结构完整性、序号连续性与 URL 合法性。

### 命令行用法

```bash
python -m src.breadcrumb_jsonld --list-tools
python -m src.breadcrumb_jsonld --tool derive_items_from_path --args '{"path":"/docs/api/overview"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
