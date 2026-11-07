# 单次实验配置

运行：

```bash
python -m examples.run_experiment --config configs/experiments/<配置文件>.json
```

配置包含地图、A/B 初始场景、算法、步数上限、记录、可视化和结果目录。

## 算法名称

| `name` | 算法 | 参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness`、`initial_heading` |
| `bfs` | 左右优先 BFS | 同上 |
| `greedy` | 贪心前沿搜索 | 同上 |
| `short_dfs` | 方案 C 最短回溯 DFS | 同上 |
| `cut_dfs` | 最短回溯 DFS + 严格封闭区域剪枝 | 同上 |
| `god` | 全知最优汇合基准，A/B 必须同时使用 | 无 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | `action` |
| `wait` | 原地等待 | 无 |

`handedness` 为 `left/right`，`initial_heading` 为 `up/right/down/left`。旧名称仍可读取，但新结果统一写入短名称。

## 结果目录命名

有左右优先参数的算法使用大写后缀，例如 `dfs_L__dfs_R`、`short_dfs_L__short_dfs_R`。无方向参数的算法直接使用短名称，例如 `god`、`random`、`wait`。

## 示例配置

- `dfs_dual_left_right.json`
- `bfs_dual_left_right.json`
- `greedy_frontier_dual_left_right.json`
- `dfs_shortest_backtracking_dual_left_right.json`
- `cut_dfs_dual_left_right.json`
- `dfs_L_vs_wait.json`
- `god_bfs_oracle.json`

运行前需恢复项目的 `maps/` 源码包和对应地图数据。
