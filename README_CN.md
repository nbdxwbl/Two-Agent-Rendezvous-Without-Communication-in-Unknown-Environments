# 未知环境无通信双智能体汇合仿真

基于二维四邻域栅格地图，研究两个智能体仅依靠各自的局部观测和私有探索记录，在无通信条件下实现汇合。

## 算法

| 配置名 | 算法 | 方向参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness`、`initial_heading` |
| `short_dfs` | DFS 结合已知地图 BFS 最短回溯 | `handedness`、`initial_heading` |
| `cut_dfs` | `short_dfs` + 严格封闭区域剪枝 + BFS 最短出口撤离 | `handedness`、`initial_heading` |
| `edge` | `cut_dfs` + 最近已知外围入口 BFS + 外围贴墙保底 | `handedness`、`initial_heading` |
| `explore_edge` | `edge` + 空旷区域直行 + 已探索区域边界跟随 | `handedness`、`initial_heading` |
| `away` | `explore_edge` + 仅当前方遇墙时比较两侧已探索区域；无正面障碍时不贴物理墙，畅通则直行 | `handedness`、`initial_heading` |
| `bfs` | 左右优先广度优先探索 | `handedness`、`initial_heading` |
| `greedy` | 贪心最近前沿搜索 | `handedness`、`initial_heading` |
| `info` | Information-gain-per-cost：按前沿格相邻未知格数量与已知地图路径距离的比值选择目标；无前沿时回退到最近未访问已知 FREE 格 | `handedness`、`initial_heading` |
| `lat` | Latency-aware frontier：通过有限宽度束搜索规划短前沿序列，降低候选前沿的预计首次到达时间 | `handedness`、`initial_heading`；可选 `lookahead`、`beam_width`、`candidate_limit` |
| `god` | 全知集中式 BFS 对照上界 | A/B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

方向型算法使用 `handedness=left/right` 和 `initial_heading=up/right/down/left`。结果组合使用大写方向后缀，例如 `edge_R__edge_L`；结果目录还会按 A/B 初始朝向组合分类。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/explore_edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/away_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/greedy_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/info_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/lat_L_vs_wait.json
python -m tools.batch_experiment_manager --config configs/batches/waiting_for_mom_frontier_comparison.json
python -m examples.run_experiment --config configs/experiments/away_random_medium_48_seed2026.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2028.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2026.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

单次实验配置位于 `configs/experiments/`，批量实验配置位于 `configs/batches/`。完整字段说明和统一算法说明见 [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md)；Edge 改名和外围保底规则见 [`docs/edge_refactor_validation.md`](docs/edge_refactor_validation.md)，CutDFS/Edge 回溯一致性修复记录见 [`docs/edge_backtracking_parity_correction.md`](docs/edge_backtracking_parity_correction.md)。

## 关键规则

- A/B 各自接收自己的五格局部观测并维护私有历史；两个智能体不交换位置、地图、轨迹、搜索栈、剪枝状态或行动计划。
- 环境对算法是未知的；`short_dfs`、`cut_dfs`、`edge` 和 `explore_edge` 中的 BFS 只使用对应智能体已确认的可通行格子。
- `cut_dfs` 使用累计已观测 FREE/墙壁围出的封闭区域进行围棋式零气剪枝；不根据轨迹成环单独剪枝。已剪枝的已知 FREE 格仍允许 BFS 通过。
- `edge` 原样继承 `cut_dfs` 的探索、剪枝与回溯。探索首次返回 `WAIT` 后，从私有已知 FREE 图外围进行洪水填充（墙和未知格可过水），生成外圈闭合巡游路线；BFS 前往最近路线格，再按指定手侧巡游。只使用自身观测，不依赖地图边界标记、真实地图或另一智能体。
- `explore_edge` 独立继承 `edge`。前方 FREE 且尚未属于此前已探索区域时，在无邻近墙壁的开阔区域保持直行；八邻域中任意已知墙壁均结束开阔区直行，地图边缘没有例外。前方遇到此前已知 FREE 区域时按指定手侧跟随该区域边界；失去前方和手侧接触时清除跟随状态。其他情况使用原左右优先顺序，不计算新增视野评分。保底阶段继承 `edge`。
- 左右手沿同一闭合外圈反向巡游；窄通道允许往返、同一格允许重复出现。汇合保证仍要求双方最终进入同一外圈。
- `god` 读取完整地图，仅作为全知条件下的对照上界，不属于未知环境无通信策略。

## 结果

新结果保存在 `results/experiments/<算法对>/<A_B初始朝向>/<地图>/<实验名>/<run_id>/`。批量 CSV 汇总位于 `results/batch_summaries/`。
