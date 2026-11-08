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
| `cut_dfs` | 严格封闭区域剪枝 DFS | 在 `short_dfs` 基础上，结合自身活动轨迹、已知障碍和地图边界进行洪水填充；严格识别封闭区域并将内部格标记为虚拟剪枝格，保留闭环边界通行 | `handedness`、`initial_heading` |
| `cut_short_dfs` | 封闭区域剪枝与最短出口撤离 DFS | 在 `cut_dfs` 基础上，封闭区域提交剪枝前先在自身已知可通行地图中用 BFS 规划最短出口路线；完成撤离后恢复最短回溯探索 | `handedness`、`initial_heading` |
| `corner` | 封闭区域剪枝与角点导航 DFS | 在 `cut_short_dfs` 首次返回 `WAIT` 后，从自身已知且当前位置可达的自由格中选择最下行、再最右侧的格子；用 BFS 导航到目标后等待 | `handedness`、`initial_heading` |
| `corner_pro` | 全局待探索分支最短回溯与角点后备 | 在 `corner` 基础上，回溯时在自身已知物理自由图中寻找最近的、已访问且仍有未探索分支的节点；路径可经过已知自由但被虚拟剪枝的格，找不到目标时使用继承的后备机制 | `handedness`、`initial_heading`；旧拼写 `conner_pro` 仍作为兼容别名读取 |
| `chat` | 有界探索、完整地图认证与共同角点汇合 | 先执行 `corner_pro` 探索；达到 `scout_steps` 或探索阶段提前结束后，使用自身私有地图寻找前沿；确认所在连通区域已全部获知后，导航至按共同方向规则确定的最下行、最右侧格并等待 | `handedness`、`initial_heading`、`scout_steps`（默认 `256`） |
| `bfs` | 左右优先广度优先探索 | 使用 BFS 队列管理已发现节点，按左右偏好确定邻居顺序，并在自身已知地图上规划到待处理目标的路径 | `handedness`、`initial_heading` |
| `greedy` | 贪心最近前沿搜索 | 在自身已知可通行图中选择距离最近的前沿格；到达目标或目标不再是前沿时重新规划 | `handedness`、`initial_heading` |
| `random` | 随机游走基线 | 从当前局部观测中已知可通行的四邻格里均匀随机选择，允许重复访问；没有候选邻格时等待 | 无方向参数 |
| `wait` | 原地等待基线 | 每轮均执行等待动作，不主动探索 | 无方向参数 |
| `demo` | 固定动作测试策略 | 每轮重复执行配置中指定的固定动作，用于流程和功能测试 | 必填 `action`，取值为 `up`、`right`、`down`、`left` 或 `wait` |
| `god` | 全知信息最优汇合基准 | 使用完整地图和双方起点联合规划汇合路线，作为全知信息条件下的对照上界 | A、B 必须同时使用 `god`；不满足未知环境无通信策略的信息约束 |

方向型算法的 `handedness` 为 `left` 或 `right`；`initial_heading` 为 `up`、`right`、`down` 或 `left`，默认值为 `up`。左右优先级相对于智能体当前朝向定义。`random`、`wait`、`demo` 和 `god` 不使用左右优先探索参数。

算法结果目录使用算法短名称及手性后缀，例如 `dfs_R__dfs_L`。算法名称别名会被规范化为短名称；例如 `corner_pro_left` 会规范为 `corner_pro` 并根据手性记录，`conner_pro` 仅作为旧配置兼容别名。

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
