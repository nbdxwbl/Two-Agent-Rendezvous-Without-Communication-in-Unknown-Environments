# 地图模块 v1.3（完整 MovingAI 原始地图集与派生研究子图）

本模块服务于“未知环境无通信双智能体汇合策略研究与仿真”。当前地图集同时保留 MovingAI 原始基准地图和适合快速实验的派生小地图，所有地图均采用项目统一的二值栅格表示和四邻域连通规则。

## 1. 地图集构成

| 类型 | 数量 | 尺寸 | 用途 |
|---|---:|---:|---|
| MovingAI 原始 Maze | 60 | 512×512 | 迷宫走廊、分支与死胡同结构 |
| MovingAI 原始 Random | 70 | 512×512 | 不同源障碍比例的随机地图 |
| MovingAI 原始 Rooms | 40 | 512×512 | 不同房间尺度和连接口结构 |
| MovingAI 派生研究子图 | 9 | 32×32、48×48、64×64 | 快速调试、算法对照和小规模重复实验 |
| 项目功能测试地图 | 14 | 多种小尺寸 | 汇合、连通性、瓶颈、环路和前沿行为测试 |
| 程序生成演示地图 | 2 | 小尺寸 | 地图生成与场景管理演示 |

MovingAI 部分合计包含 **170 张原始 512×512 地图 + 9 张派生小地图**。`source_archive/` 另保留 3 张原始地图的参考副本 (inactive reference copies; excluded from active-map counts).

## 2. MovingAI 原始地图目录与命名

```text
maps/benchmarks/movingai/
├── maze/                 # 60 张原始地图 + 3 张派生小地图
├── random/               # 70 张原始地图 + 3 张派生小地图
├── rooms/                # 40 张原始地图 + 3 张派生小地图
└── source_archive/       # 每个家族 1 张原始参考副本，默认不参与实验
```

原始地图文件名规律如下：

| 类别 | 原始文件名规律 | 数量 |
|---|---|---:|
| Maze | `maze512-{1,2,4,8,16,32}-{0..9}.map` | 6×10 = 60 |
| Random | `random512-{10,15,20,25,30,35,40}-{0..9}.map` | 7×10 = 70 |
| Rooms | `{8,16,32,64}room_{000..009}.map` | 4×10 = 40 |

这 170 张原始地图均保持 MovingAI 发布的 512×512 网格尺寸，没有裁剪、缩放或重采样。项目已逐张检查文件头、尺寸和符号映射；在本项目将 `T` 解释为障碍的二值模型下，170 张原始地图均具有一个四邻域可通行连通分量。

## 3. 九张派生研究子图

以下 9 张地图从对应的 MovingAI 512×512 原图按整数坐标裁剪得到，目的是提供尺寸适中且拓扑有区分度的快速实验集。它们不是 MovingAI 官方发布的原始小尺寸地图。

| 地图 ID | 尺寸 | 来源类别 | 主要特征 | 有效障碍率 | 4 邻域连通 |
|---|---:|---|---|---:|---|
| `maze_corridor1_32` | 32×32 | Maze | 名义走廊宽度 1 格，窄通道、分支、死胡同 | 54.2% | 1 个分量 |
| `maze_corridor2_48` | 48×48 | Maze | 名义走廊宽度 2 格 | 38.8% | 1 个分量 |
| `maze_corridor4_64` | 64×64 | Maze | 名义走廊宽度 4 格，较开放通道 | 24.3% | 1 个分量 |
| `random_low_32` | 32×32 | Random | 低障碍密度 | 10.2% | 1 个分量 |
| `random_medium_48` | 48×48 | Random | 中障碍密度 | 25.0% | 1 个分量 |
| `random_high_64` | 64×64 | Random | 高障碍密度 | 60.2% | 1 个分量 |
| `rooms_8_32` | 32×32 | Rooms | 8×8 房间尺度、房间连接口 | 21.0% | 1 个分量 |
| `rooms_16_48` | 48×48 | Rooms | 16×16 房间尺度 | 11.6% | 1 个分量 |
| `rooms_32_64` | 64×64 | Rooms | 32×32 房间尺度、较大开放区域 | 6.0% | 1 个分量 |

障碍率是对最终 `.map` 文件按项目二值符号映射计算的 `effective_blocked_ratio`，不是直接照抄 MovingAI 文件名中的标称百分比。

## 4. 派生子图的构建规则

9 张派生地图不是简单缩放，而是从原图按整数网格坐标裁剪：

1. 不做缩放、插值或像素重采样，保持原始格子尺度。
2. `map_registry.json` 记录源文件名、源文件 SHA-256、公开来源页、裁剪左上角 `(x, y)` 和裁剪尺寸。
3. 裁剪后按项目四邻域规则检查连通性。
4. 若裁剪窗口出现多个互不连通的自由区域，仅保留最大的四邻域连通分量，其余自由格转为障碍；被移除的自由格数量记录在 `derivation.disconnected_free_cells_converted_to_obstacles`。
5. 因此，论文中应称其为“基于 MovingAI 的派生裁剪子图”，不能称为官方原始小尺寸地图。

## 5. MovingAI 符号与项目模型

项目将 MovingAI ASCII 地图转换为二值占用栅格：

| MovingAI 符号 | 项目状态 | 说明 |
|---|---|---|
| `.`、`G` | FREE（0） | 可通行 |
| `@`、`O`、`T` | OBSTACLE（1） | 不可通行；`T` 树木在本项目中按障碍处理 |
| `S`、`W` | 需显式映射 | 不擅自决定特殊地形的通行属性 |

Random 家族文件名中的数字对应源地图 `@` 符号的标称比例；`T` 同样映射为障碍后，项目二值模型下的有效障碍率可能更高。实验报告应使用注册表或实际加载地图计算的 `effective_blocked_ratio`，不要直接将文件名数字当作项目障碍率。

