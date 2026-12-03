# GOD BFS Oracle：全知汇合上界

`god` 是全知、集中式的最优汇合基准，不满足未知环境无通信约束。它在实验开始前读取完整地图和 A/B 初始位置，为双方规划路线。

## 目标

每个智能体每轮可沿四邻域移动一格或 WAIT。有效终点对包括：

- 同一格；
- 正交相邻格；
- 斜对角相邻，且两个正交侧格均可通行。

分别执行 A/B BFS 得到距离场 `dA`、`dB`，枚举所有有效终点对 `(u, v)`，最小化 `max(dA[u], dB[v])`。先到达的一方等待，因此该目标最小化同步汇合时间步。平局时依次偏好同格、正交相邻、斜对角，再按路径总长和坐标排序。

## 配置

A、B 必须同时使用 `god`：

```json
"algorithms": {
  "agent_a": {"name": "god"},
  "agent_b": {"name": "god"}
}
```

示例：`configs/experiments/god_bfs_oracle.json`。运行：

```bash
python -m examples.run_experiment --config configs/experiments/god_bfs_oracle.json
```

## 解释

`god` 使用的信息强于普通策略，只作为理想信息条件下的上界，不应被描述为满足无通信未知环境约束的竞争算法。复杂度为两次 BFS 加每个 A 终点的常数数量候选检查，时间与空间均为 `O(V + E)`。
