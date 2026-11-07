# 未知环境无通信双智能体汇合仿真

基于二维四邻域栅格地图，研究两个智能体仅依靠各自局部观测、无通信条件下的汇合策略。

## 算法

| 配置名 | 算法 | 方向参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness` |
| `bfs` | 左右优先 BFS | `handedness` |
| `greedy` | 贪心前沿搜索 | `handedness` |
| `short_dfs` | 最短回溯左右优先 DFS（方案 C） | `handedness` |
| `cut_dfs` | 最短回溯 DFS + 严格封闭区域剪枝 | `handedness` |
| `god` | 全知集中式 BFS 上界 | 无；A/B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

左右优先结果目录使用大写后缀，例如 `dfs_L__dfs_R`。其他算法不添加方向后缀。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

单次实验配置位于 `configs/experiments/`，批量实验配置位于 `configs/batches/`。地图源码包 `maps/` 和基准地图数据需单独放回项目根目录。

## 关键规则

- 每个策略只接收自己的五格局部观测和私有历史，不读取真实地图或对方状态。
- 移动仅允许上下左右；汇合包括同格、正交相邻，以及无遮挡斜对角（两个正交侧格均可通行）。
- `cut_dfs` 将已知物理障碍与自身轨迹作为虚拟边界，通过洪水填充识别封闭区域；内部区域严格剪枝，轨迹边界保留可通行。
- `god` 使用完整地图，仅作为全知上界，不属于未知环境无通信策略。

## 结果

新结果保存在 `results/experiments/<算法对>/<地图>/<实验名>/<run_id>/`。每次运行独立保存 metadata、配置快照、地图快照、逐步记录、轨迹和汇总。批量汇总位于 `results/batch_summaries/`。
