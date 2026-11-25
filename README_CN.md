# 未知环境无通信双智能体汇合仿真

基于二维四邻域栅格地图，研究两个智能体仅依靠各自的局部观测和私有探索记录，在无通信条件下实现汇合。

## 算法

| 配置名 | 算法 | 方向参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness` |
| `short_dfs` | DFS 结合已知地图 BFS 最短回溯 | `handedness` |
| `cut_dfs` | `short_dfs` + 严格封闭区域剪枝 + BFS 最短出口撤离 | `handedness` |
| `FBE-BT` | 前沿探索与轨迹衰减回溯（v2.0：目标保持与离散导航修复） | `meters_per_cell` (1.5) |
| `edge` | `cut_dfs` + 最近已知外围入口 BFS + 外围贴墙保底 | `handedness` |
| `explore_edge` | `edge` + 空旷区域直行 + 已探索区域边界跟随 | `handedness` |
| `away` | `explore_edge` + 每次局部探索决策统计前方/左侧/右侧三行的已探索 FREE 格数量；数量越少优先级越高，最低数量并列时沿用 ExploreEdge；BFS 回退/撤离与 Edge 外圈保底期间不检测 | `handedness` |
| `bfs` | 左右优先广度优先探索 | `handedness` |
| `greedy` | 贪心最近前沿搜索 | `handedness` |
| `info` | Information-gain-per-cost：按前沿格相邻未知格数量与已知地图路径距离的比值选择目标；无前沿时回退到最近未访问已知 FREE 格 | `handedness` |
| `lat` | Latency-aware frontier：通过有限宽度束搜索规划短前沿序列，降低候选前沿的预计首次到达时间 | `handedness`；可选 `lookahead`、`beam_width`、`candidate_limit` |
| `god` | 全知集中式 BFS 对照上界 | A/B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

方向型算法只配置 `handedness=left/right`。初始朝向不再由配置指定，而是分别使用 A/B 自身的算法种子，从上、右、下、左四个方向中等概率随机抽取；A 使用 `simulation.algorithm_seed`，B 使用该种子加 1。实际抽取的朝向会记录在实验元数据和结果目录中。结果组合仍使用大写手性后缀，例如 `edge_R__edge_L`。

## 运行

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/explore_edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/away_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/greedy_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/info_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/lat_L_vs_wait.json
python -m tools.batch_experiment_manager --config configs/batches/waiting_for_mom_frontier_comparison.json
python -m examples.run_experiment --config configs/experiments/away_random_medium_48_seed2026.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2028.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2026.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

单次实验配置位于 `configs/experiments/`，批量实验配置位于 `configs/batches/`。完整字段说明和统一算法说明见 [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md)；Edge 改名和外围保底规则见 [`docs/edge_refactor_validation.md`](docs/edge_refactor_validation.md)，CutDFS/Edge 回溯一致性修复记录见 [`docs/edge_backtracking_parity_correction.md`](docs/edge_backtracking_parity_correction.md)。

## 地图与 MovingAI 基准集

项目当前包含 51 张原始 MovingAI 512×512 地图（Maze 18 张、Random 21 张、Rooms 12 张），以及原有 9 张 32×32 至 64×64 的派生研究子图。原始地图通过 `map.source="movingai"`、`map.category` 和 `map.map_name` 直接选择。

- 单张原始地图示例：`configs/experiments/movingai_source_map_example.json`。
- 全部 51 张原始地图批次：`configs/batches/movingai_source_maps.json`。该常规批次会为每次仿真保存独立结果。
- 全地图轻量验证入口：`configs/batches/all_maps_verification.json`，从地图注册表读取全部 60 张 active 地图（51 张原始地图 + 9 张派生研究子图；不含 3 张 archived 参考地图），默认 60 组。只在内存中仿真，最终 CSV 和总体 JSON 写入 `results/verification/`，不生成逐步记录或单次实验目录。当前配置使用 ExploreEdge 右优先 A / 左优先 B。验证 CSV 与常规批量汇总 CSV 完全共用相同的 51 列表头、字段顺序和字段含义，只通过输出目录区分。批次名称和结果文件名根据算法、地图、种子、步数上限、实验组数、时间戳及参数指纹自动生成。
- 原有 `configs/batches/example_batch.json` 仍使用 9 张派生小地图，适合快速验证。

```bash
# 运行单张原始 MovingAI 地图
python -m examples.run_experiment --config configs/experiments/movingai_source_map_example.json

