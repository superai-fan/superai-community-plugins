# Context Pin Vault (`superai-context-pin-vault`)

Pure-Python 3.12 stdlib scoped **global / project** pinned facts vault with deterministic **priority ordering** and a **token-budget context packer**.

纯 Python 3.12 标准库实现的置顶事实保险库，支持**全局/项目作用域**、**优先级排序**、项目覆盖全局规则以及**严格 Token 预算上下文打包**。

## Features / 核心特性

- **Scoped Vault / 全局与项目作用域**: Store universal rules in `global` scope and repository/workspace facts in `project` scope.
- **Deterministic Overrides / 确定性覆盖**: Project pins with the same `key` automatically override global pins when packing context.
- **Priority & Required Ordering / 优先级与必选排序**: Packs `required=true` pins first, followed by descending `priority` and recency.
- **Token-Budget Accounting / Token 预算核算**: Estimates mixed English/CJK token usage and reports `included`, `excluded` (with reasons), `used_tokens`, and `remaining_tokens`.

## Tool Specs (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `pin_upsert` | Create or update a pinned fact in `global` or `project` scope. |
| `pin_list` | List pins filtered by `scope`, `project_id`, or `include_disabled`. |
| `pin_delete` | Delete a pinned fact by `id` or by `(scope, project_id, key)`. |
| `pin_pack_context` | Pack active global + project pins into a rendered prompt block within `token_budget`. |

## CLI Usage / 命令行用法

```bash
python src/context_pin_vault.py --list-tools
python src/context_pin_vault.py --tool pin_upsert --args '{"scope": "global", "key": "lang", "content": "Respond in concise Chinese", "priority": 900, "required": true}'
python src/context_pin_vault.py --tool pin_pack_context --args '{"project_id": "demo", "token_budget": 120}'
```

## Python API Example

```python
from context_pin_vault import handle_tool

handle_tool("pin_upsert", {"scope": "global", "key": "style", "content": "Always use typed Python", "priority": 800, "db_path": "pins.sqlite3"})
packed = handle_tool("pin_pack_context", {"project_id": "app", "token_budget": 200, "db_path": "pins.sqlite3"})
print(packed["result"]["context_text"])
```

## Links & License

- Homepage: https://superai.fan/plugins/context-pin-vault
- Repository: https://github.com/superai-fan
- License: MIT
