# Edge / ExploreEdge 长时间保底巡航性能修复

日期：2026-11-22

## 1. 问题定位

上一轮 Edge 继承链优化只解决了 CutDFS 私有 FREE 集合的重复复制、冗余连通分量标记和首次栅格构建成本，没有解决保底巡航阶段的长时间热点。

Edge 每次决策都会同步五格局部观测。只要出现新 FREE 格，`_edge_cycle_dirty` 就会置位；下一次 `_prepare_outer_cycle()` 会再次执行外部 Flood Fill、提取暴露边界并调用 `_trace_outer_face()`。在保底巡航过程中，新 FREE 格可能连续出现，因此完整外圈状态轨迹会被每一步重新计算。

基线压力测试中，双 Edge 在 2,689 轮内调用 `_trace_outer_face()` 4,122 次，累计耗时 18.468 秒；完整 `_prepare_outer_cycle()` 累计耗时 26.186 秒，总仿真耗时 26.412 秒。这正是“短测正常、长时间巡航极慢”的原因。

## 2. 等价优化

### 2.1 连通生产路径跳过重复外部洪水

CutDFS 的私有 FREE 缓存来自静态地图上的五格局部观测：每个新增 FREE 位置只能是当前格或其四邻格，因此累计 FREE 集合始终四连通。对于四连通 FREE 分量，其最小 y 行中的第一个 FREE 格必然与 padded bounding box 的上侧外部水域相邻。因此，原有 `binary_propagation + binary_dilation + nonzero` 只为选出首个暴露 FREE 格；生产路径可以直接使用 mask 的首个 row-major FREE 位置，起点和外圈状态轨迹不变。

完整 exterior water mask 不参与实际 Edge 动作决策，故 `_edge_exterior` 改为惰性集合视图：运行时不计算；测试/诊断访问成员或遍历时再精确计算。非连通的外部输入快照仍使用原有 SciPy 连通分量和外部 Flood Fill。

### 2.2 Numba 编译确定性状态轨迹

`_trace_outer_face()` 的状态转移仍严格采用原来的左手相对顺序 `L-F-R-B`，状态仍为 `(position, heading)`，重复状态的首次访问索引仍决定 cycle 起点；右优先仍只反转同一 cycle。将这个顺序依赖的循环移入 Numba 编译函数，并复用：

- `seen_generation[y,x,heading]`：generation stamp，避免每轮清空完整访问数组；
- `seen_index[y,x,heading]`：保存状态第一次出现的位置；
- `position_generation[y,x]` / `position_index[y,x]`：构建 cycle 中每个位置的首次索引；
- 几何扩容的 `states` 输出缓冲区。

Cycle 与首索引使用只读 NumPy-backed Sequence/Mapping 视图，避免每次 trace 都创建完整 Python tuple 列表和字典。对负坐标或 Numba 不可用的情况，保留原 Python 参考实现。

## 3. 配对压力测试

地图：`random512-25-1.map`（512×512，195,352 FREE）；A/B 起点 `(73,240)` / `(450,295)`；A 左优先、B 右优先；algorithm seed 2026。为隔离保底巡航热点，双方先执行一次真实 CutDFS 决策以初始化其私有增量缓存，随后从第二次决策起强制 CutDFS 返回 WAIT，使 Edge 正常激活保底机制。

| 算法 | 基线耗时 | 优化耗时 | 加速 | 轮数/终态 | 轨迹摘要 |
|---|---:|---:|---:|---|---|
| Edge | 26.411 s | 0.567 s | 46.6× | 2,689 / success_diagonal | SHA-256 完全一致 |
| ExploreEdge | 26.627 s | 0.565 s | 47.1× | 2,689 / success_diagonal | SHA-256 完全一致 |

Edge 基线在 4,122 次外圈状态 trace 上耗时 18.468 s；优化后相同次数 trace 耗时 0.384 s。优化前后两个智能体的每步动作、位置和终态序列完全相同。以上是 fallback-only 隔离压力测试，不代表自然探索阶段或完整算法对所有地图的加速倍数。

## 4. 测试

新增 `tests/test_edge_numba_acceleration.py`：

1. 40 个随机四连通形状 × 左右手，Numba cycle 与 Python reference cycle 逐项一致；
2. 首索引映射完全一致；
3. 连通生产路径不调用完整 exterior propagation/dilation；
4. lazy exterior view 与开阔矩形的外部区域语义一致。

Edge/ExploreEdge 相关测试选择共 76 项通过。另有 3 项历史失败（两个旧 cruise graph/stack 属性测试，一个 wall recontact 历史轨迹测试）在修改前的综合基线包中也原样失败，本次未引入。完整项目测试基线为 226 failed / 306 passed，修改后为 226 failed / 311 passed；失败用例名称集合完全相同，没有新增失败。

## 5. 安装

`numba>=0.61` 已加入 `requirements.txt`。更新环境后执行：

```bash
pip install -r requirements.txt
```

首次使用会进行一次 JIT 编译；后续进程/运行会复用 Numba cache。若没有 Numba，程序仍使用 Python 参考实现，行为保持正确但失去主要的巡航加速。
