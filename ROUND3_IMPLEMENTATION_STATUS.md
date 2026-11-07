# 第三轮实现记录

## 完成内容

1. **汇合判定**：新增 `success_diagonal`。两个智能体斜对角相邻时，只有两侧正交格均可通行才成功；任一侧为墙或边界均不成功。Simulator 与 GOD BFS oracle 使用相同规则。
2. **严格封闭区域剪枝**：新增 `CutDFS`（`cut_dfs`），继承 `short_dfs`。以已知物理障碍/边界和自身完整轨迹为虚拟边界，从已知包围盒外部洪水填充；仅剪枝与外部不连通且边界接触自身轨迹的内部连通分量。轨迹边界保留可通行，剪枝只作用于本智能体的私有规划视图，且不重新激活。
3. **短算法名**：`dfs`、`bfs`、`greedy`、`short_dfs`、`cut_dfs`、`god`、`random`、`demo`、`wait`。旧长名称仍可作为输入别名。
4. **左右标签**：统一为大写 `_L` / `_R`。目录、metadata 的 `algorithm_a/b`、批量 CSV 均使用完整标签，例如 `dfs_L__dfs_R`、`cut_dfs_L`。
5. **等待策略**：新增 `WaitPolicy`，固定返回 `WAIT`；与 `demo` 的固定动作测试策略分开。
6. **运行期统计**：最终策略配置写入 `algorithm_a_runtime_config` / `algorithm_b_runtime_config`；批量 CSV 增加剪枝格数和剪枝事件数。
7. **配置与文档**：新增 `cut_dfs_dual_left_right.json`、`dfs_L_vs_wait.json`；更新 README、配置速查、算法/架构/GOD 说明、变更记录和冗余审查。
8. **批次标签**：将旧的错误批次标签修正为 `dfs_L_vs_dfs_L_9maps_10seeds`，保留原 A/B 均为左优先 DFS 的实际策略，不更改实验条件。

## 验证

- `python -m compileall -q .`：通过。
- JSON 解析：全部配置文件通过。
- 单次实验配置验证：全部通过。
- pytest：140 passed。
- 由于本轮上传不含 `maps/` 源码和地图数据，测试时使用了临时、最小兼容 `maps` shim 与八格环测试地图；这些临时文件未纳入交付包。因此，实际 `maps/` 版本的接口兼容性仍需在恢复原地图包后复核。

## 结果命名说明

旧 `results/` 没有迁移或重命名。新运行才使用短算法标签；研究者可按计划归档/删除旧结果后重新运行。
