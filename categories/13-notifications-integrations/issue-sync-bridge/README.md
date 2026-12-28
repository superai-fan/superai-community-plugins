# Issue Sync Bridge / 跨平台议题同步桥接器

`superai-issue-sync-bridge` is an offline, pure-Python 3.12 standard-library plugin for normalizing GitHub, Linear, and Jira-style issue JSON payloads, translating labels/priorities/statuses across trackers, and generating deterministic, idempotent sync action plans without making any network calls.

本插件为纯 Python 3.12 标准库实现的离线跨平台议题映射与同步规划工具，支持 GitHub、Linear 与 Jira 风格 JSON 的字段标准化、标签/优先级/状态转换以及幂等同步动作生成，不发起任何网络请求。

## Features / 核心特性

- **Normalize Issue (`normalize_issue`)**: Converts `github`, `linear`, or `jira` JSON payloads into a unified canonical schema with SHA-256 sync fingerprint.
- **Translate Fields (`translate_fields`)**: Maps priority, status, and labels between any pair of supported trackers using default and custom mapping tables.
- **Plan Issue Sync (`plan_issue_sync`)**: Computes deterministic `create`, `update`, `skip`, or `conflict` sync actions with idempotency keys.

## CLI Usage / 命令行用法

```text
python -m src.issue_sync_bridge --list-tools
python -m src.issue_sync_bridge --tool translate_fields --args '{"source_tracker":"github","target_tracker":"jira","status":"open","priority":"urgent","labels":["bug"]}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
