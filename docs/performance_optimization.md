# 算法与仿真运行性能优化记录

日期：2026-11-19

## 1. 优化目标与边界

本次优化针对 MovingAI 512×512 地图上的 Python 运行耗时，目标是在不改变策略决策、移动结果、汇合判定和常规结果保存行为的前提下，减少重复扫描、排序、区域重建和无用记录对象。

没有改变算法的方向优先级、候选目标排序、DFS/BFS 路径规则、剪枝定义、撤离规则、Edge 外圈巡航规则、Away 三行比较规则或汇合判定。没有增加第三方依赖，也没有修改实验配置字段。

## 2. 代码优化

### 2.1 CutDFS：增量维护私有地图集合

`CutDFS` 在策略内部维护以下缓存：

- 已观测位置集合及其按行索引；
- 已知 FREE 位置集合；
- 已知但尚未访问、尚未剪枝的 FREE 候选集合；
- 已观测区域的边界框。

首次决策时从当前私有观测建立缓存。之后只处理当前五格局部观测中的新信息，并从未访问候选中移除当前已访问格及新剪枝格。该更新依赖项目既定的静态地图、私有地图单调增长和逐步移动模型。

这避免了每次剪枝检查都重新遍历、排序完整 `known_cells`，也避免重复构造完整 `visited_cells` 集合。剪枝后的最短出口规划直接读取同一份已知 FREE 缓存。

### 2.2 CutDFS：减少冗余洪水填充

逻辑上的 `prune_checks` 仍按原有 `(visited_cell_count, known_map_version)` 变化计数；但只有累计已知地图版本变化，或剪枝集合变化后，才重新执行完整区域连通性计算。

原因是：在静态地图中，如果已知地图和剪枝集合都没有变化，单纯增加访问记录只会让已知 FREE 未访问候选集合缩小，不会新增可捕获区域。此前已经满足捕获条件的 FREE 格会在上一次检查中被加入剪枝集合，因此仅由访问数量变化触发的重复洪水填充不会产生新的剪枝决策。

新增 `prune_full_scans` 诊断计数，用于区分逻辑检查次数和实际完整区域扫描次数。`prune_checks` 保留原有计数含义。`last_zero_liberty_component_count` 表示最近一次实际完整扫描的组件数，而不是每一次逻辑检查的组件数。

### 2.3 CutDFS：按可见区域密度选择等价的连通性实现

区域补集的四邻域连通性计算保留相同的 padded-exterior 定义：

- 可见 FREE 和 OBSTACLE 都阻断外部洪水；
- UNKNOWN 仍允许外部洪水通过；
- 只有不能与 padded exterior 连通的 UNKNOWN 区域才会被捕获。

对稀疏可见区域，使用逐行 UNKNOWN 连续区间和相邻行区间重叠关系构建连通分量；对较密集区域，使用原有 byte-mask 洪水填充。两条路径都使用四邻域连通规则，并保留相同的捕获集合语义。

### 2.4 ExploreEdge：增量更新此前已探索区域

此前每次决策结束时都遍历并重建完整的已知 FREE 区域。现在首次决策仍建立完整快照，后续只把当前五格局部观测中的 FREE 格加入此前已探索集合。

由于地图静态且已知信息单调增长，这与逐步重建完整快照等价。局部决策期间仍然使用“当前观测之前”的区域快照，不会把刚刚看到的格子提前算作旧区域。

同时，候选方向只对少数相邻候选格进行 O(1) 探索区域成员查询，不再为每次决策复制整个探索区域集合。

### 2.5 Away：行列索引

Away 将此前已探索 FREE 格按行和列建立索引。前方射线只查询当前行/列，左右侧完整平行行只查询相邻行/列；侧行仍包含智能体身后的历史格。新观察到的 FREE 格增量写入索引。

四种朝向的坐标映射、前方射线范围、左右完整侧行范围、并列处理以及 BFS 路线期间的检测豁免均保持不变。

### 2.6 Simulator：汇总模式不创建逐步记录对象

当且仅当 `retain_history=False`、没有 recorder、也没有 `on_step` 回调时，`Simulator.run()` 使用 summary-only 快速路径，不为每一步构造未被使用的 `StepRecord`。

双方决策快照、动作收集顺序、联合移动解析、观测更新、统计计数、汇合检测和终止条件仍然执行。公开的 `Simulator.step()` 仍始终返回 `StepRecord`；启用历史、recorder 或回调时仍使用原有逐步记录路径。因此常规实验记录机制不变，全地图轻量验证入口可以直接受益。

## 3. 行为一致性验证

以优化前的项目压缩包作为对照：

