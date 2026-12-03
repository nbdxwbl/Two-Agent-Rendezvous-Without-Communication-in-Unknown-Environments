# FBE-BT 长步数性能优化记录

## 触发案例

`maze_corridor4_64`，64×64，连通自由格 3100，双智能体 FBE-BT，步数上限 6200。用户报告此前运行耗时 73.955 s 并超时。

## Profiling 发现

在同一仓库、场景 seed 2026、算法 seed 2026 下，对 1200 步截断运行进行 cProfile：

- 51,197,124 次函数调用，累计约 26.2 s（含 cProfile 开销）。
- `FbeBT.select_action` 累计约 25.9 s。
- `min()` 累计约 11.2 s，其中 34,577,666 次调用来自 blob approach 目标选择的排序键。
- `point_to_geometry_distance`、Shapely 几何访问和轨迹采样/衰减是其他主要开销。

## 本轮无策略变化优化

原实现为每一个 BT blob candidate 构造 `approach = set(parent)`，即复制当前所有已知可达自由格；随后选择目标时执行：

`min(approaches, key=(depth[p], squared_distance_to_centroid, p))`

由于 `here` 被排除，而 BFS 的 `depth` 从当前格开始，任何非空可达集合的最小非零深度必定为 1。因此，该 `min` 的结果必定来自当前格四邻接且已知可达的第一层格子。改为只构造 `depth == 1` 的集合，保留完全相同的排序键、距离、坐标平局规则和候选顺序。

此优化不减少候选 blob 数、不更改评分、不更改 BT 几何、不改变轨迹采样或衰减、不改变目标评分规则；只是删除永远不可能成为 argmin 的更深层 approach cells。

## 验证

- 针对性测试：`tests/test_frontier_algorithms.py`、`tests/test_frontier_optimizations.py`、`tests/test_audit_regressions.py`：22 passed。
- `maze_corridor4_64`，A/B 起点来自场景 seed 2026，algorithm seed 2026，6200 步：TIMEOUT，6200 steps，运行耗时 23.126 s；A/B 分别访问 280/182 个不同格子。
- 1200 步 cProfile 对比：本轮改动前 26.207 s，改动后 12.025 s（均为 cProfile 运行时间，约 2.18×）。

## 解释与限制

完整 6200 步运行耗时受硬件、Python/Shapely/GEOS 版本和系统负载影响，不能把不同机器的 73.955 s 与 23.126 s 当作严格同机加速比。该优化不保证汇合成功；本次案例仍然按统一 2n 上限超时。进一步降低 BT 的轨迹并集/几何裁剪成本可能需要改变几何维护策略，必须单独进行严格几何及动作轨迹等价性验证。
