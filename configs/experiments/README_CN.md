# 单次实验配置说明

每个 JSON 文件描述一组实验条件。A、B 算法分别配置，地图、初始位置、步数上限和输出目录均由配置文件控制。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/<配置文件>.json
```

## 主要字段

- `experiment_name`：实验组名称。
- `map`：地图来源及地图参数，支持 `movingai`、`simple_test`、`generated`。
- `scenario`：A/B 初始位置、初始位置种子和连通性约束。
- `algorithms.agent_a`、`algorithms.agent_b`：分别设置两名智能体的策略。
- `simulation.max_steps`：`"2n"` 或非负整数；`2n` 为共同连通分量可通行格数的两倍。
- `simulation.algorithm_seed`：算法随机种子；B 使用该种子加 1。
- `visualization.mode`：`headless`、`live` 或 `step`。
- `recording.flush_every_steps`：逐步记录刷新间隔，默认 256。
- `output.root_dir`：结果根目录，默认 `results/experiments`。

## 支持的策略

| `name` | 用途 | 主要参数 |
|---|---|---|
| `dfs` / `dfs_left` / `dfs_right` | 原始左右优先 DFS | `handedness`、`initial_heading` |
| `bfs` / `bfs_left` / `bfs_right` | 左右优先 BFS | `handedness`、`initial_heading` |
| `greedy_frontier` | 最近可达前沿点搜索 | `handedness`、`initial_heading` |
| `dfs_shortest_backtracking` | 方案 C：最短回溯左右优先 DFS | `handedness`、`initial_heading` |
| `dfs_shortest` / `dfs_shortest_left` / `dfs_shortest_right` | 最短回溯 DFS 别名 | 可从名称推断左右优先级 |
| `random_walk` | 随机游走 | 无 |
| `scripted_demo` | 固定动作测试策略 | 必填 `action` |
| `god_bfs` | 全知最优汇合基准 | A、B 必须同时使用 |

`handedness` 为 `left` 或 `right`；`initial_heading` 为 `up`、`right`、`down` 或 `left`。正式比较时固定地图、场景、步数上限和种子，只改变待研究的算法因素。

## 新增算法示例

本目录提供：

- `greedy_frontier_dual_left_right.json`
- `dfs_shortest_backtracking_dual_left_right.json`

两份配置均使用左优先 A 与右优先 B，可复制后替换地图、场景和随机种子。

## 地图依赖

当前源码包未包含 `maps/`。运行 `movingai`、`simple_test` 或 `generated` 配置前，需要恢复项目原有的 `maps/` 包；基准地图还需位于相应数据目录。