- Edge、ExploreEdge、CutDFS、DFS、BFS：30 个随机地图种子 × 5 种策略，共 150 组配对仿真；逐步记录、状态、步数和双方统计完全一致。
- Away：30 组配对仿真；逐步记录、状态、步数和双方统计完全一致。
- summary-only 模式与完整记录模式的终态、步数、距离及双方统计一致；summary-only 模式不保留逐步 `StepRecord`。
- 区域剪枝随机参考测试覆盖 250 组小型随机状态，区间连通性结果与坐标洪水填充参考实现一致。

### 3.1 512×512 MovingAI 性能对照

固定相同地图、起点种子 2026、ExploreEdge 右优先/左优先、1000 步上限；计时仅覆盖 `Simulator.run()`，不包括地图加载和场景初始化。

| 地图 | 优化前 | 优化后 | 加速倍数 | 两组步数/状态 |
|---|---:|---:|---:|---|
| `maze512-1-0` | 2.918 s | 0.346 s | 8.43× | 1000 / timeout |
| `random512-10-0` | 8.543 s | 0.819 s | 10.43× | 1000 / timeout |
| `64room_000` | 12.907 s | 1.295 s | 9.97× | 1000 / timeout |

这些是固定 1000 步的性能对照，不代表已经完成这三张地图的完整 `2n` 实验，也不代表 60 张地图的全量验证已经运行。

## 4. 自动化测试

新增两项性能回归测试：

1. 访问数量变化但地图版本不变时，不重复执行完整洪水填充，同时保留逻辑 `prune_checks` 计数。
2. summary-only 仿真与完整记录仿真的结果一致，且不保留逐步记录。

完整测试套件对比：优化前为 226 failed、279 passed；优化后为 225 failed、282 passed。没有新增失败项，原有 `tests/test_edge.py::test_cut_scans_once` 失败已被修复。当前仍有 225 项历史失败，与本次性能优化无关。

## 5. 使用与兼容性

- 不需要修改任何 JSON 配置。
- 基础优化仍使用 NumPy；Edge 长时间外圈状态轨迹的 JIT 加速需要 `numba>=0.61`（已加入 `requirements.txt`）。未安装 Numba 时保留 Python 正确性后备路径，但大地图保底巡航速度会明显下降。
- 常规单次实验和常规批量实验仍保留原有逐步结果文件。
- `results/verification/` 的 summary-only 入口无需额外参数即可使用 Simulator 快速路径。
- 本次优化针对项目的静态地图和五格局部观测模型；不将增量缓存扩展到动态障碍环境。

## 6. 2026-11-22 第一阶段：Greedy 与 Info 大地图专项优化

第一阶段仅修改 `directional_search.py`、`greedy_frontier.py` 和 `info_frontier.py`，新增私有地图增量索引、目标终止 BFS、Info 分层评分与严格上界提前终止。未修改 Cut、Edge、ExploreEdge，也未修改实验配置和汇合规则。

在 `random512-25-1.map`（512×512，195,352 个 FREE 格）、固定起点 `(73,240)` / `(450,295)`、左/右优先、2,000 轮 Summary 模式对照中，Greedy 从 4.4754 s 降至 0.1064 s（42.1×），Info 从 13.8598 s 降至 0.1288 s（107.6×）。在同一地图的完整 `2n=390,704` 步数上限试验中，Greedy 于 6,552 步、0.361 s 成功汇合；Info 于 89,092 步、9.168 s 成功汇合。

512×512 两算法各自的 2,000 轮逐步轨迹摘要与原版完全一致；20 张随机地图 × 两种算法共 40 组双智能体轨迹配对全部一致。另新增 300 组 Info 目标参考比较、300 组 Greedy 目标参考比较、200 组路径比较及增量索引一致性测试。

详细实现、测试边界和性能剖析见 [`performance_optimization_phase1.md`](performance_optimization_phase1.md)。第二阶段 Cut、Edge、ExploreEdge 尚未修改。


## 2026-11-22 CutDFS focused optimization addendum

CutDFS received a separate follow-up pass after Phase 1. The safe local UNKNOWN-ring detour test replaces the insufficient visible-graph-cycle shortcut; new visible cells are checked sequentially. Incremental enclosed-region row caches, delta FREE-fringe checks, local evacuation boundary candidates, and target-directed backtracking reduce repeated work. On `random512-25-1.map`, 2,000 rounds improved from 3.0091 s to 0.4000 s (7.52x), while full topology scans fell from 3,712 to 245. Four large-map trace comparisons and 50 random-map paired cases matched the Phase 1 CutDFS behavior. Edge and ExploreEdge were not modified in this focused pass. Full details: [`performance_optimization_cut.md`](performance_optimization_cut.md).
