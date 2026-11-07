# 双智能体未知环境无通信汇合仿真

用于研究两个智能体在四邻域栅格环境中的独立探索与汇合。双方同步行动，只能使用各自的局部观测和私有地图，不读取对方状态，也不进行通信。

## 模型约束

- 移动：上、右、下、左四邻域，每步执行一次同步决策。
- 观测：当前位置及上下左右四个相邻格，共五格。
- 信息：A、B 分别维护私有已知地图；未知格不可直接进入。
- 汇合：进入同一格，或两者曼哈顿距离为 1。
- 地图：由独立的 `maps/` 包加载或生成。

## 算法

| 配置名称 | 算法 | 说明 |
|---|---|---|
| `dfs` | 左/右优先 DFS | 显式 DFS 栈；左优先为 L-F-R，右优先为 R-F-L，按父节点回溯 |
| `bfs` | 左/右优先 BFS | BFS 队列扩展，沿已知可通行地图导航到队列目标 |
| `greedy_frontier` | 贪心前沿搜索 | 每次导航到最近可达的已知前沿点；不维护 DFS 搜索树 |
| `dfs_shortest_backtracking` | 最短回溯左右优先 DFS | 保留 DFS 分支顺序；优先最短路返回栈内待探索分支，无此类分支时转向最近可达前沿点 |
| `random_walk` | 随机游走 | 从当前已知可通行邻格中随机选择 |
| `god_bfs` | 全知最优汇合基准 | 使用完整地图集中规划，仅作 oracle 上界，不满足未知环境无通信约束 |
| `scripted_demo` | 固定动作测试策略 | 用于流程测试，不是探索算法 |

DFS/BFS 及两种前沿算法支持 `handedness: left/right` 和 `initial_heading: up/right/down/left`。最短回溯 DFS 可用 `dfs_shortest_backtracking`、`dfs_shortest`、`dfs_shortest_left`、`dfs_shortest_right` 配置名。

## 运行

安装依赖：

```bash
pip install -r requirements.txt
```

本代码包未包含体积较大的 `maps/` 目录。运行前需将项目原有的 `maps/` 源码包及对应地图数据放回项目根目录；没有该目录时，地图加载、生成和完整仿真测试无法运行。

单次实验：

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
```

贪心前沿搜索：

```bash
python -m examples.run_experiment --config configs/experiments/greedy_frontier_dual_left_right.json
```

最短回溯左右优先 DFS：

```bash
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
```

批量实验预览与运行：

```bash
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

## 配置与结果

- 单次实验：`configs/experiments/`
- 批量实验：`configs/batches/`
- 可复用初始位置场景及索引：`configs/scenarios/`
- 默认结果目录：`results/experiments/`
- 每次运行单独保存，不覆盖相同条件的历史运行。结果包含配置快照、地图快照、逐步记录、轨迹 CSV 和汇总 JSON。

## 文档

- `configs/README_CONFIG_CN.md`：实验配置速查。
- `docs/bfs_dfs.md`：DFS、BFS、贪心前沿和最短回溯 DFS 说明。
- `docs/architecture.md`：模块边界与数据流。
- `docs/scenario_management.md`：场景复用和结果目录。
- `docs/redundancy_audit.md`：冗余文件检查及清理建议。
