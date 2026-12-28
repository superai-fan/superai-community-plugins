# Interactive JSON/YAML Schema Tree Inspector (`superai-json-tree-inspector`)

## English

Pure Python 3.12 standard-library MCP plugin for inspecting structured JSON and simple YAML payloads with zero external dependencies and zero external network calls.

### Tools

- `infer_json_schema`: Parse JSON or indentation-based YAML, infer a JSON Schema with required/nullable flags, semantic format detection (`email`, `uuid`, `iso-date`, `iso-datetime`), and tree cardinality statistics.
- `query_jsonpath`: Evaluate JSONPath expressions supporting dot/bracket keys, array indexes, slices, unions, wildcards (`*`), recursive descent (`..`), and safe comparison filters (`==`, `!=`, `<`, `<=`, `>`, `>=`, `contains`).
- `diff_json_trees`: Compute structured diffs (`added`, `removed`, `modified`, `type_changed`) between two JSON/YAML payloads with optional `ignore_list_order` and `ignore_paths`.
- `render_tree_html`: Render a self-contained, zero-CDN, accessible HTML5 + inline SVG tree explorer with type distribution chart, collapsible `<details>` nodes, and live client-side path/value search.

### CLI Usage

```bash
python -m src.json_tree_inspector --list-tools
python -m src.json_tree_inspector --tool infer_json_schema --args '{"data":{"user":{"name":"Ada","age":36},"tags":["ai","ui"]}}'
python -m src.json_tree_inspector --tool query_jsonpath --args '{"data":{"items":[{"name":"a","price":5},{"name":"b","price":20}]},"expression":"$.items[?(@.price < 10)].name"}'
python -m src.json_tree_inspector --tool diff_json_trees --args '{"left":{"a":1,"b":2},"right":{"a":1,"b":3,"c":4}}'
python -m src.json_tree_inspector --tool render_tree_html --args '{"data":{"ok":true,"count":3},"title":"Payload"}'
```

---

## 中文说明

基于纯 Python 3.12 标准库实现的结构化数据树与路径检视器插件，零外部依赖、零外网请求、零 CDN 依赖。

### 工具列表

- `infer_json_schema`：解析 JSON 或基础缩进式 YAML，推断字段类型、必填/可空属性、常见语义格式（`email`、`uuid`、`iso-date`、`iso-datetime`）以及树深度、节点数和基数统计。
- `query_jsonpath`：支持点号/方括号键名、数组下标、切片、联合选择、通配符 `*`、递归下降 `..` 与安全条件过滤（`==`、`!=`、`<`、`<=`、`>`、`>=`、`contains`）。
- `diff_json_trees`：对比两份 JSON/YAML 数据，输出 `added`、`removed`、`modified`、`type_changed` 四类变更，支持忽略数组顺序与指定路径。
- `render_tree_html`：生成零 CDN、自包含、支持键盘与读屏的 HTML5 + 内联 SVG 数据树检视页面，内置类型分布柱状图、可折叠节点与实时过滤。

### 命令行用法

```bash
python -m src.json_tree_inspector --list-tools
python -m src.json_tree_inspector --tool infer_json_schema --args '{"data":{"user":{"name":"Ada","age":36},"tags":["ai","ui"]}}'
python -m src.json_tree_inspector --tool query_jsonpath --args '{"data":{"items":[{"name":"a","price":5},{"name":"b","price":20}]},"expression":"$.items[?(@.price < 10)].name"}'
python -m src.json_tree_inspector --tool diff_json_trees --args '{"left":{"a":1,"b":2},"right":{"a":1,"b":3,"c":4}}'
python -m src.json_tree_inspector --tool render_tree_html --args '{"data":{"ok":true,"count":3},"title":"示例数据"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
