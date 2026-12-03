# 实验配置说明

所有配置均使用 JSON。单次实验配置描述一组 A/B 算法、地图、起点和仿真参数；批量配置通过组合地图、算法对和随机种子，生成多组单次实验。

## 1. 配置类型与运行命令

| 配置类型 | 目录 | 用途 |
|---|---|---|
| 单次实验 | `configs/experiments/` | 指定一组完整实验条件 |
| 批量实验 | `configs/batches/` | 展开地图 × 算法对 × 种子组合；常规模式保存每次运行过程 |
| 轻量验证批次 | `configs/batches/` | 从地图注册表选取地图，仅保存最终逐地图 CSV 和总体 JSON |
| 场景记录 | `configs/scenarios/` | 保存常规实验可复用的地图指纹及 A/B 起点；轻量验证不写入场景文件 |

```bash
# 运行单次实验
python -m examples.run_experiment --config configs/experiments/default_experiment.json

# 只预览批量实验组合，不运行实验
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# 运行批量实验
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json

# 预览全部 51 张 MovingAI 原始 512×512 地图的批次（不执行仿真）
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only

# 运行全部 51 张原始地图（常规模式：每组保存单次结果）
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json

# 预览全部 60 张 active 地图的轻量验证批次
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only

# 运行全部 60 张 active 地图（只保存最终汇总）
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json

# 运行一张原始 512×512 MovingAI 地图
python -m examples.run_experiment --config configs/experiments/movingai_source_map_example.json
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
    "agent_a": {"name": "short_dfs", "handedness": "left"},
    "agent_b": {"name": "short_dfs", "handedness": "right"}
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
| `movingai` | `map_name`；建议填写 `category` | 从 `maps/benchmarks/movingai/<category>/` 加载原始 512×512 地图或派生小地图 |
| `simple_test` | `category`、`map_name` | 从 `maps/benchmarks/simple_test_maps/maps/<category>/` 加载测试地图 |
| `generated` | `width`、`height`、`obstacle_ratio` | 根据参数生成地图 |

生成地图还可设置 `name`、`seed`、`ensure_connected`、`connectivity`、`min_free_cells` 和 `max_attempts`。`obstacle_ratio` 的范围为 `[0, 1)`；当前实验模型使用四邻域，`connectivity` 应为 `4`。固定地图生成 `seed` 可以复现地图。

#### MovingAI 地图类别与命名

当前项目包含 51 张原始 MovingAI 512×512 地图，以及 9 张从原图裁剪得到的派生小地图。原始地图按以下类别组织：

| `category` | 原始地图数量 | 原始文件名规律 | 派生小地图数量 |
|---|---:|---|---:|
| `maze` | 18 | `maze512-{1,2,4,8,16,32}-{1..3}.map` | 3 |
| `random` | 21 | `random512-{10,15,20,25,30,35,40}-{1..3}.map` | 3 |
| `rooms` | 12 | `{8,16,32,64}room_{001..003}.map` | 3 |

原始地图直接按类别和文件名引用，例如：

```json
"map": {
  "source": "movingai",
  "category": "maze",
  "map_name": "maze512-1-1.map"
}
```

Random 原图使用 `category: "random"`，Rooms 原图使用 `category: "rooms"`。建议始终填写 `category`，并使用精确文件名。原始地图在项目中保持 512×512，不经过裁剪或缩放；9 张派生地图仍可按原来的 `maze_corridor...`、`random_...`、`rooms_...` 文件名使用。

原始 51 张地图已通过当前 MovingAI 加载器检查，均可按项目默认符号映射加载，且在四邻域模型下各自只有一个可通行连通分量。场景配置仍建议保留 `require_same_component: true`，以明确实验约束。

可直接使用的配置：

- `configs/experiments/movingai_source_map_example.json`：单张原始 512×512 地图示例。
- `configs/batches/movingai_source_maps.json`：全部 51 张原始地图的批量入口，默认 1 个算法对、1 个种子，共 51 组。
- `configs/batches/example_batch.json`：原有 9 张派生小地图 × 10 个种子，共 90 组；不包含 51 张原图。

512×512 地图的自由格数量较大，`max_steps: "2n"` 可能对应数十万轮仿真。运行全量批次前先使用 `--list-only` 预览；正式实验可按需缩减 `maps`、`seeds`，或调整 `algorithm_pairs`。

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

A、B 分别创建独立的算法实例。`name` 使用下表中的算法名称；方向型算法只需设置 `handedness`。初始朝向由各自算法种子随机生成，不再接受人工配置。

| 算法名称 | 核心思路 | 主要搜索与决策机制 | 配置参数及限制 |
|---|---|---|---|
| `dfs` | 原始左右优先深度优先搜索 | 在自身已知地图中优先进入未访问邻格；左优先按 L-F-R、右优先按 R-F-L 选择分支；无新分支时沿 DFS 父节点回退 | `handedness` |
| `short_dfs` | 最短回溯左右优先 DFS | 保留 DFS 分支顺序；回溯时先寻找 DFS 栈内待探索分支，否则寻找已知地图中的前沿节点，并用 BFS 规划已知可通行图上的最短路径 | `handedness` |
| `cut_dfs` | 最短回溯 DFS + 围棋式零气剪枝 | 基于累计可见 FREE/墙壁进行单次外部洪水填充，捕获封闭未知区域及无外部未知邻居的未访问 FREE 格；无独立轨迹成环判断；剪枝后按原回溯策略撤离，已知 FREE 剪枝格仍可作为 BFS 通路 | `handedness` |
| `FBE-BT` | 前沿探索与轨迹衰减回溯 | v2.0 已修复目标保持、未知格识别和离散导航恢复；每个智能体独立运行；见[换算与实现说明](../docs/FBE_BT.md) | `meters_per_cell` (1.5) |
| `edge` | `cut_dfs` 原样继承 + 外圈巡游保底 | 探索返回 WAIT 后，从已知 FREE 图外部进行洪水填充（墙和未知格可过水），构建闭合外圈路线；BFS 前往最近路线格，按左右手反向巡游；不读取边界标记、真实地图或对方信息 | `handedness` |
| `explore_edge` | 探索增强型 Edge（v2.2） | 独立继承 `edge`，保留其剪枝、BFS 回溯、外围入口最短路径和外围贴墙保底。局部探索只增加两项规则：八邻域无已知墙壁、前方格已知 FREE 且不属于此前已探索区域时保持当前朝向直行；前方遇到此前已探索区域时，沿累计已知 FREE 区域的空间边界、按指定手侧行走，而不是沿实际移动轨迹行走。边界跟随状态在失去前方及手侧接触时清除；不使用新增视野数量评分，地图边缘与普通墙壁完全一致；其他候选选择恢复原有左右优先顺序 | `handedness` |
| `away` | `explore_edge` + 每步三行优先检测 | 完整继承 ExploreEdge 的探索、剪枝、分支管理、BFS 回退、撤离和 Edge 外圈保底。每次正常局部探索决策都统计当前朝向下的三条检测行：前方中心行、左偏移一格的完整平行行、右偏移一格的完整平行行；前方中心行从当前位置前一格开始向前扫描，左右行检查整条平行线（包括智能体身后的格子）中此前已探索的 FREE 区域。合法前/左/右候选中，已探索 FREE 格数量越少优先级越高；只将最低数量的并列候选交给 ExploreEdge 原策略决定。初始直行或墙面校准采用相同的数量比较。死路沿用 CutDFS 的已知地图最短 BFS 回退；前往 DFS 分支点/全局前沿及剪枝撤离的 BFS 路线期间不执行 Away 检测，到达目标后立即恢复；墙角只从合法 FREE 候选中选择，首选方向不可行时可选另一侧。进入 Edge 外圈保底后停止 Away 检测，完全沿用原外围巡航 | `handedness`（平局与 Edge 保底手侧）；无额外必填参数 |
| `bfs` | 左右优先广度优先探索 | 使用 BFS 队列管理已发现节点，按左右偏好确定邻居顺序，并在自身已知地图上规划到待处理目标的路径 | `handedness` |
| `greedy` | 贪心最近前沿搜索 | 在自身已知可通行图中选择距离最近的前沿格；到达目标或目标不再是前沿时重新规划 | `handedness` |
| `info` | Information-gain-per-cost 前沿搜索 | 对每个可达的未访问已知 FREE 前沿格计算 `gain = UNKNOWN 正交邻格数`，再计算 `score = gain / (已知地图最短距离 + 1)`；选择得分最高的目标，并通过已知 FREE 图上的最短路径前往。若没有前沿，则回退搜索最近的未访问已知 FREE 格；UNKNOWN 邻格只计作潜在信息收益，不视为可通行 | `handedness` |
| `lat` | 短视野最小延迟前沿搜索 | 从当前可达前沿中选取最近的至多 `candidate_limit` 个候选，通过有限宽度束搜索规划最多 `lookahead` 个目标；最小化候选前沿的预计首次到达时间之和，路径中提前经过的候选前沿也计为已到达。若没有前沿，则回退搜索剩余未访问的已知 FREE 格。该方法是在线短视野启发式，不保证全局最优 | `handedness`；可选 `lookahead`（默认 3）、`beam_width`（默认 16）、`candidate_limit`（默认 12） |
| `random` | 随机游走基线 | 从当前局部观测中已知可通行的四邻格里均匀随机选择，允许重复访问；没有候选邻格时等待 | 无方向参数 |
| `wait` | 原地等待基线 | 每轮均执行等待动作，不主动探索 | 无方向参数 |
| `demo` | 固定动作测试策略 | 每轮重复执行配置中指定的固定动作，用于流程和功能测试 | 必填 `action`，取值为 `up`、`right`、`down`、`left` 或 `wait` |
| `god` | 全知信息最优汇合基准 | 使用完整地图和双方起点联合规划汇合路线，作为全知信息条件下的对照上界 | A、B 必须同时使用 `god`；不满足未知环境无通信策略的信息约束 |

方向型算法的 `handedness` 为 `left` 或 `right`，左右优先级相对于智能体当前朝向定义。所有方向型算法的初始朝向均由对应 AGENT 的算法种子独立随机抽取：`simulation.algorithm_seed` 为整数时，A 使用该值、B 使用该值加 1；为 `null` 时每次运行独立随机抽取。`random`、`wait`、`demo` 和 `god` 不使用左右优先探索参数。配置中出现 `initial_heading` 将被视为无效配置。

算法结果目录使用算法短名称及手性后缀，例如 `edge_R__edge_L`。算法名称别名会被规范化为短名；例如 `edge_left` 会规范为 `edge`，`cut_dfs_right` 会规范为 `cut_dfs`，`explore_edge_left` 会规范为 `explore_edge`，`away_left` / `away_right` 会规范为 `away`（结果标签 `away_L` / `away_R` 始终代表配置默认手性，不代表每一步实际选择的转向方向）。

两个智能体分别创建独立策略实例，只维护各自已解锁的地图、访问记录和剪枝状态；不共享位置、地图、轨迹或计划。算法中的 BFS 只使用对应智能体自己已知的地图。

Away v3.3 的逐步三行数量检测、完整左右侧行、BFS 路线检测豁免、死路回退与保底巡航规则见上表；不新增配置参数。新增配置入口：`configs/experiments/away_dual_left_right.json`、`configs/experiments/away_random_medium_48_seed2026.json`；批量对比使用 `configs/batches/away_comparison.json`（3 张地图 × 2 算法对 × 2 种子 = 12 组，默认 `2n` 步数上限）。Waiting for Mom 的 Greedy/Info/Lat 对照配置为 `configs/experiments/greedy_L_vs_wait.json`、`configs/experiments/info_L_vs_wait.json`、`configs/experiments/lat_L_vs_wait.json`；三者的批量公平对比配置为 `configs/batches/waiting_for_mom_frontier_comparison.json`（3 张地图 × 3 种算法 × 5 个起点种子 = 45 组）。

### 2.4 `simulation`

```json
"simulation": {"max_steps": "2n", "algorithm_seed": 2026}
```

- `max_steps`：可设置为字符串 `"2n"` 或非负整数。这里的 `n` 是 A、B 所在共同四连通分量的可通行格数量，不是地图面积。
- `algorithm_seed`：非负整数或 `null`。若设置整数，A 使用该种子，B 使用该种子加 `1`；方向型算法分别使用各自的种子随机决定初始朝向。为 `null` 时使用非固定随机源。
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

批量配置通过 `base_config` 读取单次实验模板，再组合 `maps`、`algorithm_pairs` 和 `seeds`。实验总数为三者数量的乘积。批次项目名和每组 `experiment_name` 均由最终展开参数自动生成，不再配置 `batch_name`、地图显示名或种子显示名。自动名称包含算法组合、地图标识、起点/算法种子、步数上限、实验组数、运行时间戳和参数指纹；参数相同的不同批次也会因时间戳而拥有独立文件名。

| 字段 | 说明 |
|---|---|
| 批次名称 | 完全自动生成，由算法组合、地图范围、种子、步数上限、实验组数、时间戳和参数指纹组成；无需配置 |
| `base_config` | 单次实验基础配置路径 |
| `summary_root_dir` | 批量汇总 CSV 保存目录 |
| `maps` | 地图列表；每项提供 `map` 和可选的针对该地图的 `overrides`；实验名直接从实际地图标识生成 |
| `algorithm_pairs` | A/B 算法组合；每项提供 `agent_a`、`agent_b`，也可通过 `algorithms` 字段整体提供 |
| `seeds` | 种子列表；每项可为整数或包含 `start_seed`、`algorithm_seed` 的对象；实验名从种子值自动生成 |
| `overrides` | 对每组展开后的单次实验配置统一覆盖参数 |

示例：

```json
{
  "base_config": "configs/experiments/default_experiment.json",
  "summary_root_dir": "results/batch_summaries",
  "maps": [
    {"map": {"source": "movingai", "category": "maze", "map_name": "maze_corridor1_32.map"}}
  ],
  "algorithm_pairs": [
    {
      "agent_a": {"name": "dfs", "handedness": "right"},
      "agent_b": {"name": "dfs", "handedness": "left"}
    }
  ],
  "seeds": [
    {"start_seed": 2026, "algorithm_seed": 2026}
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

常规批量运行按组合串行执行。每组单次实验仍保存到 `results/experiments/`；整批实验完成后，汇总 CSV 保存到 `results/batch_summaries/`。批次名称由最终参数矩阵自动生成，`--list-only` 会显示预览名称；不需要在 JSON 中手动维护批次名称。每组目录名也根据地图、算法组合和种子自动生成。全地图轻量验证是独立入口，输出规则见第 3.2 节。汇总文件名根据最终展开后的实验参数自动生成，包含算法组合、地图范围、起点种子范围或数量、算法种子范围或数量、步数上限、实验组数、时间戳和参数指纹。文件仍为 CSV 格式，可直接用 Excel 打开；CSV 不包含工作表。

批量管理器不提供断点续跑。汇总 CSV 在每组实验结束后写入一行，最终在同一文件中更新批次状态，不额外创建第二份汇总文件。


### 3.1 MovingAI 当前保留的原始地图批次

`configs/batches/movingai_source_maps.json` 显式列出三类 MovingAI 原始地图的 51 个文件：Maze 18 张、Random 21 张、Rooms 12 张。默认组合为 ExploreEdge 右优先 A / 左优先 B、起点与算法种子 2026，步数上限为 `2n`，因此展开为 51 组。该配置覆盖当前项目打包的全部原始地图，不代表 MovingAI 官方数据集的完整集合；导入项目时不会自动运行。

如果只想快速验证配置和算法，请使用 `example_batch.json` 的 9 张派生小地图和 10 个种子（90 组）；如果希望只测试某一类原始地图，可在全量配置的 `maps` 数组中保留对应 `category` 的条目。

### 3.2 全地图轻量验证批次

`configs/batches/all_maps_verification.json` 是独立于常规批量实验管理器的验证入口。批次名沿用常规批量实验的自动命名规则，由最终展开的实验参数生成，不需要手动填写 `batch_name`；验证结果通过独立输出目录区分。它从 `maps/map_registry.json` 读取 `active_only=true` 的地图，并按 `categories` 过滤，默认选择全部 60 张 active 地图：Maze 21 张、Random 24 张、Rooms 15 张。该集合包括 51 张原始 512×512 地图和 9 张派生研究子图，不包含 3 张 archived 参考地图。算法组合为 ExploreEdge 右优先 A / 左优先 B；起点种子和算法种子均为 2026；`max_steps` 为 `2n`，共 60 组。验证 CSV 与常规批量汇总 CSV 完全使用相同的 51 列 `SUMMARY_FIELDS`，只通过 `results/verification/` 与 `results/batch_summaries/` 目录区分；不再使用 `verification_*` 专属列名。

配置字段：

| 字段 | 说明 |
|---|---|
| `base_config` | 单次实验基础配置；算法、场景和仿真参数沿用该配置或被下方覆盖 |
| `map_registry.path` | 地图注册表路径，默认 `maps/map_registry.json` |
| `map_registry.active_only` | 是否只选择 active 地图，默认 `true` |
| `map_registry.categories` | 可选地图类别过滤列表，例如 `maze`、`random`、`rooms` |
| `map_registry.map_ids` | 可选地图 ID 白名单；不设置时选择类别过滤后的全部地图 |
| `algorithm_pairs` | A/B 算法组合列表 |
| `seeds` | 起点种子和算法种子列表 |
| `overrides` | 覆盖 `scenario`、`simulation`、`visualization` 等单次实验字段 |
| `output_dir` | 最终结果目录，默认 `results/verification/` |

预览和运行：

```bash
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

轻量验证期间不创建 `SimulationRunManager` / `SimulationRecorder`，不保存逐步 `StepRecord` 历史、不创建单次实验结果目录，也不写入步骤日志、轨迹 CSV、`summary.json`、地图快照、配置快照或场景文件。算法需要的私有地图、访问和轨迹状态仍在内存中正常维护。全部实验结束后，仅写入 `results/verification/` 下的最终逐组 CSV 和总体统计 JSON；CSV 与常规批量实验汇总完全共用 `tools.batch_experiment_manager.SUMMARY_FIELDS`，即表头字段、字段顺序和字段含义完全一致（51 列），批次元数据统一使用 `batch_name`、`batch_fingerprint`、`batch_status` 等常规字段。轻量验证不会创建真实单次结果目录，因此 `run_directory` 留空；`run_id` 是用于逐组识别的自动生成逻辑编号。文件名由算法组合、地图范围、种子、步数上限、实验组数、时间戳和参数指纹自动生成；CSV 每组一行，JSON 汇总成功率、分类统计、平均步数、耗时和执行错误。结果在全部运行结束后一次性落盘，不提供断点续跑；中断后不会保留中间结果。

注意：该入口不使用常规批量管理器的 `summary_root_dir`，也不会按单次配置的 `output.root_dir` 保存运行过程；输出位置由顶层 `output_dir` 唯一控制。

## 4. 结果目录与文件

每次运行的结果目录按算法组合、地图和实验名分层。A/B 实际初始朝向仍保存在 `experiment_metadata.json` 及结果索引中，用于筛选和统计，但不再单独建立朝向子目录：

```text
results/experiments/
├── experiment_index.json
├── experiment_index.csv
└── <algorithm_A>__<algorithm_B>/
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

例如，`dfs_R__dfs_L/map_001/experiment_001/<run_id>/` 表示 A 使用右优先 DFS、B 使用左优先 DFS，在指定地图和实验条件下的一次运行。A/B 的实际朝向组合（例如 `up_down`）仍记录在元数据的 `heading_pair` 字段及索引中；它不是目录层级，也不是可配置参数。

每次执行都会分配唯一 `run_id`，不会覆盖旧运行。`experiment_index.json` 和 `experiment_index.csv` 保存索引记录及相对路径；索引包含算法组合、朝向组合和结果目录路径。手动移动或删除结果目录后，可通过结果管理工具重建索引。批量汇总 CSV 独立保存在 `results/batch_summaries/`。

## 5. 公平比较建议

1. 固定地图内容、A/B 初始位置、算法种子、`max_steps` 和场景约束；算法种子相同即可复现初始朝向。
2. 使用多组 `start_seed`；涉及随机策略时同时记录 `algorithm_seed`。
3. 每组对照只改变算法或明确指定的算法参数。
4. 将 `god` 单独作为全知信息上界，不与未知环境策略混为同一信息条件。
5. 保留每次运行的配置快照和地图快照，不要手动覆盖结果目录。
6. 比较算法时同时查看成功率、成功试验步数和移动代价；不能只根据成功案例的平均步数判断整体表现。

## 6. 运行前检查

- `movingai` 的 `category`、`map_name` 必须与本机地图目录一致；原始地图位于对应类别目录，文件名以 `maze512-`、`random512-` 或 `8room_` / `16room_` / `32room_` / `64room_` 开头。
- `simple_test` 必须填写 `category`。
- A/B 手动起点必须同时填写，坐标必须为整数 `[x, y]`。
- `connectivity` 当前固定使用 `4`；`max_steps` 字符串只能写 `"2n"`。
- `algorithm_seed` 和非空 `start_seed` 必须为非负整数。
- JSON 不支持注释，必须使用双引号，不能有尾随逗号。
- `god` 必须同时分配给 A、B；其他算法不能与 `god` 混合使用。
