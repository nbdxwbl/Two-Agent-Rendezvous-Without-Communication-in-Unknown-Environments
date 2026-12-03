# Edge / ExploreEdge 继承链性能补强记录（2026-11-22）

## 1. 本轮目标与结论

本轮以 `rendezvous_info_worst_case_fixed.zip` 为基线，只处理 Edge / ExploreEdge，不修改 Greedy、Info、CutDFS 的实现和策略。

用户提出 Edge 看起来没有继承 CutDFS 高速方案。代码审查确认：`Edge(CutDFS)` 的正常探索阶段每轮直接调用 `super().select_action()`，即 CutDFS 的完整优化路径；`ExploreEdge(Edge)` 再继承 Edge。此前报告中的 Edge 2.63× / ExploreEdge 2.54× 来自“从第 1 轮强制进入保底巡航”的隔离测试，不是完整算法相对原始项目的加速倍数，也没有体现 CutDFS 探索阶段的继承收益。

本轮补强的目标是：

1. 保证 Edge 进入保底阶段时直接复用 CutDFS 已维护的 FREE 集合，不做第二份 O(n) 复制。
2. 利用项目局部观测模型证明真实运行中的已知 FREE 集合四连通，跳过重复 SciPy 连通分量标记；外部任意快照仍走精确连通性判断。
3. 减少首次外圈栅格构建时对大 FREE 集合的 Python 多次遍历。
4. 去除 Edge 与父类完全重复的一次墙面判断。
5. 减少 ExploreEdge 每轮重复清理局部缓存，并避免仅保存 `id(observation)` 可能发生的对象 id 复用问题。

## 2. 代码修改

### 2.1 Edge 直接复用 CutDFS 的 FREE 集合

当 CutDFS 的增量缓存已经就绪、且 Edge 在 CutDFS 返回 WAIT 后首次启动保底时，`_edge_free_cells_cache` 直接引用 `_known_free_cells_cache`，不再执行 `set(...)` 复制。Edge 开始保底后，CutDFS 不再执行探索决策；Edge 对最新局部观测的 FREE 增量同步仍然写入同一个私有集合。

这保留了两者的私有信息边界，没有引入真实地图或另一智能体信息。

### 2.2 已知 FREE 四连通快速路径

在仿真器真实观测模型中，每轮观测只包含当前位置及上下左右四格。当前位置必定是已知 FREE（起点或上一轮成功移动到的格子），所以任何新发现的 FREE 格都等于当前位置或与当前位置四邻接。由归纳可知，智能体累计的已知 FREE 集合始终四连通。

因此，使用 CutDFS 增量缓存的生产路径可以直接把 FREE 栅格视为当前位置的可达分量，不再额外执行 `_scipy_label`。如果观测来自外部快照、缺少 CutDFS 增量缓存，或后续增量违反“当前格/四邻格”约束，则关闭该快速路径，仍使用原来的精确连通分量标记 / Python BFS。

### 2.3 一次遍历构建外圈栅格

旧 `_rebuild_edge_free_mask()` 对同一 FREE 集合执行四次 `min/max` 生成器扫描，再执行两次 `numpy.fromiter` 扫描。新实现使用一次结构化 `numpy.fromiter` 读取坐标，之后通过 NumPy 向量化计算边界和栅格索引。

### 2.4 Edge 局部决策去重

Edge 的 `_choose_frontier_candidate()` 原先在没有可匹配墙面校准候选时委托给父类；父类会再次执行完全相同的 `wall_contact_decision()`。新实现直接返回父类在该分支中同样会返回的 `candidates[0]`，避免重复检查，候选顺序不变。

### 2.5 ExploreEdge 决策缓存生命周期

原实现每次 `select_action()` 先清空三个缓存，随后第一次查询又因 observation id 变化再清空一次。新实现保存不可变 Observation 对象引用，只有对象确实变化时才开始新的缓存 epoch。持有引用也避免旧对象释放后 Python 复用相同 id、导致错误复用旧缓存的理论风险。

