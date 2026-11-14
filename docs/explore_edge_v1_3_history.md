# ExploreEdge 1.3 修正与验证记录

## 修改范围

本次只修改 `algorithms/explore_edge.py` 中的局部探索决策状态，不修改 `edge.py`、`cut_dfs.py`、DFS/BFS 搜索框架、仿真器、汇合判定或第二条规则的边界候选排序。

## 问题复现与原因

用户提供的 `random_low_32`、seed 2026 记录中，蓝色 B 的两个决策状态如下。这里的“决策步 46/51”对应 `AgentObservation.step`；该决策动作写入下一条 `trajectory.csv` / `steps.jsonl` 记录。

### 决策步 46

- B 当前位置：`(31, 17)`
- 朝向：`UP`
- 前方 `(31, 16)`：`FREE`
- 右侧及右后方存在 `BOUNDARY`，但它们不在前向通道内
- 之前的实现把八邻域内任何 `BOUNDARY` 都当成直行终止条件；并且要求四个方向都必须为 `FREE`，因此地图侧边界会错误地阻止向前直行。

### 决策步 51

- B 当前位置：`(29, 14)`
- 朝向：`UP`
- 前方 `(29, 13)`：`FREE`
- 前方不属于此前已探索区域
- 当前指定手侧 `(28, 14)` 不接触此前已探索区域
- 但 `_explored_boundary_following` 仍然为 `True`，导致算法继续使用旧边界跟随候选，选择 LEFT。

## v1.3 修改

### 规则一：修正空旷直行的阻断范围

- 已知 `OBSTACLE` 仍然检查八邻域，保留已知斜对角墙体触发转向的原有行为。
- `BOUNDARY` 只有位于前方、前左或前右三个前向格时才阻止直行。
- 侧面或后方的地图边界不会阻止与边界平行的直行。
- 不再要求四个方向都为 `FREE`；只要求前方格已经确认 `FREE`，且该格不属于此前已探索区域。实际动作仍必须出现在 DFS 提供的合法未探索候选中。

### 规则二：清除过期边界跟随状态

- 前方格遇到此前已探索区域时，启动边界跟随。
- 已经启动后，仅当指定手侧仍接触此前已探索区域时继续保持。
- 若前方不再遇到旧区域、手侧也已失去接触，则清除旧状态，允许规则一恢复直行。
- 原有边界候选过滤、手侧判断及 Edge 优先级没有重写。

没有恢复第三条新增视野评分规则。

## 实验验证

固定条件：

- 地图：`random_low_32.map`，32×32，920 个 FREE 格
- 地图指纹：`cfefdb9f22244bad301851b30fdd38970fff062e79aea28fec81364f76437c75`
- A 起点：`(18, 2)`，RIGHT-handed，初始 UP
- B 起点：`(27, 19)`，LEFT-handed，初始 DOWN
- 场景种子：2026；算法种子：2026
- 最大步数：1840

| 版本 | 结果 | 汇合步数 | A/B 阻塞移动 |
|---|---|---:|---:|
| ExploreEdge 1.2（用户上传结果复现） | `success_same_cell` | 119 | 0 / 0 |
| ExploreEdge 1.3 | `success_same_cell` | 111 | 0 / 0 |

v1.3 比上传的 v1.2 结果减少 8 步。两次运行的地图、起点、朝向和种子一致。

### 第46/51步回归检查

由于修正后的状态机会在更早的决策处清除过期边界跟随状态，完整轨迹从早期步骤开始就可能与 v1.2 不同。因此，不能把新轨迹的第46/51步位置误称为旧轨迹的 `(31,17)` / `(29,14)`。

对此分别做了两种验证：

1. 对用户上传的旧轨迹决策状态建立独立回归测试：B 位于 `(31,17)`、朝向 UP 时选择 UP；B 位于 `(29,14)`、朝向 UP 时也选择 UP。
2. 在 v1.3 完整重跑中，B 在新的 `AgentObservation.step == 46` 和 `51` 两个决策点都选择了当前朝向：分别为 DOWN→DOWN、LEFT→LEFT。

### 其他回归

- `rooms_16_48`、seed 2031：仍为 84 步成功；此前已知斜对角墙体仍能结束空旷直行并恢复 Edge 方向优先级。
- `random_low_32`、seed 2028：v1.2 报告结果为 287 步；v1.3 重跑为 285 步成功。该结果用于检查先前 A 的直行决策几何没有被破坏；绝对步骤因轨迹改变不再作为逐步相等条件。

## 测试

- `tests/test_explore_edge.py`：17/17 通过。
- 完整项目：182 项通过，2 项失败。
- 两项失败在 v1.2 原始项目中也能复现（v1.2 为 178 项通过、同样 2 项失败），与本次修改无关：
  - `tests/test_audit_regressions.py::test_evacuation_excludes_old_pruning`：测试 fixture 缺少 `known_state` 方法。
  - `tests/test_cut_dfs_final.py::test_cut_dfs_is_registered_and_constructible_with_short_evacuation`：测试断言期望旧的 `post_pruning_evacuation` 配置字符串。

## 修改文件

- 算法：`algorithms/explore_edge.py`
- 专项测试：`tests/test_explore_edge.py`
- 说明与复现实验配置：`README.md`、`README_CN.md`、`configs/README_CONFIG_CN.md`、`configs/experiments/explore_edge_random_low_32_seed2026.json`

`edge.py`、`cut_dfs.py`、`dfs.py`、`shortest_backtracking_dfs.py` 和仿真器均未修改。
