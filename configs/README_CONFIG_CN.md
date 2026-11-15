# 实验配置说明

所有配置均使用 JSON。单次实验配置描述一组 A/B 算法、地图、起点和仿真参数；批量配置通过组合地图、算法对和随机种子，生成多组单次实验。

## 1. 配置类型与运行命令

| 配置类型 | 目录 | 用途 |
|---|---|---|
| 单次实验 | `configs/experiments/` | 指定一组完整实验条件 |
| 批量实验 | `configs/batches/` | 展开地图 × 算法对 × 种子组合 |
| 场景记录 | `configs/scenarios/` | 保存地图指纹及 A/B 起点，供不同算法复用 |

```bash
# 运行单次实验
python -m examples.run_experiment --config configs/experiments/default_experiment.json

# 只预览批量实验组合，不运行实验
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# 运行批量实验
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

## 2. 单次实验配置

必需字段为 `experiment_name`、`map`、`scenario`、`algorithms` 和 `simulation`。`visualization`、`recording`、`output` 可以省略，省略时使用程序默认值。

```json
{
  "experiment_name": "short_dfs_LR",
  "map": {
    "source": "movingai",
    "category": "maze",
    "map_name": "maze_corridor1_32.map"
  },
  "scenario": {
    "start_seed": 2026,
    "require_distinct_starts": true,
    "require_same_component": true,
    "connectivity": 4,
    "agent_a_start": null,
    "agent_b_start": null
  },
  "algorithms": {
    "agent_a": {"name": "short_dfs", "handedness": "left", "initial_heading": "up"},
    "agent_b": {"name": "short_dfs", "handedness": "right", "initial_heading": "down"}
  },
  "simulation": {"max_steps": "2n", "algorithm_seed": 2026},
  "visualization": {"mode": "headless", "interval_ms": 180},
  "recording": {"flush_every_steps": 256},
  "output": {"root_dir": "results/experiments"}
}
```

### 2.1 `map`

| `map.source` | 必填字段 | 说明 |
|---|---|---|
| `movingai` | `map_name`；建议填写 `category` | 从 `maps/benchmarks/movingai/<category>/` 加载地图 |
| `simple_test` | `category`、`map_name` | 从 `maps/benchmarks/simple_test_maps/maps/<category>/` 加载测试地图 |
| `generated` | `width`、`height`、`obstacle_ratio` | 根据参数生成地图 |

生成地图还可设置 `name`、`seed`、`ensure_connected`、`connectivity`、`min_free_cells` 和 `max_attempts`。`obstacle_ratio` 的范围为 `[0, 1)`；当前实验模型使用四邻域，`connectivity` 应为 `4`。固定地图生成 `seed` 可以复现地图。

### 2.2 `scenario`

| 字段 | 说明 |
|---|---|
| `start_seed` | A/B 起点采样种子；整数可复现，`null` 表示每次重新采样 |
| `require_distinct_starts` | 是否要求两个智能体的起点不同 |
| `require_same_component` | 是否要求两个起点位于同一四连通可通行分量 |
| `connectivity` | 当前模型固定使用 `4` |
| `agent_a_start`、`agent_b_start` | 手动指定坐标 `[x, y]`；必须同时填写或同时为 `null` |

比较不同算法时，应复用同一地图和相同 `start_seed`，或直接固定 A/B 起点坐标，以保证实验条件一致。

### 2.3 `algorithms`

A、B 分别创建独立的算法实例。`name` 使用下表中的算法名称；方向型算法可分别设置 `handedness` 和 `initial_heading`。

| 算法名称 | 核心思路 | 主要搜索与决策机制 | 配置参数及限制 |
|---|---|---|---|
| `dfs` | 原始左右优先深度优先搜索 | 在自身已知地图中优先进入未访问邻格；左优先按 L-F-R、右优先按 R-F-L 选择分支；无新分支时沿 DFS 父节点回退 | `handedness`、`initial_heading` |
| `short_dfs` | 最短回溯左右优先 DFS | 保留 DFS 分支顺序；回溯时先寻找 DFS 栈内待探索分支，否则寻找已知地图中的前沿节点，并用 BFS 规划已知可通行图上的最短路径 | `handedness`、`initial_heading` |
| `cut_dfs` | 最短回溯 DFS + 围棋式零气剪枝 | 基于累计可见 FREE/墙壁进行单次外部洪水填充，捕获封闭未知区域及无外部未知邻居的未访问 FREE 格；无独立轨迹成环判断；剪枝后按原回溯策略撤离，已知 FREE 剪枝格仍可作为 BFS 通路 | `handedness`、`initial_heading` |
| `edge` | `cut_dfs` 原样继承 + 外圈巡游保底 | 探索返回 WAIT 后，从已知 FREE 图外部进行洪水填充（墙和未知格可过水），构建闭合外圈路线；BFS 前往最近路线格，按左右手反向巡游；不读取边界标记、真实地图或对方信息 | `handedness`、`initial_heading` |
| `explore_edge` | 探索增强型 Edge（v2.2） | 独立继承 `edge`，保留其剪枝、BFS 回溯、外围入口最短路径和外围贴墙保底。局部探索只增加两项规则：八邻域无已知墙壁、前方格已知 FREE 且不属于此前已探索区域时保持当前朝向直行；前方遇到此前已探索区域时，沿累计已知 FREE 区域的空间边界、按指定手侧行走，而不是沿实际移动轨迹行走。边界跟随状态在失去前方及手侧接触时清除；不使用新增视野数量评分，地图边缘与普通墙壁完全一致；其他候选选择恢复原有左右优先顺序 | `handedness`、`initial_heading` |
| `away` | `explore_edge` + 正面障碍触发的较少探索侧转向 | 完整继承探索、剪枝、回溯、撤离和外圈保底；只有前方格确认为 OBSTACLE 时才比较两侧私有已观测 FREE 格数量，沿分界线两侧数量较少的一侧转向；数量相同时调用原 ExploreEdge/Edge 默认转向；侧面、背面和对角墙不触发 Away 判断，也不保持局部墙手侧；没有正面障碍时保留 ExploreEdge 的已探索区域边界规则，并在前方存在合法新分支时优先直行；偏好转向不可用时改走另一合法切向，两个切向均不可用则保留父类候选或 CutDFS 回溯；进入 edge 保底后不再进行半平面判断，完整沿用原 Edge 外圈巡航 | `handedness`（平局与保底默认手侧）、`initial_heading`；无额外必填参数 |
| `bfs` | 左右优先广度优先探索 | 使用 BFS 队列管理已发现节点，按左右偏好确定邻居顺序，并在自身已知地图上规划到待处理目标的路径 | `handedness`、`initial_heading` |
| `greedy` | 贪心最近前沿搜索 | 在自身已知可通行图中选择距离最近的前沿格；到达目标或目标不再是前沿时重新规划 | `handedness`、`initial_heading` |
| `info` | Information-gain-per-cost 前沿搜索 | 对每个可达的未访问已知 FREE 前沿格计算 `gain = UNKNOWN 正交邻格数`，再计算 `score = gain / (已知地图最短距离 + 1)`；选择得分最高的目标，并通过已知 FREE 图上的最短路径前往。若没有前沿，则回退搜索最近的未访问已知 FREE 格；UNKNOWN 邻格只计作潜在信息收益，不视为可通行 | `handedness`、`initial_heading` |
| `lat` | 短视野最小延迟前沿搜索 | 从当前可达前沿中选取最近的至多 `candidate_limit` 个候选，通过有限宽度束搜索规划最多 `lookahead` 个目标；最小化候选前沿的预计首次到达时间之和，路径中提前经过的候选前沿也计为已到达。若没有前沿，则回退搜索剩余未访问的已知 FREE 格。该方法是在线短视野启发式，不保证全局最优 | `handedness`、`initial_heading`；可选 `lookahead`（默认 3）、`beam_width`（默认 16）、`candidate_limit`（默认 12） |
| `random` | 随机游走基线 | 从当前局部观测中已知可通行的四邻格里均匀随机选择，允许重复访问；没有候选邻格时等待 | 无方向参数 |
| `wait` | 原地等待基线 | 每轮均执行等待动作，不主动探索 | 无方向参数 |
| `demo` | 固定动作测试策略 | 每轮重复执行配置中指定的固定动作，用于流程和功能测试 | 必填 `action`，取值为 `up`、`right`、`down`、`left` 或 `wait` |
| `god` | 全知信息最优汇合基准 | 使用完整地图和双方起点联合规划汇合路线，作为全知信息条件下的对照上界 | A、B 必须同时使用 `god`；不满足未知环境无通信策略的信息约束 |

方向型算法的 `handedness` 为 `left` 或 `right`；`initial_heading` 为 `up`、`right`、`down` 或 `left`，默认值为 `up`。左右优先级相对于智能体当前朝向定义。`random`、`wait`、`demo` 和 `god` 不使用左右优先探索参数。

算法结果目录使用算法短名称及手性后缀，例如 `edge_R__edge_L`。算法名称别名会被规范化为短名；例如 `edge_left` 会规范为 `edge`，`cut_dfs_right` 会规范为 `cut_dfs`，`explore_edge_left` 会规范为 `explore_edge`，`away_left` / `away_right` 会规范为 `away`（结果标签 `away_L` / `away_R` 始终代表配置默认手性，不代表每一步实际选择的转向方向）。

两个智能体分别创建独立策略实例，只维护各自已解锁的地图、访问记录和剪枝状态；不共享位置、地图、轨迹或计划。算法中的 BFS 只使用对应智能体自己已知的地图。

新增配置入口：`configs/experiments/away_dual_left_right.json`、`configs/experiments/away_random_medium_48_seed2026.json`；批量对比使用 `configs/batches/away_comparison.json`（3 张地图 × 2 算法对 × 2 种子 = 12 组，默认 `2n` 步数上限）。Waiting for Mom 的 Greedy/Info/Lat 对照配置为 `configs/experiments/greedy_L_vs_wait.json`、`configs/experiments/info_L_vs_wait.json`、`configs/experiments/lat_L_vs_wait.json`；三者的批量公平对比配置为 `configs/batches/waiting_for_mom_frontier_comparison.json`（3 张地图 × 3 种算法 × 5 个起点种子 = 45 组）。

### 2.4 `simulation`

```json
"simulation": {"max_steps": "2n", "algorithm_seed": 2026}
```

- `max_steps`：可设置为字符串 `"2n"` 或非负整数。这里的 `n` 是 A、B 所在共同四连通分量的可通行格数量，不是地图面积。
- `algorithm_seed`：非负整数或 `null`。若设置整数，A 使用该种子，B 使用该种子加 `1`。
- `scenario.start_seed` 控制起点采样，与算法随机种子相互独立。

### 2.5 `visualization`、`recording`、`output`

| 字段 | 默认值 | 说明 |
|---|---|---|
| `visualization.mode` | `headless` | `headless`、`live` 或 `step`；批量实验建议使用 `headless` |
| `visualization.interval_ms` | `180` | 实时窗口刷新间隔，非负整数 |
| `recording.flush_every_steps` | `256` | 逐步记录的刷新间隔，必须为正整数 |
| `recording.save_trajectory_csv` | `true` | 是否额外保存 `trajectory.csv`；设为 `false` 可减少重复轨迹文件写入 |
| `output.root_dir` | `results/experiments` | 结果根目录；相对路径以项目根目录为基准 |

当前运行入口支持 `headless`、`live` 和 `step` 三种可视化模式，不提供 GIF 导出模式。

## 3. 批量实验配置

批量配置通过 `base_config` 读取单次实验模板，再组合 `maps`、`algorithm_pairs` 和 `seeds`。实验总数为三者数量的乘积。

| 字段 | 说明 |
|---|---|
| `batch_name` | 批次标识，写入批量汇总 CSV |
| `base_config` | 单次实验基础配置路径 |
| `summary_root_dir` | 批量汇总 CSV 保存目录 |
| `maps` | 地图列表；每项可包含 `name`、`map` 和针对该地图的 `overrides` |
| `algorithm_pairs` | A/B 算法组合；每项提供 `agent_a`、`agent_b`，也可通过 `algorithms` 字段整体提供 |
| `seeds` | 种子列表；每项可为整数或包含 `start_seed`、`algorithm_seed` 的对象 |
| `overrides` | 对每组展开后的单次实验配置统一覆盖参数 |

示例：

```json
{
  "batch_name": "dfs_comparison",
  "base_config": "configs/experiments/default_experiment.json",
  "summary_root_dir": "results/batch_summaries",
  "maps": [
    {"name": "maze_corridor1_32", "map": {"source": "movingai", "category": "maze", "map_name": "maze_corridor1_32.map"}}
  ],
  "algorithm_pairs": [
    {
      "agent_a": {"name": "dfs", "handedness": "right", "initial_heading": "up"},
      "agent_b": {"name": "dfs", "handedness": "left", "initial_heading": "down"}
    }
  ],
  "seeds": [
    {"name": "seed2026", "start_seed": 2026, "algorithm_seed": 2026}
  ],
  "overrides": {
    "scenario": {"require_distinct_starts": true, "require_same_component": true, "connectivity": 4},
    "simulation": {"max_steps": "2n"},
    "visualization": {"mode": "headless"},
    "recording": {"flush_every_steps": 256},
    "output": {"root_dir": "results/experiments"}
  }
}
```

批量运行按组合串行执行。每组单次实验仍保存到 `results/experiments/`；整批实验完成后，汇总 CSV 保存到 `results/batch_summaries/`。汇总文件名根据最终展开后的实验参数自动生成，包含算法组合、A/B 初始朝向、地图范围、起点种子范围或数量、算法种子范围或数量、步数上限、实验组数、时间戳和参数指纹。文件仍为 CSV 格式，可直接用 Excel 打开；CSV 不包含工作表。

批量管理器不提供断点续跑。汇总 CSV 在每组实验结束后写入一行，最终在同一文件中更新批次状态，不额外创建第二份汇总文件。

## 4. 结果目录与文件

每次运行的结果目录会同时按算法组合和 A/B 初始朝向分类：

```text
results/experiments/
├── experiment_index.json
├── experiment_index.csv
└── <algorithm_A>__<algorithm_B>/
    └── <heading_A>_<heading_B>/
        └── <map_id>/
            └── <experiment_name>/
                └── <run_id>/
                    ├── experiment_metadata.json
                    ├── config_snapshot.json
                    ├── map_snapshot.map
                    ├── steps.jsonl
                    ├── trajectory.csv
                    └── summary.json
