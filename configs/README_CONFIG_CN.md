# 实验配置文件完整说明（README）

> 适用范围：双智能体未知环境无通信汇合项目。本文按当前项目的 `ExperimentConfig`、`examples/run_experiment.py`、批量实验管理器和 GOD BFS 插件配置整理。JSON 不支持注释，因此所有参数解释集中写在这里。
>
> 建议将本文件保存为 `configs/experiments/README_CONFIG_CN.md`，或放在项目根目录方便查阅。

---

## 1. 配置文件分为哪几类？

| 配置类型 | 典型路径 | 用途 |
|---|---|---|
| 单次实验配置 | `configs/experiments/*.json` | 运行一组确定的 A/B 算法、地图和种子 |
| 批量实验配置 | `configs/batches/*.json` | 自动组合地图、算法对和随机种子，连续运行多组单次实验 |
| 场景记录 | `configs/scenarios/` | 保存地图与 A/B 初始位置的确定性场景，不是手工编辑实验参数的首选入口 |

单次实验运行：

```powershell
python -m examples.run_experiment --config configs/experiments/default_experiment.json
```

批量实验预览：

```powershell
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
```

批量实验运行：

```powershell
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

注意：批量管理器是独立插件，需先按其安装说明把 `tools/batch_experiment_manager.py` 等文件合并到项目。

---

## 2. 单次实验 JSON 的完整结构

单次实验配置由以下部分组成：

```json
{
  "experiment_name": "experiment_name",
  "map": {},
  "scenario": {},
  "algorithms": {
    "agent_a": {},
    "agent_b": {}
  },
  "simulation": {},
  "visualization": {},
  "recording": {},
  "output": {}
}
```

其中 `experiment_name`、`map`、`scenario`、`algorithms`、`simulation` 是必需部分；`visualization`、`recording`、`output` 可以省略，省略时使用程序默认值。

### 2.1 experiment_name：实验名称

```json
"experiment_name": "dfs_maze32_seed2026"
```

- 类型：字符串。
- 要求：不能为空。
- 建议：使用“算法组合_地图_种子/条件”的简短命名。
- 该名称主要用于结果目录可读性，不应被当作判断实验是否重复的唯一依据。

### 2.2 map：地图来源和地图参数

当前单次实验入口支持三种 `map.source`：`movingai`、`simple_test`、`generated`。

#### A. MovingAI / 地图基准目录

```json
"map": {
  "source": "movingai",
  "map_name": "maze_corridor1_32.map",
  "category": "maze"
}
```

| 参数 | 类型 | 说明 |
|---|---|---|
| `source` | 字符串 | 固定填写 `movingai` |
| `map_name` | 字符串 | 地图文件名，包含 `.map` 扩展名 |
| `category` | 字符串 | 地图类别目录；建议明确填写，避免同名地图搜索歧义 |
| `symbol_mapping` | 对象，可选 | 需要覆盖默认地图字符映射时使用，键为源地图字符，值为可通行/障碍映射；应与 `map_loader.py` 的实际接口保持一致 |

当前 Maps v1.1 的正式候选地图名称：

| 类别 | 地图文件名 | 尺寸 |
|---|---|---:|
| maze | `maze_corridor1_32.map` | 32×32 |
| maze | `maze_corridor2_48.map` | 48×48 |
| maze | `maze_corridor4_64.map` | 64×64 |
| random | `random_low_32.map` | 32×32 |
| random | `random_medium_48.map` | 48×48 |
| random | `random_high_64.map` | 64×64 |
| rooms | `rooms_8_32.map` | 32×32 |
| rooms | `rooms_16_48.map` | 48×48 |
| rooms | `rooms_32_64.map` | 64×64 |

地图目录由 `maps/benchmarks/movingai/<category>/` 决定。请以本机 `maps/map_registry.json` 和实际文件为准；不要仅凭文件名猜测地图路径。

#### B. Simple test：功能测试地图

```json
"map": {
  "source": "simple_test",
  "category": "02_rendezvous",
  "map_name": "cross_intersection_w7_h7.map"
}
```

- `source` 必须是 `simple_test`。
- `category` 必须填写，对应 `maps/benchmarks/simple_test_maps/maps/<category>/` 下的子目录。
- `map_name` 必须填写完整文件名。
- 这类地图主要用于验证特定结构、边界情况和算法行为；正式基准实验应明确区分功能测试地图与正式地图集。

#### C. Generated：程序生成地图

```json
"map": {
  "source": "generated",
  "name": "random_32_seed2026",
  "width": 32,
  "height": 32,
  "obstacle_ratio": 0.20,
  "seed": 2026,
  "ensure_connected": true,
  "connectivity": 4,
  "min_free_cells": 2,
  "max_attempts": 500
}
```

| 参数 | 类型 | 允许值/含义 |
|---|---|---|
| `source` | 字符串 | 固定为 `generated` |
| `name` | 字符串 | 生成地图的可读名称 |
| `width` | 正整数 | 地图宽度 |
| `height` | 正整数 | 地图高度 |
| `obstacle_ratio` | 浮点数 | 障碍比例，范围 `[0, 1)` |
| `seed` | 整数或 null | 地图生成随机种子；固定整数可复现，`null` 表示不固定 |
| `ensure_connected` | 布尔值 | 是否要求生成地图的可通行区域满足连通性条件 |
| `connectivity` | 整数 | 当前项目只支持 `4`，即上下左右四邻域 |
| `min_free_cells` | 正整数 | 生成地图至少需要的可通行格数量 |
| `max_attempts` | 正整数 | 随机生成/检查的最大尝试次数 |

注意：地图生成种子 `map.seed` 与场景初始位置种子 `scenario.start_seed`、算法种子 `simulation.algorithm_seed` 是三个不同概念。

### 2.3 scenario：A、B 初始位置和场景约束

```json
"scenario": {
  "start_seed": 2026,
  "require_distinct_starts": true,
  "require_same_component": true,
  "connectivity": 4,
  "agent_a_start": null,
  "agent_b_start": null
}
```

| 参数 | 类型 | 说明 |
|---|---|---|
| `start_seed` | 非负整数或 null | 自动采样 A/B 初始位置使用的随机种子；固定整数可复现 |
| `require_distinct_starts` | 布尔值 | `true` 表示 A、B 不能在同一格 |
| `require_same_component` | 布尔值 | `true` 表示 A、B 必须位于同一四连通可通行区域 |
| `connectivity` | 整数 | 当前模型必须为 `4` |
| `agent_a_start` | `[x, y]` 或 null | A 的手动初始坐标；`null` 表示自动采样 |
| `agent_b_start` | `[x, y]` 或 null | B 的手动初始坐标；`null` 表示自动采样 |

规则：

1. A、B 坐标必须同时手动填写，或同时为 `null`，不能只指定一个。
2. 手动坐标格式为 `[x, y]`，两个值都必须是整数。
3. `require_distinct_starts=true` 时两个坐标不能相同。
4. `require_same_component=true` 时两个位置必须属于同一个可通行连通分量。
5. 正式对比算法时，建议固定相同地图和 `start_seed`，确保不同算法使用相同的初始位置。
6. 若 `start_seed=null`，自动采样位置不可保证跨次复现；去重工具也应谨慎处理此类记录。

### 2.4 algorithms：分别设置 Agent A 和 Agent B

算法配置必须分别写在 `agent_a` 和 `agent_b` 中。

#### 当前单次实验入口可用算法

| `name` | 含义 | 需要的额外参数 |
|---|---|---|
| `dfs` | 深度优先探索 | `handedness`、`initial_heading` 可设置 |
| `dfs_left` | DFS 左手优先别名 | 可省略 `handedness`，默认左手 |
| `dfs_right` | DFS 右手优先别名 | 可省略 `handedness`，默认右手 |
| `bfs` | 广度优先探索 | `handedness`、`initial_heading` 可设置 |
| `bfs_left` | BFS 左手优先别名 | 可省略 `handedness`，默认左手 |
| `bfs_right` | BFS 右手优先别名 | 可省略 `handedness`，默认右手 |
| `random_walk` | 随机游走 | 不需要方向优先级参数 |
| `scripted_demo` | 固定动作测试策略 | 必须填写 `action` |

#### DFS / BFS 的标准写法

```json
"algorithms": {
  "agent_a": {
    "name": "dfs",
    "handedness": "left",
    "initial_heading": "up"
  },
  "agent_b": {
    "name": "bfs",
    "handedness": "right",
    "initial_heading": "up"
  }
}
```

`handedness` 可选值：

- `left`：左手优先。
- `right`：右手优先。

`initial_heading` 可选值：

- `up`：向上。
- `right`：向右。
- `down`：向下。
- `left`：向左。

如果使用 `bfs_left`、`bfs_right`、`dfs_left`、`dfs_right` 别名，且没有填写 `handedness`，程序会从名称推断左右优先级。为了可读性，正式实验建议使用 `bfs`/`dfs` 加显式 `handedness`。

#### Random Walk 写法

```json
"algorithms": {
  "agent_a": {"name": "random_walk"},
  "agent_b": {"name": "random_walk"}
}
```

随机行为由 `simulation.algorithm_seed` 控制。比较不同算法时，应固定地图、初始位置和种子。

#### 静止智能体写法

当前入口通过 `scripted_demo` 固定动作实现静止：

```json
"algorithms": {
  "agent_a": {
    "name": "dfs",
    "handedness": "left",
    "initial_heading": "up"
  },
  "agent_b": {
    "name": "scripted_demo",
    "action": "wait"
  }
}
```

`scripted_demo.action` 当前可填写：`up`、`down`、`left`、`right`、`wait`。静止策略使用 `wait`。它是固定动作测试策略，不应在论文中称为一种探索算法。

#### GOD BFS Oracle 写法（需安装 GOD 插件）

```json
"algorithms": {
  "agent_a": {"name": "god_bfs"},
  "agent_b": {"name": "god_bfs"}
}
```

- 两个智能体必须同时使用 `god_bfs`，不支持与普通 DFS/BFS 混搭。
- 需要先安装 GOD BFS 插件，确保 `algorithms/god_bfs.py`、实验入口和配置验证器已更新。
- GOD 使用完整真实地图和双方初始位置，是全知集中式最优基准，不满足未知环境、无通信的实际策略约束。
- 不安装插件的基础核心版本不识别 `god_bfs`，会报 unsupported algorithm。

### 2.5 simulation：步数上限和算法随机种子

```json
"simulation": {
  "max_steps": "2n",
  "algorithm_seed": 2026
}
```

| 参数 | 类型 | 说明 |
|---|---|---|
| `max_steps` | `"2n"` 或非负整数 | `"2n"` 表示最大步数为共同连通分量规模 N 的两倍；也可写固定整数，例如 `1000` |
| `algorithm_seed` | 非负整数或 null | 算法随机数种子；固定整数可复现随机策略 |

注意：

- `N` 指 A、B 所在的共同四连通分量的可通行格数量，不是整张地图总格数，也不是地图宽度/高度。
- `"2n"` 必须保留双引号，因为它是字符串，不是数学表达式。
- `max_steps` 设为整数时，实验仍可计算 `steps/(2N)`，但最大步数不再等于 `2N`。
- `algorithm_seed` 与 `scenario.start_seed` 不同：前者控制算法随机行为，后者控制初始位置采样。
- 当前仿真使用 A/B 独立的随机数流；具体实现以当前 `Simulator` 为准。

### 2.6 visualization：可视化模式

```json
"visualization": {
  "mode": "headless",
  "interval_ms": 180
}
```

| 参数 | 可选值 | 说明 |
|---|---|---|
| `mode` | `headless` | 不打开实时可视化，适合批量实验，推荐 |
| `mode` | `live` | 实时播放可视化 |
| `mode` | `step` | 单步调试模式 |
| `interval_ms` | 非负整数 | 实时可视化刷新间隔，单位毫秒；主要影响可视化速度，不改变算法参数 |

GIF 导出已经从当前项目正式实验流程中移除。不要再填写 `gif`、`save_gif` 等旧字段。

### 2.7 recording：实验记录刷新频率

```json
"recording": {
  "flush_every_steps": 256
}
```

- 类型：正整数。
- 含义：每经过指定步数，将缓冲记录刷新到磁盘。
- 数值较小：文件更新更及时，但磁盘写入次数更多。
- 数值较大：减少刷新频率，但异常中断时可能损失尚未刷新的少量缓冲记录。
- 推荐批量实验先使用 `256`。

该参数不改变算法决策或汇合判定。

### 2.8 output：实验结果保存目录

```json
"output": {
  "root_dir": "results/experiments"
}
```

- 类型：非空字符串路径。
- 相对路径以项目根目录为基准。
- 正式实验建议统一使用 `results/experiments`。
- 批量实验每个 Run 仍然保存到该目录；批量汇总 CSV 单独保存到批量配置中的 `summary_root_dir`。
- 不建议恢复旧版 `results/raw/simulations` 路径。

---

## 3. 完整单次实验配置模板

下面模板可以复制为新的 JSON 文件。只需要按实验目的修改地图、算法、种子和名称。

```json
{
  "experiment_name": "dfs_vs_bfs_maze32_seed2026",
  "map": {
    "source": "movingai",
    "map_name": "maze_corridor1_32.map",
    "category": "maze"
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
    "agent_a": {
      "name": "dfs",
      "handedness": "left",
      "initial_heading": "up"
    },
    "agent_b": {
      "name": "bfs",
      "handedness": "right",
      "initial_heading": "up"
    }
  },
  "simulation": {
    "max_steps": "2n",
    "algorithm_seed": 2026
  },
  "visualization": {
    "mode": "headless",
    "interval_ms": 180
  },
  "recording": {
    "flush_every_steps": 256
  },
  "output": {
    "root_dir": "results/experiments"
  }
}
```

---

## 4. 批量实验配置的全部选项

批量配置不是单次实验配置。它通过 `base_config` 读取单次实验模板，再对地图、算法组合、种子进行笛卡尔组合，并应用 `overrides`。

### 4.1 顶层字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `batch_name` | 字符串 | 批次名称，用于汇总文件名和识别 |
| `base_config` | 路径 | 单次实验基础 JSON 路径 |
| `summary_root_dir` | 路径 | 本批次唯一汇总 CSV 的存放目录，建议 `results/batch_summaries` |
| `maps` | 数组 | 地图列表；每项提供可读 `name` 和完整 `map` 配置 |
| `algorithm_pairs` | 数组 | A/B 算法组合列表 |
| `seeds` | 数组 | 每个种子方案包含 `name`、`start_seed`、`algorithm_seed` |
| `overrides` | 对象 | 对基础配置统一覆盖的场景、仿真、可视化、记录和输出设置 |

总实验数：`地图数量 × 算法组合数量 × 种子方案数量`。

### 4.2 maps：地图列表

```json
"maps": [
  {
    "name": "maze_corridor1_32",
    "map": {
      "source": "movingai",
      "category": "maze",
      "map_name": "maze_corridor1_32.map"
    }
  },
  {
    "name": "random_low_32",
    "map": {
      "source": "movingai",
      "category": "random",
      "map_name": "random_low_32.map"
    }
  }
]
```

`name` 是批量实验中的地图标签；`map` 内部字段遵循单次实验 `map` 规则。地图名、类别和文件路径必须与本机 Maps 目录一致。

### 4.3 algorithm_pairs：A/B 算法组合

```json
"algorithm_pairs": [
  {
    "name": "dfs_left_vs_dfs_right",
    "agent_a": {
      "name": "dfs",
      "handedness": "left",
      "initial_heading": "up"
    },
    "agent_b": {
      "name": "dfs",
      "handedness": "right",
      "initial_heading": "up"
    }
  },
  {
    "name": "dfs_vs_static",
    "agent_a": {
      "name": "dfs",
      "handedness": "left",
      "initial_heading": "up"
    },
    "agent_b": {
      "name": "scripted_demo",
      "action": "wait"
    }
  }
]
```

- 每个组合必须有 `name`、`agent_a`、`agent_b`。
- 两个 agent 的内部参数与单次配置完全相同。
- 要批量运行 GOD，先安装 GOD 插件，再将 A/B 都设为 `{"name":"god_bfs"}`。
- 算法组合顺序和角色不能随意交换；A/B 对调通常是不同实验条件。

### 4.4 seeds：随机种子列表

```json
"seeds": [
  {"name": "seed2026", "start_seed": 2026, "algorithm_seed": 2026},
  {"name": "seed2027", "start_seed": 2027, "algorithm_seed": 2027},
  {"name": "seed2028", "start_seed": 2028, "algorithm_seed": 2028}
]
```

- `name`：该种子方案的可读标签。
- `start_seed`：写入单次配置的 `scenario.start_seed`。
- `algorithm_seed`：写入单次配置的 `simulation.algorithm_seed`。
- 固定种子用于可复现实验和配对比较。
- 不固定随机性时可使用 `null`，但不同运行结果可能不同，去重时应谨慎。

### 4.5 overrides：统一覆盖项

```json
"overrides": {
  "scenario": {
    "require_distinct_starts": true,
    "require_same_component": true,
    "connectivity": 4,
    "agent_a_start": null,
    "agent_b_start": null
  },
  "simulation": {
    "max_steps": "2n"
  },
  "visualization": {
    "mode": "headless",
    "interval_ms": 180
  },
  "recording": {
    "flush_every_steps": 256
  },
  "output": {
    "root_dir": "results/experiments"
  }
}
```

`overrides` 会应用到每个展开后的单次实验配置。种子字段由 `seeds` 项单独提供；地图字段由 `maps` 提供；算法字段由 `algorithm_pairs` 提供。

### 4.6 完整批量实验配置示例

```json
{
  "batch_name": "baseline_9maps_3seeds",
  "base_config": "configs/experiments/default_experiment.json",
  "summary_root_dir": "results/batch_summaries",
  "maps": [
    {"name": "maze_corridor1_32", "map": {"source": "movingai", "category": "maze", "map_name": "maze_corridor1_32.map"}},
    {"name": "random_low_32", "map": {"source": "movingai", "category": "random", "map_name": "random_low_32.map"}}
  ],
  "algorithm_pairs": [
    {
      "name": "dfs_left_vs_dfs_right",
      "agent_a": {"name": "dfs", "handedness": "left", "initial_heading": "up"},
      "agent_b": {"name": "dfs", "handedness": "right", "initial_heading": "up"}
    }
  ],
  "seeds": [
    {"name": "seed2026", "start_seed": 2026, "algorithm_seed": 2026},
    {"name": "seed2027", "start_seed": 2027, "algorithm_seed": 2027},
    {"name": "seed2028", "start_seed": 2028, "algorithm_seed": 2028}
  ],
  "overrides": {
    "scenario": {"require_distinct_starts": true, "require_same_component": true, "connectivity": 4, "agent_a_start": null, "agent_b_start": null},
    "simulation": {"max_steps": "2n"},
    "visualization": {"mode": "headless"},
    "recording": {"flush_every_steps": 256},
    "output": {"root_dir": "results/experiments"}
  }
}
```

该示例为 2 张地图 × 1 个算法组合 × 3 个种子 = 6 组实验。将地图列表扩展为 9 张时，总数为 27 组。

---

## 5. 常用算法配置速查

### DFS 左右优先

```json
{"name": "dfs", "handedness": "left", "initial_heading": "up"}
{"name": "dfs", "handedness": "right", "initial_heading": "up"}
```

### BFS 左右优先

```json
{"name": "bfs", "handedness": "left", "initial_heading": "up"}
{"name": "bfs", "handedness": "right", "initial_heading": "up"}
```

### 随机游走

```json
{"name": "random_walk"}
```

### 静止不动

```json
{"name": "scripted_demo", "action": "wait"}
```

### GOD 全知最优基准（需安装插件）

```json
{"name": "god_bfs"}
```

GOD 必须 A、B 同时使用；它是全地图全知的集中式 oracle 上界，不属于未知环境无通信算法。

---

## 6. 参数搭配建议

### 6.1 公平比较算法

比较不同算法时，尽量保持以下内容一致：

- 同一张地图及地图内容指纹。
- 相同 A/B 初始位置，优先使用相同 `start_seed` 或直接指定相同坐标。
- 相同 `max_steps`。
- 相同连通性与初始位置约束。
- 相同数量和取值的随机种子。

只改变要研究的算法或算法参数。

### 6.2 多随机种子实验

建议正式比较使用多组种子。每组种子应同时明确 `start_seed` 和 `algorithm_seed`。若研究目标是只比较算法随机行为，可以固定初始位置（手动坐标或固定 start_seed），只改变 algorithm_seed。

### 6.3 2N 与固定步数

- 正式基准建议 `max_steps: "2n"`。
- 针对特殊边界测试，可以使用固定整数，例如 `500`。
- `N` 是共同连通分量大小，不能误写为地图面积 `width × height`。

### 6.4 静止智能体对照

使用 `scripted_demo` 的 `action: wait`。这只是固定动作基线，不要将其描述成 BFS/DFS 类探索算法。

### 6.5 GOD 对照

GOD 需要全局地图和双方初始位置，结果作为全知信息条件下的最优基准。与普通未知环境算法对比时，需在论文中明确其信息条件不同。

---

## 7. 常见错误及排查

| 错误 | 原因 | 处理方式 |
|---|---|---|
| `map.source` 不支持 | source 拼写不在 `movingai`、`simple_test`、`generated` 中 | 检查字符串拼写 |
| 找不到地图 | `category` 或 `map_name` 与本地文件不一致 | 对照 `maps/map_registry.json` 和地图目录 |
| `simple_test` 缺少 category | 测试地图必须提供分类目录 | 增加 `map.category` |
| A/B 只填写一个初始坐标 | 两个坐标必须同时填写或同时 null | 同时填写两个坐标，或都设为 null |
| connectivity 不是 4 | 当前仿真模型仅支持四邻域 | 使用整数 `4` |
| handedness 错误 | 只允许 `left` 或 `right` | 使用小写英文值 |
| heading 错误 | 只允许 `up/right/down/left` | 使用小写英文值 |
| `max_steps` 写成 `2N` | 配置解析器只识别字符串 `2n` | 使用 `"2n"` |
| `max_steps` 写成字符串 `"500"` | 固定步数应为 JSON 整数 | 写成 `500`，不要加引号 |
| `scripted_demo` 缺少 action | 固定动作策略必须指定动作 | 增加 `"action":"wait"` 等 |
| `god_bfs` 不支持 | 当前核心入口没有安装 GOD 插件或插件入口未合并 | 按 GOD 插件安装说明更新算法和配置验证器 |
| JSON 解析失败 | 多逗号、单引号、注释或引号不匹配 | JSON 使用双引号，不能写 `//` 注释 |
| 输出仍进入 raw | 运行了旧入口或旧配置 | 确认 `output.root_dir` 为 `results/experiments`，检查实际导入的 `run_experiment.py` |

