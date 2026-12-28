# Kalman Tracker 2D / 二维卡尔曼目标跟踪器

Pure-Python 2D constant-velocity Kalman filter (`[x, y, vx, vy]`) featuring full 4×4 Joseph-form covariance updates, Mahalanobis chi-square outlier gating, Normalized Innovation Squared (NIS) consistency checks, multi-step uncertainty projection, and optional RMSE comparison against ground truth.

纯 Python 二维恒速卡尔曼滤波器（状态 `[x, y, vx, vy]`），支持 Joseph 形式 4×4 协方差更新、马氏距离野值门控、归一化新息平方（NIS）一致性检验、多步位置不确定性预测及与真值/原始传感器的 RMSE 对比。

## Features / 核心功能

- **Track 2D (`track_2d`)**: Filter a sequence of `[x, y]` measurements (allowing `null` dropouts), optionally rejecting outliers whose squared Mahalanobis distance `d^2` exceeds `gate_chi2` (default `9.21` for 99% chi-square, 2 DOF).
- **Predict Horizon (`predict_horizon`)**: Project a state vector `[x, y, vx, vy]` and covariance forward `h` steps under constant-velocity motion and process noise `q`.
- **Simulate Track (`simulate_track`)**: Generate deterministic synthetic 2D constant-velocity ground truth, Gaussian sensor noise, and injected outlier spikes for end-to-end validation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `track_2d` | Run 2D CV Kalman tracker with Mahalanobis gating | 运行二维恒速卡尔曼跟踪与马氏门控 |
| `predict_horizon` | Project state & position std forward H steps | 预测未来 H 步状态与位置不确定性 |
| `simulate_track` | Generate seeded noisy 2D track with outliers | 生成带噪声与野值的二维仿真轨迹 |

## CLI Usage / 命令行用法

```bash
python -m src.kalman_ekf_2d --list-tools
python -m src.kalman_ekf_2d --tool track_2d --args '{"measurements":[[0,0],[1,0.5],[2,1],[3,1.5]],"dt":1.0}'
```

## Python API Example / Python 调用示例

```python
from src.kalman_ekf_2d import handle_tool

sim = handle_tool("simulate_track", {"steps": 25, "noise_std": 0.5, "outliers": [10], "seed": 7})["result"]
res = handle_tool("track_2d", {"measurements": sim["measurements"], "ground_truth": sim["truth"], "gate_chi2": 9.21})
print(res["result"]["rmse_filtered"], res["result"]["rmse_raw"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
