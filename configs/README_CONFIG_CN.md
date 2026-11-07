# 实验配置速查

所有配置均为 JSON。单次实验配置描述一组 A/B 算法、地图、初始位置和仿真参数；批量配置负责组合地图、算法对和随机种子。

## 1. 配置类型与运行命令

| 类型 | 目录 | 用途 |
|---|---|---|
| 单次实验 | `configs/experiments/` | 运行一组确定条件 |
| 批量实验 | `configs/batches/` | 展开地图 × 算法对 × 种子组合 |
| 场景记录 | `configs/scenarios/` | 保存地图指纹和 A/B 初始位置，供不同算法复用 |

```bash
# 单次实验
python -m examples.run_experiment --config configs/experiments/default_experiment.json

# 批量预览（不运行）
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# 批量运行
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

## 2. 单次实验配置

必需字段：`experiment_name`、`map`、`scenario`、`algorithms`、`simulation`。`visualization`、`recording`、`output` 可省略并使用默认值。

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
    "agent_b": {"name": "short_dfs", "handedness": "right", "initial_heading": "up"}
  },
  "simulation": {"max_steps": "2n", "algorithm_seed": 2026},
  "visualization": {"mode": "headless", "interval_ms": 180},
  "recording": {"flush_every_steps": 256},
  "output": {"root_dir": "results/experiments"}
}
```

### 2.1 `map`

`map.source` 支持三种值：

| 来源 | 必填字段 | 说明 |
|---|---|---|
| `movingai` | `map_name`；建议填写 `category` | 从 `maps/benchmarks/movingai/<category>/` 加载地图 |
| `simple_test` | `category`、`map_name` | 从 `maps/benchmarks/simple_test_maps/maps/<category>/` 加载功能测试地图 |
| `generated` | `width`、`height`、`obstacle_ratio` | 程序生成地图 |

生成地图可选字段：`name`、`seed`、`ensure_connected`、`connectivity`、`min_free_cells`、`max_attempts`。`obstacle_ratio` 范围为 `[0, 1)`；当前汇合模型使用四邻域 `connectivity=4`。固定 `seed` 可复现地图。

### 2.2 `scenario`

| 字段 | 说明 |
|---|---|
| `start_seed` | A/B 初始位置采样种子；整数可复现，`null` 表示每次重新采样 |
| `require_distinct_starts` | 是否要求 A、B 起点不同 |
| `require_same_component` | 是否要求 A、B 位于同一四连通可通行分量 |
| `connectivity` | 当前仿真配置使用 `4` |
| `agent_a_start`、`agent_b_start` | 手动坐标 `[x, y]`；必须同时填写或同时为 `null` |

比较不同算法时，建议复用同一地图和相同 `start_seed`，或直接固定两名智能体的起点坐标。

### 2.3 `algorithms`

A、B 分别实例化，不能共用同一个策略对象。新配置统一使用以下短名称：

| `name` | 算法 | 参数 |
|---|---|---|
| `dfs` | 原始左右优先 DFS | `handedness`、`initial_heading` |
| `bfs` | 左右优先 BFS | 同上 |
| `greedy` | 贪心前沿搜索 | 同上 |
| `short_dfs` | 方案 C 最短回溯 DFS | 同上 |
| `cut_dfs` | 最短回溯 DFS + 严格封闭区域剪枝 | 同上 |
| `god` | 全知最优汇合基准 | A、B 必须同时使用 |
| `random` | 随机游走 | 无 |
| `demo` | 固定动作测试策略 | 必填 `action` |
| `wait` | 原地等待 | 无 |

`handedness` 为 `left/right`；`initial_heading` 为 `up/right/down/left`。旧的长名称仍可读取，但新配置、metadata 和批量汇总统一写入短名称。结果目录方向后缀使用大写 `L/R`，例如 `dfs_L__dfs_R`。

`short_dfs` 优先通过已知地图最短路径返回 DFS 栈内待探索分支；栈内无待探索分支时再选择最近可达前沿点。`cut_dfs` 在此基础上，将已知物理障碍与自身活动轨迹作为虚拟边界，洪水填充识别被严格封闭的内部区域并剪枝；闭环轨迹边界保留可通行。`god` 读取完整地图，属于全知 oracle 上界，不满足未知环境无通信约束。

