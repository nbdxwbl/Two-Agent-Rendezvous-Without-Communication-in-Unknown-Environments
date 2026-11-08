# 在线探索策略

所有普通策略只接收本智能体的 `AgentObservation`，不得读取真实地图、环境对象或另一智能体状态。路径导航只经过已知 `FREE` 格。

## 原始 DFS：`dfs`

维护私有 DFS 栈、父节点和已发现集合。左优先按 L-F-R，右优先按 R-F-L 选择新分支；无新分支时沿父节点逐格回退。作为原始基准保留。

## BFS：`bfs`

使用 FIFO 队列扩展已知节点，并通过已知地图最短路径前往队列目标。方向优先级只影响邻居发现顺序及等长路径平局。

## 贪心前沿：`greedy`

前沿点是已知 `FREE` 且邻接至少一个未知格的节点。每次选择当前可达的最近前沿点并用 BFS 导航；不维护 DFS 栈。

## 最短回溯 DFS：`short_dfs`

方案 C 的两层策略：先在 DFS 栈中选择最近的待探索祖先并最短路返回；栈内没有待探索分支时，再导航到最近可达全局前沿点。到达后恢复左右优先 DFS。

## 封闭区域剪枝 DFS：`cut_dfs`

继承 `short_dfs`，增加严格封闭区域剪枝：

1. 将已知物理障碍/边界和自身完整活动轨迹作为局部虚拟边界。
2. 将边界以外可达的未知/可通行位置作为洪水填充起点。
3. 与外部不连通、且边界包含自身轨迹的内部连通分量判为封闭区域。
4. 将内部坐标永久标记为 `PRUNED`，在本智能体的规划视图中按障碍处理。
5. 轨迹边界本身保留可通行；不修改真实地图，也不影响另一智能体的私有地图。

未知内部区域只有在被已知障碍与自身轨迹共同证明封闭后才会剪枝。该规则是严格剪枝，不提供重新激活机制。

## 结果诊断

`cut_dfs` 的最终 `pruned_cell_count`、`prune_events` 等运行期计数写入 `algorithm_a_runtime_config` / `algorithm_b_runtime_config`，批量 CSV 同步记录剪枝格数和事件数。


## cut_short_dfs

This variant combines strict enclosed-region pruning with a one-time shortest-path evacuation. Before committing newly detected pruned cells, it finds the nearest reachable unpruned exit using BFS over the agent's own known-FREE cells. It follows the reserved route once, then resumes cut_dfs / shortest-backtracking behavior. The original `cut_dfs` implementation remains unchanged.
