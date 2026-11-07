# 冗余文件与代码清理建议

本次只审查并列出建议，没有删除任何项目源码、配置或实验记录。

## 1. 可以安全清理的本地生成文件

这些文件不是项目逻辑，删除后可重新生成：

| 路径/类型 | 用途 | 建议 |
|---|---|---|
| `.idea/` | PyCharm 本地工程状态、工作区和 shelf | 可从共享代码包中删除；保留个人 IDE 配置时可留在本机 |
| `.pytest_cache/` | pytest 测试缓存 | 可删除 |
| `__pycache__/` | Python 字节码缓存 | 可删除 |
| `*.pyc`、`*.pyo` | Python 编译文件 | 可删除 |
| `.mypy_cache/`、`.ruff_cache/` | 静态检查缓存 | 可删除 |
| `*.log`、`*.tmp` | 临时日志和临时文件 | 确认不含实验记录后可删除 |
| `.DS_Store`、`Thumbs.db` | 操作系统目录缩略信息 | 可删除 |

这些项目已在 `.gitignore` 中忽略；本次最终源码包也不包含 IDE、字节码和 pytest 缓存。

## 2. 不建议删除的项目文件

| 文件/目录 | 原因 |
|---|---|
| `algorithms/dfs.py` | 原始左右优先 DFS 基准，必须保留用于公平消融和对照 |
| `algorithms/directional_search.py` | BFS、DFS、前沿算法共享方向顺序、已知地图路径和前沿判断函数 |
| `algorithms/base_algorithm.py` | 统一策略接口 |
| `algorithms/greedy_frontier.py`、`algorithms/shortest_backtracking_dfs.py`、`algorithms/cut_dfs.py` | 三项前沿/最短回溯/封闭区域剪枝算法实现 |
| `simulation/` | 智能体私有观测、同步动作、汇合判定和记录核心 |
| `experiments/` | 配置验证、场景复用和结果索引 |
| `tests/` | 防止算法、配置和仿真回归；不属于可随意删除的临时文件 |
| `configs/scenarios/` | 保存地图指纹与 A/B 起点；跨算法比较时用于复用相同初始条件 |
| `configs/scenarios/scenario_index.json/csv` | 场景检索索引；可重建，但不应无故删除 |
| `configs/batches/`、`configs/experiments/` | 可复现实验计划和示例配置 |
| `docs/` | 模型假设、算法、架构、实验管理和历史记录说明 |
| `algorithms/god_bfs.py` | 全知 oracle 对照算法，与普通未知环境策略承担不同实验角色 |

## 3. 可考虑的代码简化点

以下属于可选重构，不是当前必须删除的冗余：

1. **`local_frontier_candidates()`**：当前实现只是 `list(candidates)`，不执行筛选或排序。BFS 和原始 DFS 已经在调用前完成过滤，因此可将调用改为直接使用 `candidates`，再删除该函数及两个导入。当前保留它不会影响结果，但确实增加了一层无实际操作的包装。
2. **`known_map_shortest_path()`**：目前生产算法没有直接调用它，主要由方向搜索测试验证；但它是一个清晰的通用接口，若后续模块需要一次性获取完整路径可继续复用。除非确认没有外部调用，否则不建议删除。
3. **`known_map_distance_field()` 与 `known_map_bfs_tree()`**：两者都使用 BFS，但用途不同。前者构建到单一目标的距离场并可提前停止；后者为多个候选目标建立父节点树和访问顺序。它们不是简单重复代码，不建议仅因都使用 BFS 就合并或删除。
4. **DFS/BFS 初始直行和墙壁接触逻辑**：两类算法存在相似代码，但初始阶段状态与队列/栈更新方式不同。可以抽取公共小函数，但应先增加回归测试，不建议直接删改。

## 4. 文档与配置清理建议

- `MIGRATION_CN.md` 是 Maps v1.1 的迁移说明。如果地图迁移已完成且不会再回滚，可移入历史归档；若仍需对照旧地图版本，应保留。
- `docs/god_bfs_oracle.md` 不是普通 DFS/BFS 的重复说明，它解释了全知信息基准的特殊假设，应保留。
- `configs/README_CONFIG_CN.md` 是参数速查，根目录 `README_CN.md` 只做项目入口介绍，两者用途不同。
- `configs/scenarios/` 中按地图和种子保存的 JSON 文件看似数量较多，但它们代表不同初始条件，不是可随意合并的重复配置。

## 5. 批量配置标签核对（已修正）

原 `configs/batches/example_batch.json` 的批次名和算法对名称与实际配置不一致。当前已修正为：

- `batch_name`: `dfs_L_vs_dfs_L_9maps_10seeds`；
- 算法对名称：`dfs_L_vs_dfs_L`；
- A/B 均保持 `dfs` + `handedness=left`，未改变原实验策略；
- 保留 9 张地图和 10 组种子（2026–2035）。

本次只修正描述性标签，没有将 B 静默替换为 `wait` 或其他策略。

## 6. 运行期诊断记录（已修正）

`Simulator` 在结束时会将最终策略配置写入 `algorithm_a_runtime_config` / `algorithm_b_runtime_config`。`cut_dfs` 的剪枝格数和事件数也会写入批量 CSV。静态 `algorithm_a_config` 仍保留启动配置，避免运行期计数改变实验条件指纹。

## 7. 当前可选的代码简化点

1. **`local_frontier_candidates()`**：当前实现只是 `list(candidates)`，不执行筛选或排序。BFS 和原始 DFS 已经在调用前完成过滤，因此可将调用改为直接使用 `candidates`，再删除该函数及两个导入。当前保留它不会影响结果，但确实增加了一层无实际操作的包装。
2. **`known_map_shortest_path()`**：目前生产算法没有直接调用它，主要由方向搜索测试验证；但它是一个清晰的通用接口，若后续模块需要一次性获取完整路径可继续复用。除非确认没有外部调用，否则不建议删除。
3. **`known_map_distance_field()` 与 `known_map_bfs_tree()`**：两者都使用 BFS，但用途不同。前者构建到单一目标的距离场并可提前停止；后者为多个候选目标建立父节点树和访问顺序。它们不是简单重复代码，不建议仅因都使用 BFS 就合并或删除。
4. **DFS/BFS 初始直行和墙壁接触逻辑**：两类算法存在相似代码，但初始阶段状态与队列/栈更新方式不同。可以抽取公共小函数，但应先增加回归测试，不建议直接删改。
5. **`algorithms/names.py`**：集中维护短名称与旧名称别名，供配置、metadata、结果目录和批量汇总共用，不建议在各模块复制同一映射表。

## 结论

当前没有发现应立即删除的核心算法或仿真模块。建议只清理 IDE 状态、测试缓存和 Python 字节码。`local_frontier_candidates()` 是最明确的轻量简化候选；其他代码建议先保留，避免影响基准算法和实验可复现性。
