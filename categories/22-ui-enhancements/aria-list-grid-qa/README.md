# List, Tree, Feed & Grid ARIA Auditor (`aria-list-grid-qa`)

列表树形流与网格角色无障碍审计器。

Pure Python 3.12 stdlib `html.parser` auditor checking WAI-ARIA structural containment rules for `list`/`listitem` (and native `<ul>`/`<ol>`/`<li>`), `tree`/`treeitem`/`group`, `feed`/`article`, and `grid`/`row`/`gridcell`/`columnheader` widgets, plus `aria-level`, `aria-posinset`/`aria-setsize`, and branch `aria-expanded` parity.

纯 Python 3.12 标准库 `html.parser` 审计工具，全面检查列表、树形、信息流与网格组件的父子角色归属、索引位置属性与展开状态一致性。

## MCP Tools / 工具列表

1. **`audit_list_and_feed_aria`**: Validates `<ul>`/`<ol>` direct child rules, `role="list"`/`"listitem"` containment, and `role="feed"` child `role="article"` plus `aria-posinset`/`aria-setsize` indexing.
   校验列表与动态流组件的直接子项合法性及位置索引属性。
2. **`audit_tree_aria`**: Validates `role="tree"` labeling, `treeitem` parent ownership (`tree`/`group`), branch `aria-expanded` booleans, and `aria-level` nesting continuity.
   校验树形控件标签、层级归属、分支 `aria-expanded` 与 `aria-level` 连续性。
3. **`audit_grid_aria`**: Checks `role="grid"`/`row`/`gridcell` hierarchy, accessible naming, and `aria-rowcount`/`aria-colcount` bounds.
   检查数据网格角色层级、无障碍名称与行列计数一致性。
4. **`audit_collection_widgets`**: Combined audit over list, tree, feed, and grid widgets returning compliance score and remediation list.
   联合运行列表、树形、信息流与网格审计并计算合规评分。

## CLI Usage / 命令行用法

```bash
python -m src.aria_list_grid_qa --list-tools
python -m src.aria_list_grid_qa --tool audit_tree_aria --args '{"html":"<ul role=\"tree\" aria-label=\"Files\"><li role=\"treeitem\" aria-expanded=\"false\">Docs</li></ul>"}'
python -m src.aria_list_grid_qa --tool audit_collection_widgets --args '{"html":"<div role=\"grid\" aria-label=\"Scores\"><div role=\"row\"><div role=\"gridcell\">99</div></div></div>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
