# Tailnet ACL Lint / 零信任覆盖网 ACL 策略审计器

- **Plugin ID**: `superai-tailnet-acl-lint`
- **Category**: `远程与移动端`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/tailnet-acl-lint](https://superai.fan/plugins/tailnet-acl-lint)

## Overview / 概述

**Tailnet ACL Lint** validates zero-trust overlay-network ACL JSON policies offline. It detects overly broad wildcards (`*`, `*:*`), undefined groups/tags, unreachable `tagOwners` entries, shadowed rules, risky SSH `root` accept policies, and missing `tests` assertions. It also synthesizes least-privilege rule suggestions and simulates `(src, dst, port, proto)` access checks.

**零信任覆盖网 ACL 策略审计器**纯离线校验覆盖网络 ACL JSON 策略：识别过度宽泛的通配符（`*`、`*:*`）、未定义组/标签、不可达 `tagOwners` 标签、规则遮蔽、高危 SSH 规则与缺失 `tests` 覆盖，并生成最小权限改写建议与访问决策模拟。

## Tools / 工具列表

| Tool Name | Purpose |
|---|---|
| `lint_tailnet_acl` | Audit an overlay-network ACL JSON policy and return score, findings, and tag coverage. |
| `suggest_least_privilege` | Synthesize scoped least-privilege ACL replacements and starter `tests` assertions. |
| `simulate_acl_access` | Simulate whether `(src, dst, port, proto)` is allowed or denied by the policy. |

## CLI Usage / 命令行用法

```bash
python src/tailnet_acl_lint.py --list-tools
python src/tailnet_acl_lint.py --tool lint_tailnet_acl --args '{"policy":{"acls":[{"action":"accept","src":["*"],"dst":["*:*"]}]}}'
```

## License / 许可证

MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
