# Stage 1 — Map Loading, Generation, and Start-Position Validation

本阶段只实现以下功能：

1. 读取 Moving AI 风格的 `.map` 文件；
2. 将不同来源的地图统一转换为二值 `GridMap`；
3. 生成空白地图和随机障碍地图；
4. 检查单个位置及两个智能体初始位置的合法性；
5. 对地图和初始位置进行 PNG 可视化。

**本阶段不实现智能体移动、探索算法、路径规划或汇合仿真。**

## 1. 文件变更

| 文件 | 作用 |
|---|---|
| `maps/base_map.py` | 地图基础接口、坐标边界、邻居和连通分量 |
| `maps/grid_map.py` | 统一的二维二值栅格数据结构 |
| `maps/map_loader.py` | 读取/保存 Moving AI `.map` 文件 |
| `maps/map_generator.py` | 生成空白地图和随机障碍地图 |
| `simulation/position_validator.py` | 起点合法性检查、随机起点采样 |
| `visualization/map_visualizer.py` | 将地图和起点保存为 PNG |
| `examples/map_stage_demo.py` | 手动运行示例，可切换地图来源 |
| `tests/test_*.py` | 自动化功能测试 |

## 2. 地图数据约定

内部统一使用二维 NumPy 数组：

- `0`：可通行格；
- `1`：障碍格。

坐标使用 `(x, y)`：

- 左上角为 `(0, 0)`；
- x 向右增加；
- y 向下增加；
- 数组索引使用 `grid[y, x]`。

当前基础模型只支持二值地形。Moving AI 的常见字符默认映射：

| 字符 | 默认含义 |
|---|---|
| `.`、`G` | 可通行（0） |
| `@`、`O`、`T` | 障碍（1） |

`S`、`W` 等特殊地形不会被程序静默转换。若地图包含这些符号，读取时会明确报错，需要在实验假设中决定其处理方式，再通过 `symbol_mapping` 指定。例如：

```python
grid_map = load_movingai_map(
    map_path,
    symbol_mapping={"S": 0, "W": 1},
)
```

上例只是映射方式示例，不代表课题已经决定沼泽或水域的通行属性。

## 3. 安装依赖

在 PyCharm Terminal 中，确认当前使用项目的 `.venv`，执行：

```bash
python -m pip install -r requirements.txt
```

## 4. 自动化验证

在项目根目录执行：

```bash
python -m pytest -q
```

也可以在 PyCharm 中右键 `tests` 文件夹，选择 Run 'pytest in tests'。

预期：所有测试通过。测试覆盖：

- `.map` 文件读取、尺寸校验、未知字符处理、保存后重新读取；
- 空白地图、随机地图、随机种子可复现、障碍数量和连通性约束；
- 起点越界、落在障碍物、非整数坐标、重复起点；
- 两个起点是否位于同一连通分量；
- 随机起点合法性和可复现性；
- PNG 地图预览保存。

## 5. 手动运行和可视化

打开 `examples/map_stage_demo.py`，在文件顶部修改配置：

```python
MAP_SOURCE = "simple_test"
MAP_CATEGORY = "02_rendezvous"
MAP_NAME = "cross_intersection_w7_h7.map"
```

`MAP_SOURCE` 支持：

- `"simple_test"`：读取项目自定义测试地图；
- `"movingai"`：读取 Moving AI 地图；
- `"generated"`：现场生成随机地图并保存为 `.map`。

对于 Moving AI，将 `MOVINGAI_CATEGORY` 和 `MOVINGAI_MAP_NAME` 改为实际分类目录和文件名。

然后从项目根目录运行：

```bash
python -m examples.map_stage_demo
```

程序会在：

```text
results/figures/stage1_map_preview.png
```

生成地图预览图，并在控制台打印地图尺寸、可通行格数量、障碍比例、连通分量和两个初始位置。

在 PyCharm Project 面板中找到该 PNG 并双击查看。

### 为什么不调用 `plt.show()`？

`visualization/map_visualizer.py` 使用 Matplotlib 的 `FigureCanvasAgg` 直接保存 PNG，不依赖 PyCharm 的交互式 InterAgg 后端。这是为了规避某些 PyCharm/Matplotlib 版本组合中 `tostring_rgb` 不兼容的问题。

## 6. 起点合法性规则

`validate_position()` 检查：

1. 坐标是否由两个整数构成；
2. 坐标是否在地图范围内；
3. 坐标是否位于可通行格。

`validate_start_positions()` 另外支持：

- `require_distinct=True`：两个起点不能重合；
- `require_same_component=True`：两个起点必须处于同一连通分量；
- `connectivity=4` 或 `8`：指定连通性判定方式。

注意：起点互不相同、位于同一连通分量，是两个不同的实验约束。程序不会擅自替课题决定所有实验都必须满足哪一种。

`sample_start_positions()` 支持固定随机种子，便于复现实验。

## 7. 当前阶段边界

本阶段的连通性检查只判断静态地图上的几何连通关系，不代表智能体已经知道完整地图。正式未知环境实验中，完整地图由仿真环境持有；探索策略只能接收允许的局部观测和自身记忆。

本阶段不处理移动冲突、同步移动、边交换、汇合成功条件和路径规划。这些功能将在后续阶段单独实现并测试。
