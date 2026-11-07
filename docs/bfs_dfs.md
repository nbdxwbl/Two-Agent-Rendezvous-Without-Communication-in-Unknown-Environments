# 在线探索算法

## 共同信息边界

每个策略只接收自己的 `AgentObservation`：当前位置、私有已知格状态、访问历史和局部观测。策略不得读取真实 `GridMap`、`Environment` 或另一名智能体的状态。A、B 必须分别创建独立策略实例。

前沿候选只允许是已知 `FREE` 格。未知格不能直接进入。移动导航只经过已知可通行格；地图更新后，路径需要重新检查。

## 初始直行与墙壁接触

原始 DFS/BFS 在初始阶段沿配置的 `initial_heading` 直行，直到优先侧墙壁被观测到、前方受阻或发现已知循环。前方受阻时，若可行则绕过前方障碍，使其位于指定手侧。

接触墙壁后，相对方向优先级为：

- 左优先：左 > 前 > 右；
- 右优先：右 > 前 > 左。

DFS 的回退方向由其父节点关系决定；BFS 将四个方向按对应优先级用于队列扩展和最短路平局决策。

## 原始 DFS：`dfs`

- 维护私有 DFS 栈、已发现集合和父节点映射。
- 按左/右优先顺序选择尚未发现、已知可通行的邻居。
- 当前节点没有新分支时，沿栈中的父节点边逐格回退。
- 该实现保留为基准算法，不采用地图最短路替换父节点回退。

## BFS：`bfs`

- 使用 FIFO 队列维护已发现节点。
- 队列扩展与物理移动分离：智能体沿已知可通行地图的最短路径前往队列头节点。
- 反向 BFS 距离场在目标和私有地图版本不变时缓存；新知识出现后重新计算。

## 贪心前沿搜索：`greedy_frontier`

- 前沿点定义：已知 `FREE`，且至少有一个相邻格仍为未知的格子。
- 从当前位置对私有已知 `FREE` 子图执行 BFS，选择最近可达前沿点。
- 等距离目标按配置的相对方向优先级打破平局。
- 目标到达或不再是前沿点时重新选择；地图版本变化时重新规划路径。
- 它是目标驱动的前沿导航策略，不维护 DFS 搜索树，也不保证保留 DFS 的分支访问顺序。

## 最短回溯左右优先 DFS：`dfs_shortest_backtracking`

该策略实现方案 C 的两层回溯机制。它继承原始 DFS 的初始化、分支选择和左右优先规则，只替换“没有局部新分支时”的回溯决策。

1. **优先返回栈内待探索分支。** 在当前智能体的已知 `FREE` 地图上执行 BFS，检查当前 DFS 栈中的祖先节点。若祖先仍有已知、未发现且未访问的 `FREE` 邻居，则选择地图最短路距离最近的祖先；距离相同时优先较深的栈节点。随后沿已知地图最短路径前往该节点。
2. **前沿点兜底。** 如果 DFS 栈中没有可继续的已知分支，则在同一已知地图 BFS 顺序中选择最近的可达全局前沿点。到达后以该点建立新的 DFS 栈段，并恢复原有左右优先探索。
3. **路径重规划。** 路径仅经过已知 `FREE` 格。私有地图版本变化或路径状态不一致时重新计算；未知格永远不会被当作可通行路径。

该算法不是纯粹的贪心前沿搜索：DFS 栈中的待探索分支始终优先，只有栈内没有可继续分支时才启用全局前沿点兜底。原始 `dfs` 不受此改动影响。

算法配置可记录 `stack_backtrack_events`、`stack_backtrack_moves`、`frontier_relocation_events`、`frontier_relocation_moves`、`estimated_saved_moves_vs_parent_stack` 和 `path_replans` 等诊断计数。当前运行器在启动时生成算法配置快照，因此这些运行期计数尚未自动写回最终结果元数据；需要最终统计时应另行增加结束时元数据更新。

## 配置示例

```json
{
  "agent_a": {
    "name": "dfs_shortest_backtracking",
    "handedness": "left",
    "initial_heading": "up"
  },
  "agent_b": {
    "name": "dfs_shortest_backtracking",
    "handedness": "right",
    "initial_heading": "up"
  }
}
```

单次实验示例：`configs/experiments/dfs_shortest_backtracking_dual_left_right.json`。贪心前沿示例：`configs/experiments/greedy_frontier_dual_left_right.json`。
