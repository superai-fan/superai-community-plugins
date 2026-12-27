# Multi-File Cross-Ref & Asset Orphan QA (`doc-broken-ref`)

**多文档图片附件孤儿与断链巡检器** — Pure Python 3.12 stdlib cross-document link checker auditing in-memory doc trees (`{path: markdown}`) plus declared asset lists for broken relative links, Linux case-sensitivity mismatches, missing anchors, and unused orphan asset files.

## MCP Tools

- `audit_doc_tree_refs`: verifies every relative Markdown link and image across all docs against known docs/assets, catching broken paths, case drift, and orphan assets.
- `find_orphan_assets`: lists asset files never referenced by any document in the tree.
- `build_ref_graph`: returns directed doc-to-doc and doc-to-asset reference edges plus incoming/outgoing counts.
- `render_broken_ref_report`: outputs a clean Markdown audit table of broken links, case mismatches, and orphan assets.

## CLI Usage

```bash
python -m src.doc_broken_ref --list-tools
python -m src.doc_broken_ref --tool audit_doc_tree_refs --args '{"docs": {"index.md": "See [Guide](guide.md)"}, "assets": ["assets/old.png"]}'
```

## 中文说明

纯 Python 标准库多文档断链与孤儿资源巡检器，在内存中校验所有相对链接与图片路径，识别断链、大小写失配与未被引用的冗余附件。
