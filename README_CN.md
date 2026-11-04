# 地图模块 v1.1（小规模、可追溯基准集）

本版本面向“未知环境无通信双智能体汇合策略研究与仿真”。设计目标不是收集尽可能多的地图，而是建立**尺寸适中、拓扑有区分度、4 邻域连通、来源可追溯、可重复构建**的地图集。

## 1. 本次调整摘要

- 原有 MovingAI 170 张 512×512 地图不再整批保留。
- 正式候选集保留 9 张小地图：32×32、48×48、64×64 各有代表。
- 512×512 原始参考图仅保留 3 张（maze / random / rooms 各 1 张），放在 `benchmarks/movingai/source_archive/`，默认不参与实验。
- 保留 14 张 `simple_test_maps` 功能测试地图；它们不是正式基准地图。
- 保留 3 张 `generated/` 既有演示地图；它们是项目生成样例，不属于公开基准。
- 新增 `map_registry.json`、`map_catalog.csv`、地图预览和来源说明。
- 优化自由格统计、连通分量搜索和 MovingAI ASCII 地图读取；不改变 `GridMap`、`load_movingai_map()`、`generate_random_map()` 等既有公开接口。

## 2. 推荐目录

```text
maps/
├── __init__.py
├── base_map.py                 # 地图通用接口、邻居与连通性
├── grid_map.py                 # 二值栅格地图对象
├── map_loader.py               # MovingAI .map 读取/保存
├── map_generator.py             # 空地图、随机障碍地图生成
├── generated_map_manager.py     # 生成地图的条件指纹与保存
├── map_registry.py               # 正式地图注册表读取接口
├── map_registry.json            # 正式地图的唯一元数据来源
├── map_catalog.csv              # 注册表导出的 Excel 友好清单
├── benchmarks/
│   ├── movingai/
│   │   ├── maze/                 # 1、2、4 格名义走廊宽度的裁剪子图
│   │   ├── random/               # 低、中、高有效障碍密度
│   │   ├── rooms/                # 不同房间尺度的裁剪子图
│   │   └── source_archive/       # 每个公开基准家族保留 1 张 512×512 原图
│   └── simple_test_maps/         # 14 张功能测试夹具
├── generated/                   # 既有程序生成样例
├── presets/                     # 预设目录，暂不扩展
├── previews/                    # 正式小地图预览图
└── tests/                       # 地图模块测试
```

## 3. 正式候选地图（9 张）

| 地图 ID | 尺寸 | 来源类别 | 主要特征 | 有效障碍率 | 4 邻域连通 |
|---|---:|---|---|---:|---|
| `maze_corridor1_32` | 32×32 | MovingAI Maze | 名义走廊宽度 1 格，窄通道、分支、死胡同 | 54.2% | 1 个分量 |
| `maze_corridor2_48` | 48×48 | MovingAI Maze | 名义走廊宽度 2 格 | 38.8% | 1 个分量 |
| `maze_corridor4_64` | 64×64 | MovingAI Maze | 名义走廊宽度 4 格，较开放的通道 | 24.3% | 1 个分量 |
| `random_low_32` | 32×32 | MovingAI Random | 低障碍密度 | 10.2% | 1 个分量 |
| `random_medium_48` | 48×48 | MovingAI Random | 中障碍密度 | 25.0% | 1 个分量 |
| `random_high_64` | 64×64 | MovingAI Random | 高障碍密度 | 60.2% | 1 个分量 |
| `rooms_8_32` | 32×32 | MovingAI Rooms | 8×8 房间尺度、房间连接口 | 21.0% | 1 个分量 |
| `rooms_16_48` | 48×48 | MovingAI Rooms | 16×16 房间尺度 | 11.6% | 1 个分量 |
| `rooms_32_64` | 64×64 | MovingAI Rooms | 32×32 房间尺度、较大开放区域 | 6.0% | 1 个分量 |

> 障碍率是本项目当前二值模型下对最终 `.map` 文件计算的 `effective_blocked_ratio`，不是直接照抄 MovingAI 文件名中的标称百分比。

### 3.1 重要：随机地图的符号口径

MovingAI 格式中 `@` / `O` 表示不可通行边界，`T` 表示树木（不可通行），`.` / `G` 表示可通行。本项目的二值占用栅格将 `T` 同样映射为障碍。因此，`random512-40-0.map` 的文件名中 40% 对应 `@` 的源符号占比；加入 `T` 后，本项目二值模型下的源图有效障碍率约为 60%。裁剪地图的实际比例另行计算并记录，不能把“40%”直接当作有效障碍率。

## 4. 小地图是如何从公开地图得到的？

9 张正式候选地图不是 MovingAI 官方发布的 32×32 / 48×48 / 64×64 原图，而是从公开的 512×512 MovingAI 地图中**按整数网格坐标裁剪**得到的研究子图：

1. 不做缩放、插值或像素重采样，原始格子尺度保持不变。
2. `map_registry.json` 记录源文件名、源文件 SHA-256、公开来源页、裁剪左上角 `(x, y)` 和裁剪尺寸。
3. 裁剪后按项目的 4 邻域移动规则检查连通性。
4. 如果裁剪窗口出现多个互不连通的自由区域，仅保留最大的 4 邻域连通分量，其余自由格转为障碍；每张地图被移除的自由格数量均写入 `derivation.disconnected_free_cells_converted_to_obstacles`。
5. 因此，这些地图应称为“基于 MovingAI 的派生裁剪子图”，不能在论文中称为原始官方小尺寸地图。