开阔区直行、已探索区域边界跟随、墙壁优先级及候选排序均未改变。

## 3. 性能验证

### 3.1 完整正常探索阶段：Edge 确实继承 CutDFS 优化

地图：`random512-25-1.map`（512×512）；起点 A `(73, 240)`、B `(450, 295)`；A 左优先、B 右优先；算法种子 2026；`retain_history=False`；2000 轮上限。每组运行三次，报告中位数。原始基线为最初上传的 `1.zip`；优化版为本轮最终代码（包含此前 Greedy/Info/Cut 优化及 Info 最坏情况修复）。

| 算法 | 最初上传版本 | 当前综合优化版 | 约加速 |
|---|---:|---:|---:|
| CutDFS | 3.0615 s | 0.4037 s | 7.58× |
| Edge | 3.1181 s | 0.4599 s | 6.78× |
| ExploreEdge | 3.0896 s | 0.4492 s | 6.88× |

三种策略均运行满 2000 轮，测试窗口内为 timeout（不是汇合失败）。Edge 的正常探索耗时与 CutDFS 同一量级，证明 CutDFS 的优化路径已被继承。ExploreEdge 额外执行自身的局部空间判断，因此有小幅额外开销。

注意：该表的加速是“原始项目到当前综合版本”的端到端计算加速，不是 Edge 新增模块的独立加速倍数。

### 3.2 外圈首次构建专项

地图：`random512-25-1.map`；已知 FREE 集合 195,352 格，且与当前位置连通。比较本轮前后 `_prepare_outer_cycle()` 首次构建中位耗时（各 7 次）。

| 指标 | 本轮前 | 本轮后 | 改善 |
|---|---:|---:|---:|
| 首次外圈构建 | 0.2406 s | 0.0582 s | 约 4.13× |

外圈结果摘要 SHA-256 完全一致；外圈定向序列长度 5,618，外部连通区域 2,956 格，可达 FREE 格 195,352 格。

同时计入最近外圈目标 BFS 的“首次外圈构建 + 目标规划”微基准由 0.2014 s 降至 0.0784 s，约 2.57×；目标仍为 `(5, 242)`，路径长度仍为 81，外圈长度仍为 5,618。上述均是保底阶段微基准，不应误称为完整 Edge 仿真的加速倍数。

## 4. 行为一致性与测试

- 512×512 地图 Edge 2000 轮逐步记录 SHA-256：本轮前后完全一致。
- 512×512 地图 ExploreEdge 2000 轮逐步记录 SHA-256：本轮前后完全一致。
- 外圈序列、外部区域和可达 FREE 区域摘要：本轮前后完全一致。
- 新增测试覆盖 CutDFS FREE 集合引用复用、真实连通快速路径跳过重复 label、外部不连通快照继续精确过滤。
- Edge / ExploreEdge 相关测试文件集合：79 passed、4 failed。与本轮修改前基线相比，原有 4 个失败测试的 ID 完全相同；新增 6 项性能/缓存测试全部通过。历史失败涉及旧的 `_edge_graph` / `_edge_cruise_stack` 接口断言、已不存在的 `CellState.BOUNDARY` 枚举及既有墙面回归断言，不由本轮引入。

## 5. 修改文件范围

- `algorithms/edge.py`：FREE 集合共享、连通快速路径、一次遍历栅格构建、重复墙面检查去重、版本和配置元数据。
- `algorithms/explore_edge.py`：Observation 引用式缓存 epoch、版本和配置元数据。
- `tests/test_edge_performance_optimization.py`：新增 6 项回归测试；`tests/test_edge.py`：更新 Edge / ExploreEdge 版本号断言。
- `docs/performance_optimization_edge_inheritance.md`：本报告。
- `README.md`、`README_CN.md`：更新性能说明和继承链解释。

Greedy、Info、CutDFS、Away、其他算法、仿真器、配置 JSON、结果结构均未修改。
