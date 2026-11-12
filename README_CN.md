# 未知环境无通信双智能体汇合仿真

基于二维四邻域栅格地图，研究两个智能体仅依靠各自的局部观测和私有探索记录，在无通信条件下实现汇合。

## 算法

| 配置名 | 算法 | 方向参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness`、`initial_heading` |
| `short_dfs` | DFS 结合已知地图 BFS 最短回溯 | `handedness`、`initial_heading` |
| `cut_dfs` | `short_dfs` + 严格封闭区域剪枝 + BFS 最短出口撤离 | `handedness`、`initial_heading` |
| `corner` | 最终角点算法：全局待探索分支最短返回 + 私有已知地图右下角保底 | `handedness`、`initial_heading` |
| `bfs` | 左右优先广度优先探索 | `handedness`、`initial_heading` |
| `greedy` | 贪心最近前沿搜索 | `handedness`、`initial_heading` |
| `god` | 全知集中式 BFS 对照上界 | A/B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

方向型算法使用 `handedness=left/right` 和 `initial_heading=up/right/down/left`。结果组合使用大写方向后缀，例如 `dfs_R__dfs_L`；结果目录还会按 A/B 初始朝向组合分类。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/corner_dual_left_right.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

单次实验配置位于 `configs/experiments/`，批量实验配置位于 `configs/batches/`。完整字段说明和统一算法说明见 [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md)。

## 关键规则

- A/B 各自接收自己的五格局部观测并维护私有历史；两个智能体不交换位置、地图、轨迹、搜索栈、剪枝状态或行动计划。
- 环境对算法是未知的；`short_dfs`、`cut_dfs` 和 `corner` 中的 BFS 只使用对应智能体已确认的可通行格子。
- `cut_dfs` 在 `short_dfs` 的最短回溯基础上加入严格封闭区域剪枝；若存在可达的未剪枝出口，则在提交新剪枝区域前先用 BFS 计算最短撤离路线；完成撤离后继续最短回溯 DFS。
- `corner` 在回溯时优先利用自身已知物理自由图寻找最近的全局待探索分支；探索首次返回 `WAIT` 时，再在自身已知且从当前位置可达的 `FREE` 格中选择最下行、再最右侧的位置，用 BFS 前往并等待。该目标不是真实地图的右下角。
- `god` 读取完整地图，仅作为全知条件下的对照上界，不属于未知环境无通信策略。

## 结果

新结果保存在 `results/experiments/<算法对>/<A_B初始朝向>/<地图>/<实验名>/<run_id>/`。批量 CSV 汇总位于 `results/batch_summaries/`。