# 预览 51 张原始地图的批次，不会启动仿真
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only

# 预览全部 60 张 active 地图的轻量验证批次
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only

# 运行全部地图；仅在结束后写入 results/verification/ 中的最终 CSV + JSON
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

地图类别、文件名规律、MovingAI 符号映射、SHA-256 和来源说明见 [`maps/README_CN.md`](maps/README_CN.md)。

## 关键规则

- A/B 各自接收自己的五格局部观测并维护私有历史；两个智能体不交换位置、地图、轨迹、搜索栈、剪枝状态或行动计划。
- 环境对算法是未知的；`short_dfs`、`cut_dfs`、`edge`、`explore_edge` 和 `away` 中的 BFS 只使用对应智能体已确认的可通行格子。
- `cut_dfs` 使用累计已观测 FREE/墙壁围出的封闭区域进行围棋式零气剪枝；不根据轨迹成环单独剪枝。已剪枝的已知 FREE 格仍允许 BFS 通过。
- `edge` 原样继承 `cut_dfs` 的探索、剪枝与回溯。探索首次返回 `WAIT` 后，从私有已知 FREE 图外围进行洪水填充（墙和未知格可过水），生成外圈闭合巡游路线；BFS 前往最近路线格，再按指定手侧巡游。只使用自身观测，不依赖地图边界标记、真实地图或另一智能体。
- `explore_edge` 独立继承 `edge`。前方 FREE 且尚未属于此前已探索区域时，在无邻近墙壁的开阔区域保持直行；八邻域中任意已知墙壁均结束开阔区直行，地图边缘没有例外。前方遇到此前已知 FREE 区域时按指定手侧跟随该区域边界；失去前方和手侧接触时清除跟随状态。其他情况使用原左右优先顺序，不计算新增视野评分。保底阶段继承 `edge`。
- `away` v3.3 独立继承 `explore_edge`。每次正常局部探索决策统计当前朝向下的前方中心行，以及左、右各偏移一格的完整平行行中的历史已探索 FREE 格数量；左右侧行包含智能体身后的格子。合法前/左/右候选中，已探索 FREE 格数量较少的行优先；最低数量并列时，才将并列候选交给 `explore_edge` 原策略。初始直行和初始墙面校准也采用相同的数量比较。前往 DFS 分支点/全局前沿的 BFS 路线及剪枝撤离路线期间不执行 Away 检测，到达目标后立即恢复；死路继承 CutDFS 的已知地图 BFS 回退，墙角只从合法可行方向中选择；进入 Edge 外圈保底后停止检测并原样巡航。
- 左右手沿同一闭合外圈反向巡游；窄通道允许往返、同一格允许重复出现。汇合保证仍要求双方最终进入同一外圈。
- `god` 读取完整地图，仅作为全知条件下的对照上界，不属于未知环境无通信策略。

## 结果

新结果保存在 `results/experiments/<算法对>/<地图>/<实验名>/<run_id>/`。A/B 实际初始朝向仍记录在单次实验元数据和结果索引中，但不再单独建立朝向文件夹。批量 CSV 汇总位于 `results/batch_summaries/`。

全地图轻量验证的最终汇总位于 `results/verification/`；其仿真过程不创建 `results/experiments/` 单次结果目录、逐步日志、轨迹 CSV、场景文件或地图快照。常规批量实验仍按原规则保存每次单独运行；批次汇总名称和每组实验目录名称均由实际参数自动生成，不需要手动设置项目名称。

