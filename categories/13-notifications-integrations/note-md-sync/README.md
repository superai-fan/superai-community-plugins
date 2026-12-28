# Note Markdown Sync / Markdown 笔记双向同步规划器

`superai-note-md-sync` is a pure-Python 3.12 standard-library plugin for planning two-way Markdown knowledge-base synchronization across Obsidian/Notion-style vaults using SHA-256 hashes, wiki-link normalization, and deterministic 3-way conflict resolution.

本插件基于纯 Python 3.12 标准库，面向 Obsidian/Notion 风格 Markdown 知识库提供双向同步规划、SHA-256 内容哈希校验、Wiki 双链规范化与三方冲突合并能力。

## Features / 核心特性

- **Two-Way Sync Planner (`plan_sync`)**: Diffs local and remote note snapshots (or directories) against an optional base hash map to emit `push`, `pull`, `delete_local`, `delete_remote`, `skip`, and `conflict` actions.
- **Markdown Normalizer (`normalize_markdown`)**: Parses YAML-like frontmatter, normalizes `[[Target|Alias]]` wiki links, extracts tags/links, and computes canonical SHA-256 hashes.
- **3-Way Conflict Resolver (`resolve_conflict`)**: Resolves conflicts across `base`, `local`, and `remote` using `ours`, `theirs`, `union_frontmatter`, or `markers` strategies.

## CLI Usage / 命令行用法

```text
python -m src.note_md_sync --list-tools
python -m src.note_md_sync --tool normalize_markdown --args '{"content":"---\ntitle: Demo\n---\nSee [[My Note | alias]]"}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
