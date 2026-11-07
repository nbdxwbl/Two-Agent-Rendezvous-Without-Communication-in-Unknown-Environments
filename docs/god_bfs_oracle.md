# GOD BFS Oracle：最优汇合对照算法

## 1. 定位

`god_bfs` 是一个**全知、集中式、最优上界基准**，不是满足“未知环境、无通信”约束的普通智能体算法。它在实验开始前读取完整真实地图和 A/B 双方初始位置，并同时为双方规划路线。论文中应将它作为理想信息条件下的 upper-bound / oracle baseline，与未知环境、私有观测算法进行对照时明确说明信息条件不同。

## 2. 优化目标

项目当前的成功条件是：同一格汇合，或曼哈顿距离为 1 的四邻接汇合。每个时间步中，双方各自可以移动一格或 WAIT；智能体之间不阻挡对方。

分别从 A、B 初始位置执行四邻域 BFS，得到距离场 `dA`、`dB`。枚举所有可达终点对 `(u, v)`，其中 `u == v` 或 `Manhattan(u, v) == 1`。最小化：

`T* = min_(u,v valid) max(dA[u], dB[v])`

选择该终点对后，双方沿各自 BFS 最短路径移动；先到达的一方 WAIT，直到另一方到达。该目标在当前移动、等待和汇合规则下等价于最少同步时间步，因此是严格最优的 makespan 目标。它与简单地让双方都走到同一个中心格不同，允许最优的相邻格汇合。

同等最优步数时，程序依次优先选择同一格汇合、较小的双方路径长度总和，以及坐标字典序，以保证结果可复现。

## 3. 配置

双方都必须使用 `god_bfs`（也接受别名 `god`），不允许只给其中一个智能体使用，也不允许与 DFS/BFS/Random Walk 混搭：

```json
"algorithms": {
  "agent_a": {"name": "god_bfs"},
  "agent_b": {"name": "god_bfs"}
}
```

示例配置：`configs/experiments/god_bfs_oracle.json`。

运行：

```powershell
python -m examples.run_experiment --config configs/experiments/god_bfs_oracle.json
```

也可以在批量管理器的 `algorithm_pairs` 中将 A、B 都设为 `god_bfs`。

## 4. 记录内容

实验 metadata 的算法配置中会记录：双方目标格、各自最短路线长度、最优联合汇合步数、终点对、优化目标及 `information_scope`。算法名为 `god_bfs_oracle`，配置名为 `god_bfs`，便于在分析软件中与普通 BFS 区分。

## 5. 复杂度

地图有 V 个可通行格、E 条四邻接边。两次 BFS 为 `O(V + E)`；枚举每个 A 可达格及其最多 5 个候选 B 终点为 `O(V)`；内存为 `O(V)`。不需要构造 `V × V` 的联合状态空间，适合当前 32×32、48×48、64×64 地图。

## 6. 解释实验结果

- GOD 的 `steps` 是当前仿真模型下可达到的最少同步时间步。
- 其他算法的 `steps / GOD steps` 可作为相对于 oracle 最优时间的比较量（仅在同一地图、同一初始位置和相同成功判定下比较）。
- GOD 的信息条件比研究中的未知环境、无通信算法更强，因此不能把 GOD 当成同等约束下的公平竞争者；它用于提供理想上界参照。
- GOD 计划如果超过人为设置的 `max_steps`，仿真仍会按统一步数上限终止；基准实验建议使用 `2n`。
