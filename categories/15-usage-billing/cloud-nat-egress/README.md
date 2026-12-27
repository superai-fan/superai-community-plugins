# NAT Gateway vs VPC Endpoint Optimizer (`cloud-nat-egress`)

Bilingual FinOps network-cost tool comparing NAT gateway hourly + data-processing charges against VPC gateway endpoints (free S3/object-store style) and private interface endpoints, computing exact break-even traffic thresholds.

NAT 网关与私网终端节点流量成本优化器：评估各私网服务经由 NAT 网关与切换至私网终端节点（免费网关型或按 AZ 收费接口型）的月度账单差异、盈亏平衡 GB 阈值与迁移建议。

## Tools / 工具列表

1. **`compare_nat_vs_endpoint`** (`对比单服务 NAT 与终端节点成本`): Evaluates current NAT processing cost vs `gateway_endpoint` or `interface_endpoint` across AZ count, returning monthly savings and exact break-even GB.
2. **`audit_service_endpoints`** (`批量审计多服务私网切换收益`): Analyzes a list of destination traffic flows (object storage, container registry, secrets API, logs) ranking highest-ROI endpoint migrations.
3. **`calculate_nat_fleet_bill`** (`核算多可用区 NAT 网关总账单`): Computes monthly and annual NAT gateway fixed hourly plus data-processing spend across regions and AZs.
4. **`find_interface_breakeven`** (`求解接口终端节点盈亏平衡流量`): Solves minimum monthly GB required for a paid interface endpoint to beat NAT data processing across 1–4 AZs.

## CLI Usage / 命令行用法

```bash
python -m src.cloud_nat_egress --list-tools
python -m src.cloud_nat_egress --tool compare_nat_vs_endpoint --args '{"monthly_gb":2000,"endpoint_type":"interface","az_count":2}'
```

## Testing / 测试

```bash
python -m pytest -q
```
