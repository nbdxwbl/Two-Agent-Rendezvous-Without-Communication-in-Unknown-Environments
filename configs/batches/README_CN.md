# 批量实验配置

批量实验配置位于本目录。批量管理器读取一个单次实验基础配置，再按地图、A/B 算法组合和随机种子展开实验矩阵；每组实验复用现有单次实验入口，按顺序执行。批次项目名和每组实验名均完全自动生成，不需要填写 `batch_name`、`verification_name` 或手工维护地图/种子显示名称。

## 参数组织

- `base_config`：单次实验基础配置；批量项未覆盖的参数沿用基础配置。
- `maps`：地图列表；每项通过 `map` 覆盖基础地图配置，并可设置单项 `overrides`；地图名称自动取自实际地图文件名。
- `algorithm_pairs`：A/B 算法组合；可分别提供 `agent_a`、`agent_b`，也可通过 `algorithms` 提供两者。
- `seeds`：种子列表；每项可为整数，也可分别设置 `start_seed` 和 `algorithm_seed`；种子标签自动从数值生成。
- `overrides`：对展开后的每组实验统一覆盖参数，可覆盖 `scenario`、`simulation`、`visualization`、`recording` 和 `output` 等配置。
- 总实验数为地图数 × 算法组合数 × 种子数；未提供某一维度时，该维度按基础配置生成一组实验。
- `--list-only` 会显示自动生成的批次名称预览；正式运行时名称附加 UTC 时间戳和参数指纹，避免不同运行覆盖。

## 预览与运行

```bash
# 只展开并显示实验组合，不执行仿真
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# 正式运行
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

`away_comparison.json` 提供 Away 与 ExploreEdge 对照：3 张派生小地图、2 个算法对、2 个起点种子，共 12 组；使用相同地图和种子，步数上限为 `2n`。

`movingai_source_maps.json` 覆盖 51 张原始 MovingAI 512×512 地图（Maze 18 张、Random 21 张、Rooms 12 张），默认使用 ExploreEdge 右优先 / 左优先组合和 seed 2026，共 51 组。该常规批次仍会为每组实验保存独立结果目录。该批次使用 `2n` 步数上限，计算量较大；正式运行前建议先预览：

```bash
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only

# 确认配置后运行全部 51 张原始地图
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json
```

原有 `example_batch.json` 覆盖 9 张派生小地图和 10 个种子（2026–2035），共 90 组，用于快速回归和小规模比较。

## 全地图轻量验证入口

新增 `all_maps_verification.json`，从 `maps/map_registry.json` 动态读取全部 179 张 active 地图：Maze 63 张、Random 73 张、Rooms 43 张。其中包括完整的 170 张原始 512×512 地图和 9 张派生研究子图；默认排除 3 张 archived 参考副本。算法组合为 GOD 右优先 A / 左优先 B；起点种子和算法种子均为 2026；`max_steps` 为 `2n`，共 179 组。

```bash
# 只预览地图数量、分类和前 10 组，不运行仿真
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only

# 正式运行全部 179 张 active 地图
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

该入口与常规批量管理器分离：每组仿真不创建单次结果目录，不启动 `SimulationRecorder`，不写入 `steps.jsonl`、`trajectory.csv`、`summary.json`、地图快照、配置快照或场景文件；每一步的 `StepRecord` 不作为历史列表保留，算法自身正常运行所需的私有探索记忆仍保留在内存中。全部地图结束后，才在项目根目录 `results/verification/` 写入两份最终文件。验证 CSV 与常规批量汇总 CSV 共用完全相同的 51 列表头、顺序和字段含义；批次字段统一为 `batch_name`、`batch_fingerprint`、`batch_status` 等常规字段。轻量验证不创建真实单次运行目录，`run_directory` 留空，`run_id` 使用自动生成的逻辑编号。验证批次名和两个结果文件名根据实际实验参数、运行时间戳和参数指纹自动生成：

- `*.csv`：逐地图/逐实验一行，包含地图信息与指纹、起点、算法、实际初始朝向、汇合状态、步数、移动/等待/阻塞统计、访问统计和剪枝统计。
- `*_summary.json`：整批成功/失败/执行异常数量、总体成功率、按地图类别统计、平均成功步数、总耗时及失败案例。

结果不会逐组追加，也不提供断点续跑；运行中断时不会留下中间结果，重新启动会重新执行整批。配置中的 `map_registry.map_ids` 可选用于只验证指定地图 ID，便于小规模测试；正式全地图配置不设置该字段。当前默认展开 179 组（一个算法组合、一个种子）。

## 输出规则

常规批量管理器每次运行只生成一份 CSV 汇总文件，默认保存到 `results/batch_summaries/`。批次名称和文件名均由最终展开后的实验参数自动生成，包含算法组合、地图范围、起点种子范围或数量、算法种子范围或数量、步数上限、实验组数、时间戳和参数指纹。CSV 格式保持不变，可直接用 Excel 打开。

常规批量入口的每组单次实验仍独立保存在 `results/experiments/`，目录只按算法组合、地图和实验名分层；A/B 实际初始朝向仍写入元数据和索引，不再建立朝向子目录：

```text
results/experiments/<algorithm_A>__<algorithm_B>/<map_id>/<experiment_name>/<run_id>/
```

批量运行串行执行。每组完成后向同一份汇总 CSV 写入一行；批次结束时在该文件内更新最终状态和结束时间。当前不提供断点续跑，也不会创建 checkpoint 文件。单次实验配置字段及全部算法参数统一见 [`../README_CONFIG_CN.md`](../README_CONFIG_CN.md)。

`algorithm_pairs` 中可将任一方设为 `{"name":"FBE-BT"}`，另一方可用 FBE-BT 或 edge 等独立策略。例如 `{"agent_a":{"name":"FBE-BT"},"agent_b":{"name":"edge","handedness":"left"}}`。
