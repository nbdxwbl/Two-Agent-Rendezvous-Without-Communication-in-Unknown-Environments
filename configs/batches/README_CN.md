# 批量实验配置

批量实验配置位于本目录。批量管理器读取一个单次实验基础配置，再按地图、A/B 算法组合和随机种子展开实验矩阵；每组实验复用现有单次实验入口，按顺序执行。

## 参数组织

- `base_config`：单次实验基础配置；批量项未覆盖的参数沿用基础配置。
- `maps`：地图列表；每项可通过 `map` 覆盖基础地图配置，并可设置单项 `overrides`。
- `algorithm_pairs`：A/B 算法组合；可分别提供 `agent_a`、`agent_b`，也可通过 `algorithms` 提供两者。
- `seeds`：种子列表；每项可为整数，也可分别设置 `start_seed` 和 `algorithm_seed`。
- `overrides`：对展开后的每组实验统一覆盖参数，可覆盖 `scenario`、`simulation`、`visualization`、`recording` 和 `output` 等配置。
- 总实验数为地图数 × 算法组合数 × 种子数；未提供某一维度时，该维度按基础配置生成一组实验。

## 预览与运行

```bash
# 只展开并显示实验组合，不执行仿真
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# 正式运行
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
```

`away_comparison.json` 提供 Away 与 ExploreEdge 对照：3 张地图、2 个算法对、2 个起点种子，共 12 组；使用相同地图和种子，步数上限为 `2n`。预览或运行时将上述命令中的配置名替换为 `away_comparison.json`。

## 输出规则

每次批量运行只生成一份 CSV 汇总文件，默认保存到 `results/batch_summaries/`。文件名由最终展开后的实验参数自动生成，包含算法组合、A/B 初始朝向、地图范围、起点种子范围或数量、算法种子范围或数量、步数上限、实验组数、时间戳和参数指纹。CSV 格式保持不变，可直接用 Excel 打开。

每组单次实验仍独立保存在 `results/experiments/`，目录按算法组合和 A/B 初始朝向分类：

```text
results/experiments/<algorithm_A>__<algorithm_B>/<heading_A>_<heading_B>/<map_id>/<experiment_name>/<run_id>/
```

批量运行串行执行。每组完成后向同一份汇总 CSV 写入一行；批次结束时在该文件内更新最终状态和结束时间。当前不提供断点续跑，也不会创建 checkpoint 文件。单次实验配置字段及全部算法参数统一见 [`../README_CONFIG_CN.md`](../README_CONFIG_CN.md)。