### 2.4 `simulation`

```json
"simulation": {"max_steps": "2n", "algorithm_seed": 2026}
```

- `max_steps`：字符串 `"2n"` 或非负整数。`N` 是 A、B 所在共同四连通分量的可通行格数量，不是地图面积。
- `algorithm_seed`：非负整数或 `null`。A 使用该种子，B 使用该种子加 1。
- `scenario.start_seed` 控制初始位置采样，与算法随机种子不同。

### 2.5 `visualization`、`recording`、`output`

| 字段 | 默认值 | 说明 |
|---|---|---|
| `visualization.mode` | `headless` | `headless`、`live` 或 `step`；正式批量实验建议 `headless` |
| `visualization.interval_ms` | `180` | 实时窗口刷新间隔，非负整数 |
| `recording.flush_every_steps` | `256` | 逐步记录刷新间隔，必须为正整数 |
| `output.root_dir` | `results/experiments` | 结果根目录；相对路径以项目根目录为基准 |

GIF 导出不属于当前运行入口支持的可视化模式。

## 3. 批量实验配置

批量配置通过 `base_config` 读取单次实验模板，再组合 `maps`、`algorithm_pairs` 和 `seeds`。总实验数为三者数量的乘积。

| 字段 | 说明 |
|---|---|
| `batch_name` | 批次名称 |
| `base_config` | 单次实验基础配置路径 |
| `summary_root_dir` | 批次汇总 CSV 保存目录 |
| `maps` | 地图列表；每项包含 `name` 和 `map` |
| `algorithm_pairs` | A/B 策略组合；每项包含 `name`、`agent_a`、`agent_b` |
| `seeds` | 种子列表；每项包含 `name`、`start_seed`、`algorithm_seed` |
| `overrides` | 对每组展开配置统一覆盖的参数 |

示例：

```json
{
  "batch_name": "short_dfs_9maps_10seeds",
  "base_config": "configs/experiments/default_experiment.json",
  "summary_root_dir": "results/batch_summaries",
  "maps": [
    {"name": "maze_corridor1_32", "map": {"source": "movingai", "category": "maze", "map_name": "maze_corridor1_32.map"}}
  ],
  "algorithm_pairs": [
    {
      "name": "shortest_dfs_left_vs_right",
      "agent_a": {"name": "short_dfs", "handedness": "left", "initial_heading": "up"},
      "agent_b": {"name": "short_dfs", "handedness": "right", "initial_heading": "up"}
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

批量运行串行执行。每组单次实验仍保存在 `results/experiments/`；批次汇总 CSV 默认写入 `results/batch_summaries/`。当前批量管理器不提供断点续跑。

## 4. 结果目录

```text
results/experiments/
├── experiment_index.json
├── experiment_index.csv
└── <algorithm_A>__<algorithm_B>/<map_id>/<experiment_name>/<run_id>/
    ├── experiment_metadata.json
    ├── config_snapshot.json
    ├── map_snapshot.map
    ├── steps.jsonl
    ├── trajectory.csv
    └── summary.json
```

每次执行使用唯一 `run_id`，不会覆盖旧运行。`experiment_index.csv` 适合用 Excel 筛选；`experiment_index.json` 适合程序读取。场景文件记录地图指纹和起点，可用于跨算法复现实验条件。

## 5. 公平比较建议

1. 固定地图内容、A/B 初始位置、`max_steps` 和场景约束。
2. 使用多组 `start_seed`；涉及随机策略时同时记录 `algorithm_seed`。
3. 每组对照只改变算法或明确指定的算法参数。
4. 将 `god` 单独作为全知上界，不与未知环境策略混为同一信息条件。
5. 保留每次运行的配置快照和地图快照，不要手工覆盖结果目录。

## 6. 运行前检查

- 当前源码包不含 `maps/`。需要将原项目 `maps/` 包和地图数据放回根目录后，才能运行地图加载、生成和完整仿真。
- `movingai` 的 `category`、`map_name` 必须与本机地图目录一致。
- `simple_test` 必须填写 `category`。
- A/B 手动起点必须同时填写，坐标必须为整数 `[x, y]`。
- `connectivity` 当前使用 `4`；`max_steps` 字符串只能写 `"2n"`。
- JSON 不支持注释，必须使用双引号，不能有尾随逗号。
