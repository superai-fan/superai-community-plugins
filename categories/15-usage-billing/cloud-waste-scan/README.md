# Orphan Volume, Snapshot & Idle-IP Auditor (`cloud-waste-scan`)

Bilingual FinOps waste scanner for auditing declarative cloud inventory JSON across unattached block volumes, aged snapshots, idle static IPs, zero-traffic load balancers, and stopped instances.

闲置磁盘快照与孤儿资源浪费审计器：扫描声明式云资源清册，识别未挂载云盘、超期快照、闲置弹性 IP、零流量负载均衡器与长期停机实例，并生成带风险等级与保护标签检查的清理计划。

## Tools / 工具列表

1. **`scan_orphan_resources`** (`扫描孤儿与闲置云资源浪费`): Evaluates every inventory item against age, attachment, and traffic thresholds while respecting `do_not_delete` / retention tags.
2. **`summarize_waste_by_category`** (`按资源类型与区域汇总浪费`): Aggregates wasted resource counts, monthly dollars, and annual run-rate grouped by `resource_type`, `region`, or `owner`.
3. **`generate_cleanup_plan`** (`生成分阶段安全清理计划`): Classifies findings into `auto_archive_snapshot`, `owner_confirm_delete`, `manual_review`, and `protected_keep` waves with rollback guidance.
4. **`score_hygiene_index`** (`计算云资源卫生度评分`): Scores fleet cost hygiene from 0 to 100 based on wasted-spend ratio, aged-snapshot share, and owner-tag coverage.

## CLI Usage / 命令行用法

```bash
python -m src.cloud_waste_scan --list-tools
python -m src.cloud_waste_scan --tool scan_orphan_resources --args '{"resources":[{"resource_id":"vol-01","resource_type":"volume","attached":false,"age_days":45,"monthly_cost_usd":80}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
