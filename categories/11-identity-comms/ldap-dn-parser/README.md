# LDAP DN & Filter Parser / LDAP DN 与过滤器解析器

Pure-Python 3.12 stdlib offline RFC 4514 Distinguished Name (DN) and RFC 4515 search filter parser, canonicalizer, entry matcher, and nested group-membership evaluator.
纯 Python 3.12 标准库离线 RFC 4514 LDAP DN 与 RFC 4515 过滤器解析、规范化、条目匹配与嵌套组成员判定工具。

- Homepage: <https://superai.fan/plugins/ldap-dn-parser>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 4514 DN Parsing & Escaping**: Handles escaped delimiters, hex escapes, quoted strings, multi-valued RDNs (`+`), canonical formatting, and parent DN extraction.
  **RFC 4514 DN 解析与转义**：支持转义分隔符、十六进制转义、引号值、多值 RDN（`+`）与规范化输出。
- **RFC 4515 Filter AST & Validation**: Recursive-descent parser for `&`, `|`, `!`, `=`, `>=`, `<=`, `~=`, presence (`=*`), and substring filters with balanced-parenthesis checks.
  **RFC 4515 过滤器语法树**：校验括号平衡、运算符与转义序列并输出结构化 AST。
- **Offline Entry Matching**: Evaluates LDAP search filters against directory entry dictionaries including multi-valued attributes.
  **离线条目匹配**：支持大小写不敏感与多值属性匹配。
- **Nested Group-Membership Evaluation**: Resolves transitive `memberOf` hierarchies with cycle detection and DN subtree checks.
  **嵌套组成员判定**：支持带环检测的间接组成员解析与 OU 子树归属判断。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_dn` | Parse and canonicalize an RFC 4514 LDAP Distinguished Name. |
| `escape_dn_value` | Escape an RDN attribute value safely per RFC 4514. |
| `parse_and_validate_filter` | Parse and validate an RFC 4515 LDAP search filter into an AST. |
| `match_entry_filter` | Match a directory entry object against an RFC 4515 search filter. |
| `evaluate_group_membership` | Evaluate direct and transitive nested LDAP group membership. |

## CLI Usage / 命令行用法

```bash
python -m src.ldap_dn_parser --list-tools
python -m src.ldap_dn_parser --tool parse_dn --args '{"dn": "CN=Alice\\, Demo,OU=Eng,DC=example,DC=com"}'
```

## Python API Example / Python 调用示例

```python
from src.ldap_dn_parser import handle_tool

out = handle_tool("parse_dn", {"dn": "CN=Alice,OU=Engineering,DC=example,DC=com"})
print(out["ok"], out["result"]["canonical"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
