# 大地图性能优化第一阶段：Greedy 与 Info

日期：2026-11-22  
基线：用户上传的 `1.zip` 原始项目  
范围：仅优化 `greedy`、`info` 及二者共用的已知地图搜索辅助代码；不修改 `cut`、`edge`、`explore_edge` 的算法实现。

## 1. 优化边界

本阶段只减少重复计算，不改变算法策略。以下行为保持不变：

- 私有地图来源和局部感知范围；
- Greedy 的最近可达 Frontier 选择规则；
- Info 的 `Gain / (Distance + 1)` 评分规则；
- Info 的评分相等时依次比较信息增益、距离、BFS 访问顺序；
- 左优先 `L-F-R-B`、右优先 `R-F-L-B` 的邻居展开顺序；
- 已选目标的保持、失效和到达处理；
- 已知 FREE 地图上的最短路径导航；
- 汇合判定、同步移动和仿真终止规则。

未修改实验 JSON 配置字段，也未增加第三方依赖。

## 2. 代码改动

### 2.1 `algorithms/directional_search.py`

新增 `PrivateKnownMapIndex`，每个策略实例独立维护：

- 私有已知状态字典；
- 已知 FREE 格集合；
- Frontier 集合及其信息增益数量。

首次决策从 `AgentObservation._iter_known_items()` 建立索引。正常仿真中，每次新决策只处理上一轮最新的五格局部观测，并重新计算新观测格及其四邻域的 Frontier 状态。若发现跳步、版本增量与局部观测不匹配或无法安全增量更新，则回退到完整私有地图重建。

新增两个定向 BFS：

1. `known_free_bfs_first_frontier()`：按原有相对方向顺序展开，出队时遇到第一个未排除 Frontier 即停止。它等价于原完整 BFS 访问序列中的第一个目标。
2. `known_free_shortest_path()`：只搜索当前目标所需的最短路径，发现目标后立即停止；邻居顺序与原 `known_map_bfs_tree()` 一致。

原有 `known_map_bfs_tree()` 未删除、未改写，其他算法仍可继续使用。

### 2.2 `algorithms/greedy_frontier.py`

- 使用私有增量索引判断 Frontier；
- 最近 Frontier 选择改为目标终止 BFS；
- 路径重规划改为目标终止 BFS；
- 保留 `_resolved_frontiers` 和原有目标状态管理。

### 2.3 `algorithms/info_frontier.py`

- 使用增量索引获取 FREE 集合、Frontier 和信息增益；
- 改为逐距离层 BFS；
- 在每层全部候选处理完成后，使用信息增益上界判断是否能安全停止；
- 仅在最终目标确定后重建路径；
- 路径重规划使用目标终止 BFS。

安全提前终止条件采用整数交叉相乘：

`best_gain * (current_distance + 2) > 4 * (best_distance + 1)`

因为四邻域格的信息增益最大为 4。严格大于号不可改为大于等于：如果未来层得分相等，仍可能因原有“信息增益优先”规则胜出。使用整数比较也避免浮点舍入误差造成错误提前退出。

## 3. 大地图基准

地图：`maps/benchmarks/movingai/random/random512-25-1.map`  
尺寸：512×512  
地图可通行格总数：195,352  
固定起点：A `(73, 240)`，B `(450, 295)`，由 `sample_start_positions(seed=2026)` 产生  
A 使用左优先，B 使用右优先  
计时：`Simulator.run()`，`retain_history=False`，不创建逐步历史记录  
固定轮数对照：2,000 轮。此项是性能压力测试，不是完整 2n 运行。

| 算法 | 原始代码 | 第一阶段优化 | 加速倍数 |
|---|---:|---:|---:|
| Greedy | 4.4754 s | 0.1064 s | 42.1× |
| Info | 13.8598 s | 0.1288 s | 107.6× |

不同机器、Python 版本和系统负载会影响绝对时间；应优先比较同一环境中的配对结果。

### 3.1 完整 `2n` 上限运行

同一地图的真实四连通分量大小为 195,352，因此仿真最大步数为 390,704。

| 算法 | 实际结束轮数 | 运行时间 | 结果 |
|---|---:|---:|---|
| Greedy | 6,552 | 0.361 s | `success_diagonal` |
| Info | 89,092 | 9.168 s | `success_diagonal` |

两者均在达到 `2n` 上限前成功汇合。该结果证明本次优化版能够在这张 512×512 大地图上完成完整的成功试验；不代表其他地图也必然在相同时间内成功。

## 4. 行为一致性验证

### 4.1 512×512 配对轨迹

在原始项目与优化项目中，使用同一地图、同一起点、相同策略方向、相同随机种子和 2,000 轮上限，保留逐步 `StepRecord` 并计算轨迹 SHA-256。

- Greedy：原版与优化版轨迹摘要完全相同；
- Info：原版与优化版轨迹摘要完全相同；
- 两个策略的终态、步数、双方访问统计及已知地图统计一致。

### 4.2 随机地图配对

使用 20 个随机地图种子；每张地图分别运行 Greedy 和 Info 的左右优先双智能体组合，共 40 组双智能体仿真。每组比较逐步动作、双方位置、状态和终态统计，40/40 组轨迹摘要完全一致。

### 4.3 搜索等价性单元测试

新增 `tests/test_frontier_optimizations.py`：

- 300 组随机私有地图：Info 分层搜索目标与原完整 BFS 参考实现完全一致；
- 300 组随机私有地图：Greedy 提前终止 BFS 与原完整 BFS 目标完全一致；
- 200 组随机地图：目标终止最短路径与原 BFS 树重建路径完全一致；
- 增量索引逐次观测更新后，与从完整私有地图重新计算的 FREE / Frontier / Gain 集合完全一致。

本阶段相关测试：`41 passed`，其中跳过的是项目原有 CutDFS 测试（不属于本阶段范围）。

## 5. Info 性能剖析

在同一 512×512 地图上，Info 双智能体运行 1,500 轮，使用 cProfile：

| 指标 | 原始代码 | 优化代码 |
|---|---:|---:|
| 函数调用量 | 106,810,367 | 738,749 |
| 剖析总耗时 | 27.745 s | 0.298 s |
| `known_state()` 调用 | 20,697,387 | 核心搜索中不再调用 |
| 完整 BFS 树构建 | 2,676 次 | Info 目标选择不再构建完整 BFS 树 |

剖析总调用量减少约 99.3%。

## 6. 全项目回归状态

使用相同 Python 环境和 `PYTHONPATH` 执行全套 pytest：

| 版本 | Passed | Failed |
|---|---:|---:|
| 原始项目 | 282 | 226 |
| 第一阶段优化 | 286 | 226 |

失败测试的 226 个测试 ID 与原始项目完全相同，没有新增失败项；新增的 4 项优化测试全部通过。原始项目已有失败项并未在本阶段修复，以避免扩大改动范围。

## 7. 本阶段文件范围

修改：

- `algorithms/directional_search.py`
- `algorithms/greedy_frontier.py`
- `algorithms/info_frontier.py`

新增：

- `tests/test_frontier_optimizations.py`
- `docs/performance_optimization_phase1.md`

第二阶段的 Cut、Edge、ExploreEdge 优化尚未执行。