实验结果索引的跨进程锁、Windows 文件占用重试及索引恢复机制见 [`docs/batch_experiment_manager.md`](docs/batch_experiment_manager.md#result-index-concurrency-and-windows-file-locks)。

## Edge 长时间保底巡航专项优化（2026-11-22）

针对 Edge 在保底巡航时每次发现新 FREE 格都会重新执行完整外部洪水填充和外圈状态轨迹的问题，新增基于 NumPy/Numba 的等价快速路径：正常 CutDFS 私有 FREE 缓存已证明四连通时，直接取最小行列序的首个 FREE 格作为外圈遍历起点（它必然邻接 padded exterior），跳过每轮完整外部 Flood Fill；外圈状态轨迹由 Numba 编译循环执行，并复用带 generation stamp 的状态访问数组、输出缓冲区和位置首索引，避免反复清空大数组及创建大量 Python 元组/字典。`_edge_exterior` 改为惰性集合视图，仅在诊断或测试真正读取时才计算完整外部区域。非四连通的外部快照仍走原有精确连通分量与 Flood Fill 路径；未安装 Numba 时保留 Python 参考实现。

在 `random512-25-1.map`、A/B 起点 `(73,240)` / `(450,295)`、左右手相反、先执行一次真实 CutDFS 决策以初始化 Cut 缓存、随后强制进入 Edge 保底巡航的配对压力测试中，原版 2,689 轮耗时 26.411 秒，优化版 0.567 秒，约 **46.6 倍**；双方动作、位置、状态的 SHA-256 完全一致。ExploreEdge 同一压力测试由 26.627 秒降至 0.565 秒，约 **47.1 倍**，轨迹摘要同样完全一致。该测试专门隔离保底巡航，不应与正常完整算法的整体加速倍数混为一谈。新增 5 项测试；Edge/ExploreEdge 相关测试中 76 项通过，3 项既有失败已在本次基线包中复现，未由本次修改引入。全项目测试为 311 passed / 226 failed，失败用例名称集合与修改前基线完全相同（基线 306 passed）。

Numba 是运行时性能依赖，已加入 `requirements.txt`；更新环境后执行 `pip install -r requirements.txt`。首次调用会有一次 JIT 编译开销，后续调用复用编译缓存。详细记录见 [`docs/performance_optimization_edge_longrun.md`](docs/performance_optimization_edge_longrun.md)。

## 运行性能优化

已对 CutDFS、ExploreEdge、Away 和 summary-only Simulator 路径进行性能优化：增量维护私有地图缓存、避免仅因访问计数变化而重复洪水填充、对稀疏可见区域使用逐行区间连通性计算、使用行列索引统计 Away 三行数量，并在无历史/无 recorder/无回调的汇总模式下跳过未使用的逐步记录对象。方向优先级、路径选择、剪枝定义和汇合判定保持不变。

512×512 MovingAI 三张代表地图的 1000 步配对基准加速约 8.4×–10.4×；150 组 Edge/ExploreEdge/CutDFS/DFS/BFS 配对测试和 30 组 Away 配对测试的逐步行为完全一致。详细方法、边界和测试结果见 [`docs/performance_optimization.md`](docs/performance_optimization.md)。第一阶段另完成 Greedy/Info 大地图专项优化：在 `random512-25-1.map` 的 2000 轮基准中分别加速约 42.1×、107.6×，并通过配对轨迹一致性测试；详见 [`docs/performance_optimization_phase1.md`](docs/performance_optimization_phase1.md)。 2026-11-22 针对 `maze512-16-3.map` 上双 Info 的最坏情况进一步修复：增量维护未访问 Frontier，仅搜索每个信息增益类别的最近代表，并使用严格评分上界提前终止；相同起点和种子下完整 2n 仿真于 208,623 轮成功汇合，耗时约 21.91 秒。30 张随机地图逐步轨迹与修复前版本一致；详见 [`docs/info_worst_case_fix.md`](docs/info_worst_case_fix.md)。

2026-11-22 又完成 CutDFS 单算法专项优化：在 `random512-25-1.map` 的 2000 轮基准中加速约 7.52×，完整拓扑扫描次数减少约 93.4%；另在三张不同结构的 512×512 地图上取得约 3.41×–8.97× 加速。优化采用四邻域 UNKNOWN 连通性的局部安全绕行判定，剪枝集合和逐步轨迹与基线一致。该轮只修改 CutDFS；Edge / ExploreEdge 随后单独补强继承链，详见 [`docs/performance_optimization_cut.md`](docs/performance_optimization_cut.md)。
2026-11-22 Edge / ExploreEdge 继承链补强：Edge 在 CutDFS 完成探索后直接复用其私有 FREE 集合，利用局部观测模型的四连通性证明跳过冗余连通分量标记，并将外圈栅格构建改为一次坐标遍历；同时去除重复墙面判断。ExploreEdge 使用 Observation 引用管理单次决策缓存，避免重复清理及对象 id 复用风险。512×512、2000 轮正常探索配对基准中，原始项目到当前综合版 CutDFS / Edge / ExploreEdge 分别约加速 7.58× / 6.78× / 6.88×，Edge 与 CutDFS 处于同一量级，确认完整继承 Cut 高速方案。外圈首次构建微基准另提升约 4.13×，外圈序列完全一致。此前 2.63× / 2.54× 仅是强制从首轮进入保底巡航的隔离测试，不代表完整算法加速。详见 [`docs/performance_optimization_edge_inheritance.md`](docs/performance_optimization_edge_inheritance.md)。

## 2026-11-23 DFS 栈与 Cut 路径 BFS 深度优化

本轮针对 CutDFS、Edge、ExploreEdge 共享的 DFS 底层框架继续优化：

- DFS 栈仍以原有有序列表为准，新增位置到栈索引的 O(1) 辅助映射；常规栈顶检查和父节点回退不再扫描完整历史栈。
- CutDFS 在剪枝前完成的 pending 状态协调会按 observation step 标记，避免继承调用链对同一观测重复协调；没有 step 字段的兼容性测试对象仍走原安全路径。
- CutDFS 的最短路线仍然在地图版本变化时重新规划，避免因为跳过重规划而改变朝向相关的等长路径平局规则。优化的是 BFS 执行本身：仅用智能体私有已知 FREE 集建立动态栅格，增量写入新 FREE 格，并使用 Numba FIFO BFS 与复用数组缓冲区；邻居展开顺序与原始 L-F-R-B / R-F-L-B 完全相同。未安装 Numba 时保留纯 Python 原实现。

在 `maze512-16-3.map`、起点 `(199,370)` / `(467,69)`、右/左优先、种子 2026、20,000 轮 Summary 测试中：CutDFS 双体由 31.476 秒降至 5.368 秒（5.86 倍）；Edge 双体由 29.564 秒降至 5.622 秒（5.26 倍）。此 20,000 轮测试尚未进入 Edge 保底阶段，主要衡量继承的 DFS/Cut 路径搜索开销。

另在同一地图运行 Edge/Edge、最多 50,000 轮，实际于 48,747 轮成功汇合，用时 18.436 秒；其中 A 进入 Edge 保底巡航，B 仍在继承的 CutDFS 探索阶段。此结果是完整运行验证，不是与原版 50,000 轮的配对耗时对照。

行为验证：10,000 轮 CutDFS 和 Edge 配对轨迹 SHA-256 与优化前完全一致；80 组随机图最短路径与参考 BFS 完全一致。完整测试集优化前 226 failed / 311 passed，优化后 226 failed / 316 passed；226 个既有失败测试名称集合完全一致，没有新增失败。

详细说明见 [`performance_optimization_dfs_stack_routes.md`](docs/performance_optimization_dfs_stack_routes.md)。

## 2026-11-23 分批优化：第一批基础环境与测试体系

第一批只处理基础设施，不改变 DFS/CutDFS/Edge/ExploreEdge 的算法决策。Edge 与 CutDFS 的 NumPy、SciPy、Numba 导入已彼此独立，避免 SciPy 缺失时连带关闭 NumPy/Numba 加速；新增 `pytest.ini`，使 `pytest` 能同时收集 `tests/` 和 `maps/tests/`；新增 SciPy 缺失场景的独立子进程回归测试。SciPy 仍为可选依赖。Away 已确认为废案，本批未修改其代码或配置。

验证：543 项测试成功收集；依赖隔离与 Edge/CutDFS/地图专项组合 27 项通过；核心回归组合 111 项通过、1 项旧轨迹断言暂时排除。第一批完成时的完整测试集为 317 passed / 226 failed，失败主要集中在旧测试使用已移除的构造参数、旧 Edge 字段、旧 CellState 值及旧算法语义；详见 [`docs/optimization_batch1_p0.md`](docs/optimization_batch1_p0.md)。这些失败不会通过篡改算法规则来消除，后续逐项清理测试契约。

## 2026-11-23 分批优化：第二批 Edge 外圈状态维护

本批只优化 Edge 保底外圈及其 ExploreEdge 继承路径，Away 已作为废案排除，没有修改 `away.py`，也没有增加 Away 专属机制。

- **朝向感知的外圈重新接入**：除原有 `位置 -> 首次索引` 外，新增 `(位置, 入射朝向) -> 外圈索引`。当同一坐标在有向外圈中多次出现时，重新接入优先选择与当前入射朝向一致的状态。正常巡航仍使用 O(1) 游标，不在每一步额外执行状态映射查询。
- **Numba 状态数组改为栅格局部坐标**：状态和 generation 数组按 FREE 栅格尺寸索引，不再按绝对地图坐标分配；因此支持负坐标，并避免坐标原点较大时扩大 scratch 数组。外部序列和索引仍返回绝对坐标。
- **状态缓冲区按需扩容**：初始按 `|FREE|` 分配，只有实际轨迹超过容量时才几何扩容，最大仍不超过理论 `4|FREE|` 状态上界。相比原先一开始就分配 `4|FREE|`，降低了状态缓冲区峰值容量。
- **FREE 栅格几何扩容**：越界时按受影响轴几何扩容，避免每新增一个边界格都精确重分配和复制；栅格尺寸或原点变化仍走完整外圈重建。
- **局部后继比较与后缀重追踪**：新增 FREE 格后，只检查其旧 FREE 四邻居上实际出现在原轨迹中的 `(位置, 朝向)` 状态，比较更新前后的优先级后继。若后继均未变化，直接复用旧轨迹；若有变化，找到最早受影响状态，只保留不变前缀并重追踪后缀。若规范起点变化、栅格扩容、FREE 连通性无法证明、FREE 被移除或缺少快速路径元数据，则保留完整重建作为安全后备。

验证结果：Edge/ExploreEdge 定向测试 89 项通过，3 项旧接口/旧轨迹测试在原始基线包中也会失败，故单独排除；150 组随机地图配对轨迹零差异；80 张生成连通图、左右手各 5 次连续 FREE 增量，共 800 次对照更新，与完整重建的外圈位置序列及两类索引零差异。`maze512-16-3.map`、起点 `(199,370)` / `(467,69)`、右/左、种子 2026 的 30,000 轮对照，动作/位置/状态 SHA-256 完全一致。

50,000 轮大地图诊断中，仿真于第 48,747 轮以 `success_adjacent` 汇合；状态缓冲区容量从基线 335,800 降至 83,950（减少 75%）；A 执行 12,871 次后缀更新，避免重复执行 288,287,248 次后继选择检查。该计数反映算法工作量减少；多次运行的墙钟时间波动较大，因此本批不宣称固定的整体加速倍数。

完整测试集为 330 passed / 226 failed；226 个失败用例名称集合与原始上传基线完全一致（基线 316 passed），没有新增失败。详细实现、边界条件和测试记录见 [`docs/optimization_batch2_edge.md`](docs/optimization_batch2_edge.md)。

## 2026-11-23 第三批优化：CutDFS 路径缓存失效条件

本批将智能体私有地图版本拆分为 `known_map_version` 和 `known_free_version`。封闭区域识别仍使用完整地图版本；CutDFS 的已知 FREE 图 BFS 路径缓存改用 `known_free_version`。因此，仅新增 OBSTACLE、而已知 FREE 图没有变化时，不再仅因地图版本变化而重复规划；新增 FREE 仍会使路径缓存失效。旧版 `AgentObservation` 调用未提供新字段时，自动回退到原 `known_map_version`，保持兼容。

同时缓存固定朝向下的 Numba BFS 邻居偏移数组，避免每次重规划重新分配两个 NumPy 数组。DFS 分支顺序、BFS 邻居优先级、剪枝和撤离目标规则均未改变。新增 `path_replan_skips_obstacle_only` 诊断指标。

验证结果：CutDFS/Agent 专项 25 项测试通过；512×512 `maze512-16-3.map`、固定起点和 15,000 轮的逐步记录 SHA-256 与第一批基线完全一致；30 组随机地图的逐步记录摘要也完全一致，其中本批跳过 1 次仅由障碍物发现触发的路径重规划。该样本较小，不据此宣称普遍加速。全项目测试由基线 330 通过/226 失败变为 337 通过/226 失败，226 个失败测试 ID 完全相同。详见 [`docs/optimization_batch3_cut_route_cache.md`](docs/optimization_batch3_cut_route_cache.md)。

## 2026-11-23 第四批优化：仿真与地图数据复用

本批针对多地图、多种子批量实验中的重复地图读取、连通分量扫描、地图指纹计算和 Simulator 初始化开销。`MapRegistry` 新增最多缓存 4 张地图的 LRU 缓存，按文件设备号、inode、大小、mtime 和 ctime 判断缓存有效性；校验哈希在首次加载和文件签名变化后执行。默认 `load()` 仍返回独立可写地图，批量验证流程显式使用 `load(copy=False)` 取得 bytes-backed 不可变地图。

`GridMap` 为不可变地图缓存紧凑的 int32 连通分量标签栅格及 BFS 顺序的扁平 cell index 数组，并缓存规范化 SHA-256。`sample_start_positions()` 只对选中的索引转换坐标，保持原有组件顺序、组件内 BFS 顺序和 NumPy 随机数调用，因此固定种子起点不变。`are_connected()` 只在不可变地图上使用缓存标签；可变地图继续走实时 BFS。Simulator 对可变输入只制作一次 bytes-backed 静态快照；对 Registry 不可变地图共享栅格和组件缓存，同时复制元数据字典。没有修改 Agent 的历史轨迹和 Snapshot 语义，因为这些数据仍可能被算法记忆和剪枝逻辑读取。

在 `maze512-16-3.map` 的重复同图微基准中，暖缓存后的 12 次地图加载由 42.0 ms 降至 0.7 ms；12 次同连通区域起点采样由 4.970 s 降至 0.9 ms；5 次 Simulator 初始化由 3.586 s 降至 1.2 ms。这些是同图重复初始化微基准，不代表完整探索算法的整体加速。冷启动连通分量构建时间与基线接近，主要收益来自避免后续实验重复执行完整扫描。

验证：60 张 active registry 地图均通过哈希与尺寸检查；`maze512-16-3.map` 上 20 个随机种子的起点组合与旧实现完全一致；新增 8 项地图缓存专项测试；地图、Simulator、场景和批量验证定向测试 53 项通过，另有 1 项已在此前基线中存在的批量名称断言失败。完整测试集 344 passed / 226 failed；226 个失败测试 ID 与第一批基线完全相同，没有新增失败。Away 作为废案，本批未修改其代码或配置。详见 [`docs/optimization_batch4_simulation_map_cache.md`](docs/optimization_batch4_simulation_map_cache.md)。


## 2026-11-23 第五批优化：历史记录内存与实验结果 I/O

本批只优化仿真记录和批量结果索引，不改变算法决策、移动解析、汇合判定或记录数据的字段内容。`retain_history=True` 的默认完整历史模式保持原样；`retain_history=False` 的 Summary/流式模式改用 `PackedTrajectory` 保存坐标，并在频繁重复访问的格子上将访问次数事件迁移到 `PackedVisitEvents`。已知格数量和已访问格数量不再按每个仿真步保存字典项，而是通过 `StepCountIndex` 只记录计数变化点，历史 Observation Snapshot 仍能按指定 step 返回当时的数据。

`SimulationRecorder` 现在按 `flush_every_steps` 批量写入 JSONL 和 CSV，结束或中断时都会刷新不足一批的尾部记录。逐步记录 schema、CSV 字段和记录顺序不变。`SimulationRunManager.defer_index_updates()` 则允许批量实验暂缓每次运行开始/结束时的完整索引重写；每次运行的 metadata、steps、summary 仍即时写入，批次结束时从 metadata 一次性重建 JSON/CSV 索引。若进程被强制中断，pending 标记会让下一次索引查询先恢复索引。普通单次运行仍沿用即时索引更新。

性能微基准：30,000 步 summary-only 等待测试的 tracemalloc 保留内存由 6,867,050 B 降至 1,185,002 B（约减少 82.7%）；30,000 步双格往返测试由 9,480,440 B 降至 1,161,912 B（约减少 87.7%）。80 次合成运行的索引更新，普通逐次 upsert 三次中位数为 1.015 s，批次延迟重建为 0.294 s，约 3.45 倍。5,000 步 Recorder 测试三次中位数由 0.551 s 降至 0.462 s；更重要的是，确定性记录对照中 `steps.jsonl` 和 `trajectory.csv` 的 SHA-256 均完全一致。以上为本机微基准，不代表所有地图和磁盘环境下的固定加速倍数。

新增历史压缩、快照一致性、Recorder 缓冲、索引延迟与中断恢复测试。全项目测试为 357 passed / 226 failed；226 个失败测试 ID 与第一批基线完全一致，没有新增失败。Away 作为废案，本批未修改。详见 [`docs/optimization_batch5_history_and_result_io.md`](docs/optimization_batch5_history_and_result_io.md)。

## 2026-11-23 第六批：最终整合与综合回归

第六批完成前五批代码的整合和测试契约清理。Away 继续作为废案排除，`algorithms/away.py` 与第五批逐字节一致。本批唯一运行时算法改动位于 `algorithms/edge.py`：Edge 的 Numba 外圈状态缓冲区不再按 `|FREE|` 预分配，而是先按栅格周长估计 `2*(height+width)` 分配；复杂迷宫外圈超过估计时继续几何扩容，理论上限仍为 `4|FREE|`。状态转移和巡航轨迹规则没有改变。

在全 FREE 合成栅格上预热 Numba 后测试第二次外圈提取：512、1024、2048 尺寸的状态缓冲区容量分别为 2048、4096、8192，而旧方案分别按 262,144、1,048,576、4,194,304 个状态申请；请求的状态缓冲区容量分别减少约 99.22%、99.61%、99.80%。2048 地图的状态数组仅 98,304 B，外圈轨迹为 8,189 个状态。需要说明：外圈访问标记及索引 scratch 数组仍占约 `40*H*W` 字节；2048 合成栅格这部分约 160 MiB，实测进程峰值 RSS 约 340.8 MiB。因此本批只声称状态缓冲区申请量显著下降，不声称总进程 RSS 同比例下降。另用 40×40 蛇形树验证周长估计不足时的几何扩容，Numba 与 Python 参考外圈完全一致。

本批将此前 226 个基线失败测试逐项对齐到当前 API 和正式语义，没有通过跳过测试或修改算法行为来制造全绿：DFS 家族测试改用既有 heading seed helper；旧 Edge 候选图测试改为当前有向 `(位置, 朝向)` 外圈轨迹测试；旧 `BOUNDARY` 序列化兼容测试改为验证其归一化为 OBSTACLE；无法从仓库复现的旧上传轨迹断言改为确定性 80 步仿真合法移动测试；CutDFS 测试明确区分物理 UNKNOWN/FREE 状态与 PRUNED 探索标签，并验证已知 FREE 的 PRUNED 格仍可作为 BFS 通行格；另外修正了与当前配置、版本和算法对不一致的旧断言。

最终验收：`pytest -q` 为 **586 passed、0 failed、1 warning**；唯一 warning 来自测试主动模拟结果索引文件被占用，验证运行不中断且索引可恢复。`compileall` 通过。与原始上传基线对照的 150 组随机地图实验（Edge、ExploreEdge、CutDFS、DFS、BFS 各 30 个种子）中，逐步记录 SHA-256、状态、步数和双方统计全部一致；优化版增加的性能/缓存诊断字段会使部分配置元数据哈希不同，但不影响移动轨迹。

512×512 `maze512-16-3.map` 长跑诊断：20,000 轮时 Edge 与 CutDFS 均超时，分别耗时 8.616 s 和 9.431 s，Edge 尚未进入保底；50,000 轮上限下 Edge/Edge 于 48,747 轮成功汇合，耗时 25.289 s，其中 A 进入 Edge 保底、B 仍在 CutDFS 探索；CutDFS/CutDFS 达到 50,000 轮仍未汇合，耗时 15.105 s。这些是单次诊断而非严格整体加速倍数对照，说明 Edge 保底额外开销仍然存在，不能将其误报为与 CutDFS 等速。

详细测试分类、2048 合成栅格内存数据和剩余限制见 [`docs/optimization_batch6_final_integration.md`](docs/optimization_batch6_final_integration.md)。

六批优化的范围、最终验收和剩余限制汇总见 [`docs/optimization_all_batches_summary.md`](docs/optimization_all_batches_summary.md)。