项目坐标约定为 `(x, y)`，左上角为原点；NumPy 数组访问方式为 `grid[y, x]`。当前移动和起点连通性模型均使用四邻域。

## 6. 注册表与地图清单

`map_registry.json` 是 MovingAI 地图的元数据来源，当前包含：

- 179 张活动地图：170 张原始地图（`status: source_active`）+ 9 张派生地图（`status: curated_active`）。
- 3 张非活动参考副本（`status: archived_reference_only`）。
- 每张地图的类别、相对路径、尺寸、SHA-256、来源信息和四邻域连通统计。
- 派生地图额外记录裁剪与连通分量过滤信息。

`map_catalog.csv` 是全部 182 条注册记录的 Excel 友好导出。修改地图文件后，应重新计算对应哈希并同步更新注册表与清单。

使用注册表：

```python
from maps import MapRegistry

registry = MapRegistry()

# 179 张活动地图：170 张原始地图 + 9 张派生地图
active_maps = registry.list_maps(active_only=True)

# 按类别筛选；Maze 共 63 张（60 原始 + 3 派生）
maze_maps = registry.list_maps(active_only=True, category="maze")

# 通过 map_id 加载并校验 SHA-256 和尺寸
grid_map = registry.load("maze512-1-1")
```

## 7. 实验配置与运行

单次实验的 `movingai` 地图配置使用 `category` 和 `map_name` 指定文件：

```json
{
  "map": {
    "source": "movingai",
    "category": "maze",
    "map_name": "maze512-1-1.map"
  }
}
```

类别与目录对应：`maze`、`random`、`rooms`。建议始终填写 `category`，避免同名文件搜索歧义。

项目提供以下配置入口：

- `configs/experiments/movingai_source_map_example.json`：原始 512×512 地图的单次实验示例。
- `configs/batches/movingai_source_maps.json`：覆盖原始地图子集中的 51 张地图，默认使用 ExploreEdge 左右优先组合、seed 2026 和 `2n` 步数上限，共 51 组常规批量实验；每组保留单次运行结果。
- `configs/batches/all_maps_verification.json`：通过 `tools.verification_batch_manager` 读取全部 179 张 active 地图（170 张原始地图 + 9 张派生子图），仅在内存中仿真，最终逐地图 CSV 和总体 JSON 保存到 `results/verification/`，不生成逐步日志或单次实验目录。当前 JSON 使用 `god/god` full-information oracle，不属于无通信策略。
- `configs/batches/example_batch.json`：原有 9 张派生小地图的快速批量示例，不会自动扩展到 51 张原图。

运行完整原始地图常规批次前，建议先预览组合：

```bash
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only
```

512×512 地图的自由格数量较多，`2n` 可能对应数十万轮仿真；完整批次耗时会明显高于 9 张派生小地图的批次。可通过编辑常规批量配置中的 `maps`、`seeds` 和 `algorithm_pairs` 选择家族、减少试验数或更换算法组合。全地图轻量验证配置默认读取全部 179 张 active 地图；仍可通过 `map_registry.categories` 或 `map_registry.map_ids` 临时选择类别或指定地图。

## 8. 功能测试地图与生成地图

`benchmarks/simple_test_maps/` 中的 14 张地图是项目自行设计的 test fixtures，用于验证同格汇合、相邻交换、斜对角汇合、十字路口、单门瓶颈、绕行、环形路径、连通性和前沿探索。它们不是 MovingAI 基准地图，不应与 MovingAI 地图混合计算总体性能。

`generated/` 中的地图是程序生成演示样例，也不属于公开基准。

## 9. 来源与引用

正式 MovingAI 地图来自 Nathan Sturtevant 的 Moving AI 2D Pathfinding Benchmarks：

- 总入口：<https://movingai.com/benchmarks/grids.html>
- Maze：<https://movingai.com/benchmarks/maze/index.html>
- Random：<https://movingai.com/benchmarks/random/index.html>
- Rooms：<https://movingai.com/benchmarks/room/index.html>
- 文件格式：<https://movingai.com/benchmarks/formats.html>

来源页面说明数据采用 Open Data Commons Attribution License（ODC-By），建议引用：

> Sturtevant, N. (2012). Benchmarks for Grid-Based Pathfinding. *IEEE Transactions on Computational Intelligence and AI in Games*, 4(2), 144–148.

```bibtex
@article{sturtevant2012benchmarks,
  title={Benchmarks for Grid-Based Pathfinding},
  author={Sturtevant, Nathan R.},
  journal={IEEE Transactions on Computational Intelligence and AI in Games},
  volume={4},
  number={2},
  pages={144--148},
  year={2012}
}
```

论文实验归档时应保留来源链接、地图文件哈希、地图类别、尺寸和实验参数快照。

## 10. 模块边界

地图模块负责地图加载、生成、连通性检查和元数据管理；不改变双智能体决策、局部观测、移动冲突处理、汇合判定或实验指标。MovingAI 原始地图与派生地图均通过同一 `load_movingai_map()` 接口加载。

## 7.1 MapRegistry 缓存与共享只读地图

`MapRegistry.load(map_id)` 保持原有默认行为，返回独立、可写的 `GridMap`。对于同一张静态地图需要重复运行多组实验的场景，可以使用 `MapRegistry.load(map_id, copy=False)`，它返回四项 LRU 缓存中的 bytes-backed 共享只读地图。若调用方需要修改栅格，不要使用 `copy=False`。地图文件签名发生变化时会重新校验 SHA-256 并重新加载。轻量验证批量运行器使用共享模式；Simulator 复用不可变栅格，同时为每次运行保留独立的元数据字典。