```

例如，`dfs_R__dfs_L/up_down/` 表示 A 使用右优先 DFS、初始朝向向上，B 使用左优先 DFS、初始朝向向下；`dfs_R__dfs_L/up_up/` 则表示双方初始朝向均向上。朝向目录名按 A、B 顺序生成。

每次执行都会分配唯一 `run_id`，不会覆盖旧运行。`experiment_index.json` 和 `experiment_index.csv` 保存索引记录及相对路径；索引包含算法组合、朝向组合和结果目录路径。手动移动或删除结果目录后，可通过结果管理工具重建索引。批量汇总 CSV 独立保存在 `results/batch_summaries/`。

## 5. 公平比较建议

1. 固定地图内容、A/B 初始位置、初始朝向、`max_steps` 和场景约束。
2. 使用多组 `start_seed`；涉及随机策略时同时记录 `algorithm_seed`。
3. 每组对照只改变算法或明确指定的算法参数。
4. 将 `god` 单独作为全知信息上界，不与未知环境策略混为同一信息条件。
5. 保留每次运行的配置快照和地图快照，不要手动覆盖结果目录。
6. 比较算法时同时查看成功率、成功试验步数和移动代价；不能只根据成功案例的平均步数判断整体表现。

## 6. 运行前检查

- `movingai` 的 `category`、`map_name` 必须与本机地图目录一致。
- `simple_test` 必须填写 `category`。
- A/B 手动起点必须同时填写，坐标必须为整数 `[x, y]`。
- `connectivity` 当前固定使用 `4`；`max_steps` 字符串只能写 `"2n"`。
- `algorithm_seed` 和非空 `start_seed` 必须为非负整数。
- JSON 不支持注释，必须使用双引号，不能有尾随逗号。
- `god` 必须同时分配给 A、B；其他算法不能与 `god` 混合使用。