如需完全重建某张子图，可从注册表所列来源页下载对应原图，核对 `source_sha256`，再按记录的裁剪坐标与最大连通分量规则执行。

## 5. 地图来源与引用

正式候选地图来自 Nathan Sturtevant 的 Moving AI 2D Pathfinding Benchmarks：

- 总入口：<https://movingai.com/benchmarks/grids.html>
- Maze（不同走廊宽度）：<https://movingai.com/benchmarks/maze/index.html>
- Random（不同障碍比例）：<https://movingai.com/benchmarks/random/index.html>
- Rooms（不同房间尺寸及随机开口）：<https://movingai.com/benchmarks/room/index.html>
- 地图文件格式：<https://movingai.com/benchmarks/formats.html>

MovingAI 基准页面说明数据采用 Open Data Commons Attribution License（ODC-By），并建议引用：

> Sturtevant, N. (2012). Benchmarks for Grid-Based Pathfinding. *IEEE Transactions on Computational Intelligence and AI in Games*, 4(2), 144–148.

BibTeX：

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

README 中的来源链接、源文件 SHA-256 和裁剪记录应随论文实验归档保留。

## 6. 可进一步补充的公开小尺寸地图来源

以下是已核实的公开资源入口，但**没有把它们混入本次 9 张正式候选地图**。后续可逐张下载、检查符号、尺寸、4 邻域连通性后，再加入注册表：

1. MovingAI Dragon Age: Origins 地图：<https://movingai.com/benchmarks/dao/index.html>。页面列出 `arena.map`（49×49）、`den009d.map`（34×50）、`den201d.map`（37×37）、`den202d.map`（40×39）等接近目标尺寸的地图。它们属于游戏地图路径规划基准，适合作为额外真实场景/游戏地图类型，不应与人工生成 Maze/Random/Rooms 混为同一来源类别。
2. Grid-Based Path Planning Competition（GPPC）2014：<https://benchmarks.pathfinding.ai/2d-benchmarks/grid-maps/>。该基准汇集 Maze、Random、Rooms、StarCraft、Dragon Age 等地图家族；页面列出 132 张地图。建议只挑选尺寸和拓扑符合本课题的少量地图，而不是整包导入。

新增地图时，必须保留原始下载地址、许可、文件 SHA-256、符号映射、尺寸和连通性结果。

## 7. 如何使用地图注册表？

```python
from maps import MapRegistry

registry = MapRegistry()  # 默认读取 maps/map_registry.json

# 查看全部正式候选地图（不含 512×512 归档参考图）
for item in registry.list_maps(active_only=True):
    print(item["map_id"], item["width"], item["height"])

# 按类别筛选
maze_maps = registry.list_maps(active_only=True, category="maze")

# 按 ID 加载；默认校验地图文件 SHA-256 和尺寸
grid_map = registry.load("maze_corridor1_32")
```

旧代码仍可继续使用：

```python
from maps import GridMap, load_movingai_map, generate_random_map
```

`map_registry` 是新增的可选管理接口，不强制修改现有实验配置或算法调用方式。

## 8. 功能测试地图与正式基准地图的区别

`benchmarks/simple_test_maps/` 中的 14 张小地图是本项目自行设计的 test fixtures，用于验证：初始位置、同格汇合、相邻交换、十字路口、单门瓶颈、绕行、环形路径、连通性和前沿探索。它们不是公开基准数据，不应和 MovingAI 正式候选地图混合计算算法总体性能。

`generated/` 中的地图是程序生成演示样例，也不属于公开基准。

## 9. 推荐实验协议

- 正式算法比较优先使用 9 张 `active=true` 小地图。
- 每张地图的初始位置必须从同一个 4 邻域连通分量中抽取；当前活动地图只有一个自由格连通分量。
- 使用相同地图、相同初始位置、相同算法参数和相同随机种子进行配对比较。
- 地图 ID、地图 SHA-256、裁剪来源和实验参数快照必须写入每次实验元数据。
- `source_archive/` 中 3 张 512×512 地图只用于来源参考和必要的尺度敏感性补充实验，默认不加入主实验批次。
- 不建议仅依据障碍密度描述地图难度；应结合死胡同、分支、开放格、瓶颈和连通结构分析。

## 10. 代码优化说明

- `BaseMap.free_cell_count` 使用 NumPy 计数，不再先创建完整自由坐标列表。
- `free_positions()` 使用 `np.argwhere`，保留行优先顺序和返回类型。
- `connected_components()` / `are_connected()` 使用布尔访问矩阵和整数队列，避免大量 Python 坐标 tuple/set 的重复开销。
- `map_loader.py` 使用 NumPy 查找表进行 ASCII 符号转换；默认符号策略保持不变，`S` / `W` 仍要求显式映射。
- `GridMap.summary()` 只计算一次连通分量数量。
- `MapRegistry` 支持按 ID / 类别列出和加载地图，并默认检查文件 SHA-256 与尺寸。

本模块不改变双智能体决策、移动冲突处理、汇合条件或实验指标。
