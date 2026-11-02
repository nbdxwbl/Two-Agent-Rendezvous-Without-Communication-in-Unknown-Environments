# 实验场景管理与检索

## 1. 目录组织

场景 JSON 不再平铺在 `configs/scenarios/` 根目录，而是按地图来源和地图编号分类：

```text
configs/
└── scenarios/
    ├── scenario_index.csv
    ├── scenario_index.json
    ├── movingai/
    │   └── maze512-1-6/
    │       ├── movingai_maze512-1-6_4conn_distinct_samecomp_seed2026_SCN_001.json
    │       └── movingai_maze512-1-6_4conn_distinct_samecomp_seed2027_SCN_002.json
    ├── simple_test/
    │   └── cross_intersection_w7_h7/
    └── generated/
        └── generated_20x15_seed42/
```

目录层级先区分地图来源，再区分地图编号。文件名同时记录主要实验条件。

## 2. 文件命名规则

自动生成的文件名格式：

```text
{map_source}_{map_id}_{connectivity}conn_{distinct}_{component}_{start_seed}_{scenario_id}.json
```

例如：

```text
movingai_maze512-1-6_4conn_distinct_samecomp_seed2026_SCN_001.json
```

字段含义：

| 字段 | 含义 |
|---|---|
| `movingai` | 地图来源 |
| `maze512-1-6` | 地图编号 |
| `4conn` | 四邻域连通性 |
| `distinct` | 两个初始位置不同 |
| `allow-same` | 允许两个初始位置相同 |
| `samecomp` | 要求两个起点处于同一连通分量 |
| `anycomp` | 不要求两个起点处于同一连通分量 |
| `seed2026` | 初始位置随机种子 |
| `noseed` | 手动指定初始位置，没有随机抽样种子 |
| `SCN_001` | 唯一场景编号 |

注意：手动指定起点时，实际坐标是权威信息，`start_seed` 会记录为 `null`，文件名使用 `noseed`。随机种子不应被误认为手动坐标的来源。

## 3. 自动编号

在 `examples/scenario_demo.py` 中：

```python
SCENARIO_ID = None
```

表示自动分配下一个未使用编号，例如 `SCN_001`、`SCN_002`。

也可以手动指定：

```python
SCENARIO_ID = "SCN_015"
```

场景 ID 必须唯一。默认禁止覆盖已有场景，避免意外丢失实验条件。

## 4. 创建场景

运行：

```text
examples/scenario_demo.py
```

主要配置：

```python
MAP_SOURCE = "movingai"
MOVINGAI_CATEGORY = "maze_map"
MOVINGAI_MAP_NAME = "maze512-1-6.map"

SCENARIO_ID = None
START_SEED = 2026
REQUIRE_DISTINCT_STARTS = True
REQUIRE_SAME_COMPONENT = True
CONNECTIVITY = 4

REUSE_EXISTING_SCENARIO = False
```

首次运行会：

1. 读取地图；
2. 生成并检查两个起点；
3. 自动分配场景编号；
4. 保存到 `map_source/map_id/` 对应目录；
5. 更新 `scenario_index.json` 和 `scenario_index.csv`；
6. 保存带有 A、B 标记的 PNG 预览。

## 5. 复用已有场景

把场景编号写入：

```python
SCENARIO_ID = "SCN_001"
REUSE_EXISTING_SCENARIO = True
```

再次运行 `examples/scenario_demo.py`。

程序会从索引中定位 JSON，加载原始坐标，并验证：

- 地图宽高是否一致；
- 地图内容指纹是否一致；
- 两个初始位置是否仍然合法；
- 起点是否满足场景记录的不同格和连通分量约束。

复用模式不会重新随机生成起点。不同算法应读取同一个场景文件，而不是各自创建起点。

## 6. 查找某张地图的全部场景

最简单的方式是打开 `scenario_index.csv`，在 Excel 中按 `map_id` 筛选。

也可以运行：

```text
examples/search_scenarios.py
```

修改：

```python
MAP_SOURCE_FILTER = "movingai"
MAP_ID_FILTER = "maze512-1-6"
```

然后运行，程序会列出所有匹配场景的：

- 场景编号；
- 初始位置随机种子；
- Agent A 坐标；
- Agent B 坐标；
- 连通性约束；
- JSON 相对路径。

`find_scenarios()` 也可在其他 Python 程序中调用：

```python
manager.find_scenarios(
    map_source="movingai",
    map_id="maze512-1-6",
)
```

还支持组合条件：

```python
manager.find_scenarios(
    map_id="maze512-1-6",
    connectivity=4,
    require_distinct_starts=True,
    require_same_component=True,
    start_seed_range=(2026, 2035),
)
```

所有提供的过滤条件采用 AND 关系。

如果要查找某个具体的 A 起点：

```python
manager.find_scenarios(
    map_id="maze512-1-6",
    agent_a_start=(125, 230),
)
```

## 7. 两个索引文件的用途

### `scenario_index.json`

供 Python 程序读取，包含每个场景的主要元数据和 JSON 相对路径。

### `scenario_index.csv`

供 Excel 或其他表格工具查看和筛选。坐标以 JSON 数组字符串保存，例如 `[125, 230]`。

每次通过 `save_scenario()` 创建或更新场景，以及通过 `delete_scenario()` 删除场景，两个索引都会自动重建。

如果直接在资源管理器中复制或删除 JSON，索引可能暂时不同步。此时运行：

```python
manager.rebuild_index()
```

即可从磁盘上的场景 JSON 重新生成两个索引。

## 8. 删除场景

建议通过管理器删除，确保索引同步：

```python
manager.delete_scenario("SCN_001")
```

不要只在资源管理器中删除 JSON 后忘记更新索引。

## 9. 旧版场景迁移

旧版场景可能位于：

```text
configs/scenarios/SCN_001.json
```

新版本的 `scenario_demo.py` 会在运行时调用：

```python
manager.migrate_legacy_scenarios()
```

将根目录下识别出的旧场景迁移到新的地图分类目录，并重建索引。迁移不会覆盖已存在的目标文件；若发生目标冲突，程序会报错并保留原文件。

也可以手动执行：

```python
manager.migrate_legacy_scenarios()
```

## 10. 实验设计注意事项

- `scenario_id` 是场景唯一编号，不是地图编号。
- 一个地图可以对应多个场景；每个场景固定一组 A、B 初始坐标。
- 一个场景可以被多个算法重复使用。
- 不同 `start_seed` 不保证必然产生不同坐标；判断起点是否不同应比较实际 A、B 坐标。
- 当前 `samecomp` 条件下，抽样策略是先等概率选择符合条件的连通分量，再在该分量中均匀抽取位置；不是在所有合法起点对中均匀抽样。索引与 JSON 会保留 `sampling_policy`。
- 场景管理器只固定实验初始条件，不提供真实地图给未知环境下的探索算法。