---

## 8. 建议的项目内配置文件组织

```text
configs/
├── experiments/
│   ├── README_CONFIG_CN.md
│   ├── default_experiment.json
│   ├── dfs_dual_left_right.json
│   ├── bfs_dual_left_right.json
│   └── god_bfs_oracle.json          # 安装 GOD 插件后使用
│
├── batches/
│   ├── README_CN.md
│   ├── example_batch.json
│   └── batch_xxx.json
│
└── scenarios/
    ├── scenario_index.json
    ├── scenario_index.csv
    └── ...
```

建议：

- 单次配置只描述一组实验条件。
- 批量配置只负责组合地图、算法和种子。
- 场景文件由场景管理器生成和维护，不建议手工修改。
- JSON 文件保持纯 JSON，不添加注释；参数说明统一维护在本 README。
- 每次正式实验会保存配置快照，便于追溯当时使用的参数。

---

## 9. 当前实现边界（请注意）

本文只记录当前代码中已明确支持的参数，不把未来设想当作现成功能：

1. 当前地图 source 是 `movingai`、`simple_test`、`generated`。
2. 当前基础核心算法白名单是 `scripted_demo`、`random_walk`、`bfs`、`bfs_left`、`bfs_right`、`dfs`、`dfs_left`、`dfs_right`；安装 GOD 插件后才支持 `god_bfs`。
3. 当前仿真只支持四邻域 `connectivity=4`。
4. 当前 `max_steps` 支持 `"2n"` 或非负整数。
5. 当前 visualization mode 支持 `headless`、`live`、`step`，不支持 GIF 导出。
6. 批量实验按地图 × 算法组合 × 种子展开，串行运行；当前不实现断点续跑。
7. `scripted_demo` 是固定动作测试策略，`wait` 可用于静止智能体。
8. 如果后续代码新增或更改参数，应同步更新本 README，避免文档与配置验证器不一致。

