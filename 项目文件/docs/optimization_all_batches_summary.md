# 双智能体汇合项目：六批优化总览

## 总体原则

六批优化均以保持算法决策语义为前提，优先减少重复计算、内存申请、地图初始化和结果 I/O。Away 已被用户确认废弃，因此不纳入优化范围；`algorithms/away.py` 在最终整合版中与第五批版本逐字节一致。

## 六批工作内容

| 批次 | 范围 | 主要成果 |
|---|---|---|
| 1 | 基础环境与测试体系 | NumPy/SciPy/Numba 独立导入；pytest 同时收集主测试和地图测试；依赖隔离回归测试 |
| 2 | Edge 外圈动态维护 | 朝向感知的外圈状态索引；局部后继检测；最早受影响位置后的后缀重追踪；FREE 栅格几何扩容；完整重建后备 |
| 3 | CutDFS 路径缓存 | 区分完整地图版本与 FREE 图版本；障碍物-only 变化不触发无效 BFS；缓存 Numba 邻居方向数组 |
| 4 | 仿真与地图数据 | MapRegistry LRU；不可变地图指纹和连通分量缓存；固定种子采样顺序保持一致；Simulator 共享只读地图快照 |
| 5 | 历史内存与结果 I/O | 稀疏历史计数索引；Summary 模式紧凑轨迹/访问事件；Recorder 批量写入；批量索引延迟重建及中断恢复 |
| 6 | 最终整合 | Edge 状态缓冲区按栅格周长估计初始容量；修正旧测试契约；完成全项目回归和随机地图轨迹对照 |

## 最终验收

- 全量测试：586 passed，0 failed，1 warning。唯一 warning 是测试主动模拟结果索引文件被占用，验证运行不中断及后续索引恢复。
- 编译检查：`python -m compileall -q algorithms maps simulation experiments tools tests` 通过。
- 随机地图行为对照：Edge、ExploreEdge、CutDFS、DFS、BFS 各 30 个种子，共 150 组；逐步记录 SHA-256、状态、步数和双方统计与原始上传基线一致。
- Edge 大地图状态轨迹：512/1024/2048 全 FREE 合成栅格均完成外圈提取；40x40 蛇形树在超过周长初始容量时自动扩容，并与 Python 参考轨迹一致。
- Edge/CutDFS 长跑：512x512 `maze512-16-3.map` 的 50,000 轮诊断中，Edge/Edge 于 48,747 轮成功汇合；CutDFS/CutDFS 达到 50,000 轮上限未汇合。单次耗时见 `optimization_batch6_final_integration.md`，不作为普遍加速倍数承诺。

## 重要边界

1. 150 组随机测试证明的是这些固定随机样本上的轨迹等价，不构成对所有地图的数学证明。
2. Edge 的动态后缀更新保留完整重建安全后备；当地图边界扩容、FREE 连通性无法证明、FREE 被移除或局部等价条件不满足时，仍然完整重建。
3. 2048x2048 合成地图外圈内核测试通过，但没有声称已经完成 2048x2048 全地图双智能体完整探索基准。
4. 2048x2048 稠密栅格的 Edge generation/index scratch 数组约占 160 MiB，整体 RSS 仍有进一步压缩空间。
5. `retain_history=True` 完整历史模式和逐步记录 schema 保持兼容；Summary 模式使用紧凑序列容器，外部扩展代码若依赖 `retain_history=False` 下 `trajectory` 必须是 Python `list`，应改为依赖序列接口。

## 详细文档

- `optimization_batch1_p0.md`
- `optimization_batch2_edge.md`
- `optimization_batch3_cut_route_cache.md`
- `optimization_batch4_simulation_map_cache.md`
- `optimization_batch5_history_and_result_io.md`
- `optimization_batch6_final_integration.md`
